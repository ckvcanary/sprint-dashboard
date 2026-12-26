"""Backlog capture, every way a sub-task can leave a sprint story (26 Dec 2026, Chetan: "what if a sub-task is moved out of a story and moved into a story which is not part of any sprint?").
Product rule: Backlog = work that left a STARTED sprint unfinished and is open now, grouped by the sprint it left. A sub-task has no sprint of its own, so its move counts by the sprint its OLD parent was in at that moment
(a task turned into a sub-task counts by its own sprint). A fake Jira answers the queries build_backlog sends (same JQL filters as the real ones, so an old or hidden story really is missed unless the code finds it)."""
import copy, importlib.util, pathlib, re, pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh_bks", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

CLOSED = ("Done", "DEPLOYED TO TEST", "Deployed to UAT", "Deployed to Prod")
SUB_CLOSED = CLOSED + ("Fixed", "Invalid", "Deferred")
BOARD = [{"id": 24, "name": "Sprint 24", "state": "closed", "startDate": "2026-11-09T03:30:00.000Z"}, {"id": 25, "name": "Sprint 25", "state": "closed", "startDate": "2026-11-30T03:30:00.000Z"},
         {"id": 26, "name": "Sprint 26", "state": "active", "startDate": "2026-12-16T03:30:00.000Z"}, {"id": 27, "name": "Sprint 27", "state": "future", "startDate": "2027-01-05T03:30:00.000Z"}]
STATE = {24: "closed", 25: "closed", 26: "active", 27: "future"}


def sp_h(when, a, b): return {"created": when + ".000+0530", "items": [{"field": "Sprint", "fromString": a, "toString": b}]}
def pa(when, fr, to): return {"created": when + ".000+0530", "items": [{"field": "IssueParentAssociation", "from": "1", "fromString": fr, "to": "2", "toString": to}]}
def sf(ns): return [{"name": f"Sprint {n}", "state": STATE[n]} for n in ns]


def mk(key, ty="Story", status="Backlog", cur=(), hist=(), created="2026-12-01T09:00", parent=None, summary=None, oe=4, assignee="Nikita Shah", labels=()):
    sub = ty.endswith("sub-task")
    f = {"summary": summary or f"Title of {key}", "status": {"name": status}, "issuetype": {"name": ty, "subtask": sub}, "assignee": {"displayName": assignee}, "created": created + ":00.000+0530",
         "customfield_10020": sf(cur), "timeoriginalestimate": oe * 3600, "timespent": 0, "labels": list(labels), "customfield_10044": 3}
    if parent: f["parent"] = {"key": parent}
    return {"key": key, "fields": f, "changelog": {"histories": list(hist), "total": len(hist)}}


class World:
    def __init__(self, issues, discovery_fails=False): self.issues = {x["key"]: x for x in issues}; self.fail = discovery_fails

    def api(self, path, body=None, method=None):
        if "/board/" in path: return {"values": BOARD, "isLast": True}
        raise AssertionError(path)

    def search(self, jql, fields, expand=None):
        def out(x):
            y = copy.deepcopy(x)
            if not expand: y.pop("changelog", None)
            return y
        I = list(self.issues.values())
        if "subTaskIssueTypes" in jql:
            if self.fail: raise RuntimeError("Jira said no")
            return [out(x) for x in I if x["fields"]["issuetype"].get("subtask") and x["fields"]["status"]["name"] not in SUB_CLOSED]
        if "standardIssueTypes" in jql:
            return [out(x) for x in I if not x["fields"]["issuetype"].get("subtask") and x["fields"]["issuetype"]["name"] != "Epic" and x["fields"]["status"]["name"] not in CLOSED and x["fields"]["created"][:10] >= "2026-08-24"]
        m = re.search(r"parent in \(([^)]*)\)", jql)
        if m: ps = m.group(1).split(","); return [out(x) for x in I if (x["fields"].get("parent") or {}).get("key") in ps]
        m = re.search(r"key in \(([^)]*)\)", jql)
        if m: return [out(self.issues[k]) for k in m.group(1).split(",") if k in self.issues]
        raise AssertionError(jql)


@pytest.fixture
def run(tmp_path, monkeypatch):
    def go(issues, ignore=None, discovery_fails=False):
        w = World(issues, discovery_fails); monkeypatch.setattr(R, "api", w.api); monkeypatch.setattr(R, "search", w.search); monkeypatch.setattr(R, "DATA", tmp_path)
        if ignore is not None: (tmp_path / "backlog_ignore.json").write_text(__import__("json").dumps(ignore))
        return {i["k"]: i for i in R.build_backlog(write=False)["items"]}
    return go


