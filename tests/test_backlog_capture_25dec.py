"""Backlog capture from Jira's own change log, every ticket type (25 Dec 2026, Chetan: "capture from the change log of every ticket so any manipulation is captured at the next pull").
A fake Jira answers the queries build_backlog sends. No earlier pull is needed: everything is read from the change logs of that moment."""
import importlib.util, pathlib, re, pytest
from board_fakes import issue, sprint_hist

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh_bl", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def pa(when, frm, to): return {"created": when, "items": [{"field": "IssueParentAssociation", "from": "1", "fromString": frm, "to": "2", "toString": to}]}


class World:
    def __init__(self, issues): self.issues = {x["key"]: x for x in issues}

    def api(self, path, body=None, method=None):
        if "/board/" in path: return {"values": [{"id": 25, "name": "Sprint 25", "state": "closed", "startDate": "2026-11-30T03:30:00.000Z"}, {"id": 26, "name": "Sprint 26", "state": "active", "startDate": "2026-12-16T03:30:00.000Z"}], "isLast": True}
        raise AssertionError(path)

    def search(self, jql, fields, expand=None):
        import copy
        def out(x):
            y = copy.deepcopy(x)
            if not expand: y.pop("changelog", None)
            return y
        if "standardIssueTypes" in jql: return [out(x) for x in self.issues.values() if not x["fields"]["issuetype"].get("subtask") and x["fields"]["issuetype"]["name"] != "Epic" and x["fields"]["status"]["name"] not in ("Done", "Deployed to UAT", "Deployed to Prod")]
        m = re.search(r"parent in \(([^)]*)\)", jql)
        if m: ps = m.group(1).split(","); return [out(x) for x in self.issues.values() if (x["fields"].get("parent") or {}).get("key") in ps]
        m = re.search(r"key in \(([^)]*)\)", jql)
        if m: return [out(self.issues[k]) for k in m.group(1).split(",") if k in self.issues]
        raise AssertionError(jql)


@pytest.fixture
def run(tmp_path, monkeypatch):
    def go(issues):
        w = World(issues); monkeypatch.setattr(R, "api", w.api); monkeypatch.setattr(R, "search", w.search); monkeypatch.setattr(R, "DATA", tmp_path)
        return {i["k"]: i for i in R.build_backlog(write=False)["items"]}
    return go


def story(key, sprints=(), hist=None, status="Backlog", **kw): return issue(key, "Story", sprints=sprints, status=status, hist=hist, parent="PROD-1", **kw)
def task(key, parent, hist=None, oe=2, status="Backlog", ty="Story sub-task"): return issue(key, ty, parent=parent, parent_ty="Story", status=status, hist=hist, oe=oe)


def test_none_to_x_removed_to_y_removed_is_captured_at_the_last_sprint_it_left(run):
    h = [sprint_hist("2026-12-01T10:00:00.000+0530", "", "Sprint 25"), sprint_hist("2026-12-11T18:00:00.000+0530", "Sprint 25", ""), sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26"), sprint_hist("2026-12-20T11:00:00.000+0530", "Sprint 26", "")]
    r = run([story("PROD-10", hist=h), task("PROD-11", "PROD-10")]); assert r["PROD-10"]["left"] == 26 and r["PROD-10"]["leftOn"] == "2026-12-20", r


def test_a_story_that_is_back_in_a_sprint_is_not_in_the_backlog(run):
    h = [sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26"), sprint_hist("2026-12-20T11:00:00.000+0530", "Sprint 26", ""), sprint_hist("2026-12-20T12:00:00.000+0530", "", "Sprint 26")]
    assert "PROD-10" not in run([story("PROD-10", sprints=(26,), hist=h), task("PROD-11", "PROD-10")])


def test_a_subtask_moved_out_of_a_sprint_story_into_a_backlog_story_is_captured_with_where_it_came_from(run):
    old = story("PROD-20", sprints=(26,), hist=[sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26")])
    new = story("PROD-21", created="2026-12-21T09:00:00.000+0530")      # made in the backlog: no sprint history of its own
    t = task("PROD-22", "PROD-21", hist=[pa("2026-12-21T11:56:00.000+0530", "PROD-20", "PROD-21")], oe=2)
    r = run([old, new, t, task("PROD-23", "PROD-20")])
    assert "PROD-21" in r and r["PROD-21"]["left"] == 26 and r["PROD-21"]["leftOn"] == "2026-12-21", r.keys()
    assert r["PROD-21"]["tasks"][0]["mv"] == {"from": "PROD-20", "on": "2026-12-21"} and r["PROD-21"]["rem"] == 2


def test_a_subtask_that_never_moved_is_not_a_backlog_item_and_makes_no_story_a_backlog_story(run):
    s = story("PROD-30", sprints=(26,), hist=[sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26")])
    assert run([s, task("PROD-31", "PROD-30")]) == {}


def test_a_backlog_story_with_only_a_move_between_two_sprint_stories_is_not_captured(run):
    a = story("PROD-40", sprints=(26,), hist=[sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26")]); b = story("PROD-41", sprints=(26,), hist=[sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26")])
    assert run([a, b, task("PROD-42", "PROD-41", hist=[pa("2026-12-18T10:00:00.000+0530", "PROD-40", "PROD-41")])]) == {}


def test_a_deleted_ticket_is_never_listed(run):
    r = run([story("PROD-50", hist=[sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26"), sprint_hist("2026-12-20T11:00:00.000+0530", "Sprint 26", "")])])
    assert "PROD-51" not in r and "PROD-50" in r      # PROD-51 does not exist in Jira (like PROD-4226): it cannot appear


def test_a_story_whose_tasks_are_all_closed_is_not_listed_and_a_closed_story_neither(run):
    h = [sprint_hist("2026-12-16T10:00:00.000+0530", "", "Sprint 26"), sprint_hist("2026-12-20T11:00:00.000+0530", "Sprint 26", "")]
    assert "PROD-60" not in run([story("PROD-60", hist=h), task("PROD-61", "PROD-60", status="Done")])
    assert "PROD-62" not in run([story("PROD-62", hist=h, status="Done")])


def test_a_top_level_story_removed_from_a_sprint_is_captured_without_any_earlier_pull(run):
    h = [sprint_hist("2026-12-16T23:44:00.000+0530", "", "Sprint 26"), sprint_hist("2026-12-20T11:13:00.000+0530", "Sprint 26", "")]
    r = run([story("PROD-4128", hist=h)]); assert r["PROD-4128"]["left"] == 26, r


def test_a_move_made_before_the_parents_sprint_started_does_not_capture_the_story(run):
    """PROD-3883: its tasks moved on 4 Nov from a Sprint 16 story that only got Sprint 25 later (the stray Sprint 25 of the 11 Dec clean-up)."""
    old = story("PROD-70", sprints=(25,), hist=[sprint_hist("2026-12-11T10:00:00.000+0530", "", "Sprint 25")])
    new = story("PROD-71", created="2026-11-04T09:00:00.000+0530")
    t = task("PROD-72", "PROD-71", hist=[pa("2026-11-04T11:56:00.000+0530", "PROD-70", "PROD-71")])
    assert "PROD-71" not in run([old, new, t])