ENTER26 = sp_h("2026-12-16T10:00", "", "Sprint 26")
MOVE = "2026-12-21T11:56"


def A(cur=(26,), hist=None, key="PROD-1", status="In Progress", created="2026-11-01T09:00"):
    n = cur[0] if cur else None
    h = hist if hist is not None else ([sp_h("2026-12-16T10:00", "", "Sprint 26")] if cur == (26,) else [sp_h("2026-11-30T10:00", "", "Sprint 25")] if cur == (25,) else [])
    return mk(key, cur=cur, hist=h, status=status, created=created)


def T(key="PROD-3", parent="PROD-2", moves=((MOVE, "PROD-1", "PROD-2"),), status="Backlog", ty="Story sub-task", **kw):
    return mk(key, ty=ty, parent=parent, status=status, hist=[pa(w, a, b) for w, a, b in moves], **kw)


def B(key="PROD-2", **kw): return mk(key, **kw)


def left(r, k="PROD-2"): return (r[k]["left"], r[k]["leftOn"]) if k in r else None


# ---- the destination story, in every state (task open, moved out of an active sprint story A)
def test_s01_dest_backlog_story_made_later(run):
    r = run([A(), B(), T()]); assert left(r) == (26, "2026-12-21") and r["PROD-2"]["tasks"][0]["mv"] == {"from": "PROD-1", "on": "2026-12-21"}

def test_s02_old_parent_in_a_closed_sprint(run):
    a = mk("PROD-1", cur=(25,), hist=[sp_h("2026-11-30T10:00", "", "Sprint 25")]); assert left(run([a, B(), T(moves=(("2026-12-02T10:00", "PROD-1", "PROD-2"),))])) == (25, "2026-12-02")

def test_s03_old_parent_in_a_future_sprint_that_never_started(run):
    a = mk("PROD-1", cur=(27,), hist=[sp_h("2026-12-10T10:00", "", "Sprint 27")]); assert run([a, B(), T()]) == {}

def test_s04_old_parent_in_no_sprint(run): assert run([mk("PROD-1"), B(), T()]) == {}

def test_s05_dest_created_before_the_window_is_found(run):
    """THE GAP: the story query only reads stories created since 24 Aug, so an older backlog story that received the task was never looked at."""
    assert left(run([A(), B(created="2026-05-01T09:00"), T()])) == (26, "2026-12-21")

def test_s06_dest_in_an_active_sprint_is_not_backlog(run): assert run([A(), B(cur=(26,), hist=[ENTER26]), T()]) == {}

def test_s07_dest_in_a_future_sprint_is_not_backlog(run): assert run([A(), B(cur=(27,), hist=[sp_h("2026-12-10T10:00", "", "Sprint 27")]), T()]) == {}

def test_s08_dest_left_an_older_sprint_but_the_task_left_a_newer_one(run):
    """THE GAP: the story kept its own older entry (Sprint 24) and the newer move (out of Sprint 26) was ignored."""
    b = B(hist=[sp_h("2026-11-10T10:00", "", "Sprint 24"), sp_h("2026-11-23T10:00", "Sprint 24", "")]); assert left(run([A(), b, T()])) == (26, "2026-12-21")

def test_s09_dest_done_is_never_listed(run): assert run([A(), B(status="Done"), T()]) == {}
def test_s10_dest_deployed_is_never_listed(run): assert run([A(), B(status="Deployed to UAT"), T()]) == {}

def test_s11_dest_deleted_leaves_no_trace(run): assert run([A(), T()]) == {}

def test_s12_closed_task_is_not_backlog(run): assert run([A(), B(), T(status="Done")]) == {}
def test_s13_invalid_task_is_not_backlog(run): assert run([A(), B(), T(status="Invalid")]) == {}
def test_s14_in_documentation_is_still_open_work(run): assert left(run([A(), B(), T(status="In Documentation")])) == (26, "2026-12-21")
def test_s15_technical_review_is_still_open_work(run): assert left(run([A(), B(), T(status="Technical Review", labels=("documentation-task",))])) == (26, "2026-12-21")

def test_s16_move_before_the_sprint_started(run): assert run([A(), B(), T(moves=(("2026-12-10T10:00", "PROD-1", "PROD-2"),))]) == {}

def test_s17_old_parent_had_already_left_its_sprint(run):
    a = A(hist=[ENTER26, sp_h("2026-12-20T10:00", "Sprint 26", "")], cur=()); r = run([a, B(), T()])
    assert "PROD-2" not in r and left(r, "PROD-1") == (26, "2026-12-20"), "the old story itself is the backlog item; the task moved after it left, so the new story is not"

def test_s17b_task_moved_just_before_the_old_parent_left(run):
    a = A(hist=[ENTER26, sp_h("2026-12-21T12:30", "Sprint 26", "")], cur=()); assert left(run([a, B(), T()])) == (26, "2026-12-21")

def test_s18_chain_a_to_b_to_c_all_in_no_sprint(run):
    r = run([A(), B("PROD-2"), B("PROD-4"), T(parent="PROD-4", moves=((MOVE, "PROD-1", "PROD-2"), ("2026-12-22T10:00", "PROD-2", "PROD-4")))])
    assert left(r, "PROD-4") == (26, "2026-12-21") and r["PROD-4"]["tasks"][0]["mv"]["from"] == "PROD-2", "the task left Sprint 26 on 21 Dec with A; C is where it is now"

def test_s19_a_to_b_and_back_to_a(run):
    assert run([A(), B(), T(parent="PROD-1", moves=((MOVE, "PROD-1", "PROD-2"), ("2026-12-22T10:00", "PROD-2", "PROD-1")))]) == {}

def test_s20_old_parent_left_empty_stays_out_of_the_backlog(run):
    r = run([A(), B(), T()]); assert "PROD-1" not in r, "A is still in its sprint with no tasks: nothing to take again"

def test_s21_story_sprint_cleared_while_its_tasks_stayed(run):
    a = A(hist=[ENTER26, sp_h("2026-12-20T10:00", "Sprint 26", "")], cur=()); r = run([a, mk("PROD-9", ty="Story sub-task", parent="PROD-1", status="In Progress")])
    assert left(r, "PROD-1") == (26, "2026-12-20") and r["PROD-1"]["nt"] == 1

def test_s22_dest_under_an_epic(run):
    r = run([A(), B(parent="PROD-100"), T()]); assert left(r) == (26, "2026-12-21") and r["PROD-2"]["ep"] == "PROD-100"

def test_s23_a_top_level_task_turned_into_a_sub_task_keeps_its_sprint(run):
    """A Task that sat in Sprint 26 is turned into a sub-task of a backlog story (bulk move): Jira writes a parent change with no previous parent."""
    t = mk("PROD-3", ty="Story sub-task", parent="PROD-2", status="Backlog", hist=[ENTER26, pa(MOVE, "", "PROD-2"), sp_h(MOVE, "Sprint 26", "")])
    assert left(run([B(), t])) == (26, "2026-12-21")

def test_s24_task_with_an_epic_as_its_previous_parent_and_its_own_sprint(run):
    t = mk("PROD-3", ty="Story sub-task", parent="PROD-2", status="Backlog", hist=[ENTER26, pa(MOVE, "PROD-100", "PROD-2"), sp_h(MOVE, "Sprint 26", "")]); assert left(run([B(), t])) == (26, "2026-12-21")

def test_s25_two_old_stories_feed_one_backlog_story(run):
    a1 = mk("PROD-1", cur=(25,), hist=[sp_h("2026-11-30T10:00", "", "Sprint 25")]); a2 = mk("PROD-5", cur=(26,), hist=[ENTER26])
    r = run([a1, a2, B(), T(moves=(("2026-12-02T10:00", "PROD-1", "PROD-2"),)), T(key="PROD-4", moves=((MOVE, "PROD-5", "PROD-2"),))]); assert left(r) == (26, "2026-12-21") and r["PROD-2"]["nt"] == 2

def test_s26_dest_bug_type_top_level(run): assert left(run([A(), mk("PROD-2", ty="Bug"), T()])) == (26, "2026-12-21")

def test_s27_old_parent_was_the_stray_sprint_25_cleaned_up_on_11_dec(run):
    a = mk("PROD-1", cur=(), hist=[sp_h("2026-12-11T10:00", "", "Sprint 25")]); assert run([a, B(), T(moves=(("2026-12-12T10:00", "PROD-1", "PROD-2"),))], ignore={"sprint25": ["PROD-1"], "exclude": []}) == {}

def test_s28_task_moved_just_before_old_parent_left_and_dest_hidden_in_exclude(run):
    assert run([A(), B(), T()], ignore={"sprint25": [], "exclude": ["PROD-2"]}) == {}

def test_s29_old_parent_in_two_sprints_takes_the_newest(run):
    a = mk("PROD-1", cur=(25, 26), hist=[sp_h("2026-11-30T10:00", "", "Sprint 25"), sp_h("2026-12-16T10:00", "Sprint 25", "Sprint 25, Sprint 26")]); assert left(run([a, B(), T()])) == (26, "2026-12-21")

def test_s30_one_open_one_closed_task_moved_in(run):
    r = run([A(), B(), T(), T(key="PROD-4", status="Done")]); assert r["PROD-2"]["nt"] == 1 and r["PROD-2"]["tasks"][0]["k"] == "PROD-3"

def test_s31_dest_story_moved_twice_between_sprints_then_gets_a_task(run):
    b = B(hist=[sp_h("2026-11-30T10:00", "", "Sprint 25"), sp_h("2026-12-10T10:00", "Sprint 25", ""), sp_h("2026-12-16T10:00", "", "Sprint 26"), sp_h("2026-12-18T10:00", "Sprint 26", "")])
    assert left(run([A(), b, T()])) == (26, "2026-12-21")

def test_s32_a_move_between_two_stories_in_the_same_sprint_is_no_backlog(run):
    assert run([A(), B(cur=(26,), hist=[ENTER26]), T()]) == {}

def test_s33_discovery_failure_falls_back_to_the_stories_already_read(run):
    assert left(run([A(), B(), T()], discovery_fails=True)) == (26, "2026-12-21")

def test_s34_dest_old_and_discovery_failure_is_the_known_blind_spot(run):
    assert run([A(), B(created="2026-05-01T09:00"), T()], discovery_fails=True) == {}, "documented: without the discovery query an old story cannot be found"

def test_s35_task_moved_to_a_story_that_got_its_sprint_back_later(run):
    b = B(cur=(27,), hist=[sp_h("2026-12-30T10:00", "", "Sprint 27")]); assert run([A(), b, T()]) == {}

def test_s36_old_parent_left_the_sprint_before_it_began_replanning(run):
    a = mk("PROD-1", cur=(27,), hist=[sp_h("2026-12-10T10:00", "", "Sprint 27")]); assert run([a, B(), T(moves=(("2026-12-12T10:00", "PROD-1", "PROD-2"),))]) == {}


# ---- 27 Dec 2026: a sub-task that carries its OWN sprint and loses it while its story stays in a sprint (PROD-4207 / 4199 / 4224 audit)
@pytest.fixture
def full(tmp_path, monkeypatch):
    def go(issues):
        w = World(issues); monkeypatch.setattr(R, "api", w.api); monkeypatch.setattr(R, "search", w.search); monkeypatch.setattr(R, "DATA", tmp_path)
        return R.build_backlog(write=False)
    return go


def OWN(key="PROD-3", parent="PROD-2", cur=(), hist=None, status="Backlog", **kw):
    h = hist if hist is not None else [sp_h("2026-12-16T10:00", "", "Sprint 26"), sp_h("2026-12-22T10:00", "Sprint 26", "")]
    return mk(key, ty="Story sub-task", parent=parent, cur=cur, hist=h, status=status, **kw)


def story_in_26(): return B(cur=(26,), hist=[ENTER26], status="In Progress")


def test_s37_none_to_26_to_removed_while_the_story_stays(full):
    r = full([story_in_26(), OWN()])
    assert r["items"] == [] and [(t["k"], t["left"], t["leftOn"], t["parent"]) for t in r["outTasks"]] == [("PROD-3", 26, "2026-12-22", "PROD-2")]

def test_s38_none_to_26_to_removed_to_27_is_no_backlog(full):
    assert full([story_in_26(), OWN(cur=(27,), hist=[sp_h("2026-12-16T10:00", "", "Sprint 26"), sp_h("2026-12-22T10:00", "Sprint 26", "Sprint 27")])])["outTasks"] == []

def test_s39_closed_or_deleted_sub_task_is_not_listed(full):
    assert full([story_in_26(), OWN(status="Done")])["outTasks"] == [] and full([story_in_26()])["outTasks"] == []

def test_s40_removed_within_two_hours_is_a_mis_move(full):
    assert full([story_in_26(), OWN(hist=[sp_h("2026-12-22T10:00", "", "Sprint 26"), sp_h("2026-12-22T10:30", "Sprint 26", "")])])["outTasks"] == []

def test_s41_removal_before_the_sprint_started_is_replanning(full):
    assert full([story_in_26(), OWN(hist=[sp_h("2026-12-01T10:00", "", "Sprint 27"), sp_h("2026-12-02T10:00", "Sprint 27", "")])])["outTasks"] == []

def test_s42_reparented_task_is_handled_by_its_story_not_listed_twice(full):
    r = full([A(), B(), T()]); assert "PROD-2" in {i["k"] for i in r["items"]} and r["outTasks"] == []

def test_s43_schema_is_backward_compatible(full):
    r = full([story_in_26(), OWN()]); assert {"asOf", "from", "sprints", "items"} <= set(r)
