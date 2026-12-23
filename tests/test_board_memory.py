"""The dashboard's own memory of the sprint board (data/board_memory.json), compared with a fake Jira on every pull."""
import datetime as dt, importlib.util, json, pathlib, sys
import pytest

pytestmark = pytest.mark.guard
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from board_fakes import Jira, issue, sprint_hist, parent_hist
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

T1 = dt.datetime(2026, 12, 23, 5, 0, tzinfo=dt.timezone.utc)
T2 = T1 + dt.timedelta(days=1)
T3 = T2 + dt.timedelta(days=1)
SPR = {1195: "Sprint 24", 1229: "Sprint 25"}


def world(*issues): return {x["key"]: x for x in issues}


def base():
    return world(
        issue("PROD-1", "Epic", status="In Progress"),
        issue("PROD-10", "Story", [24, 25], parent="PROD-1", subs=["PROD-11", "PROD-12"], hist=[sprint_hist("2026-11-10T10:00:00.000+0530", "", "Sprint 24"), sprint_hist("2026-11-23T10:00:00.000+0530", "Sprint 24", "Sprint 24, Sprint 25")]),
        issue("PROD-11", "Story sub-task", [24, 25], parent="PROD-10", parent_ty="Story", oe=8),
        issue("PROD-12", "Story sub-task", [25], parent="PROD-10", parent_ty="Story", oe=4),
        issue("PROD-20", "Story", [25], parent="PROD-1", oe=6),                    # a story with no sub-tasks and its own estimate
        issue("PROD-30", "Story", [25], parent="PROD-1"),                          # a story with neither
    )


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "DATA", tmp_path)
    def run(jira, now):
        monkeypatch.setattr(R, "api", jira.api); monkeypatch.setattr(R, "search", jira.search)
        meta = R.build_board_memory(now)
        return json.loads((tmp_path / "board_memory.json").read_text())
    return run, tmp_path


def rows(m): return {r["k"]: r for r in m["rows"]}


def kinds(m): return sorted((d["kind"], d["key"]) for d in m["discrepancies"])


def test_first_run_seeds_from_the_change_logs(env):
    run, _ = env; m = run(Jira(SPR, base()), T1)
    r = rows(m)
    assert m["meta"]["first_seed"] and m["meta"]["rows"] == 6
    ev = [(e["kind"], e["sprint"]) for e in r["PROD-10"]["ev"] if e["kind"] in ("entered", "left")]
    assert ev == [("entered", "S24"), ("entered", "S25")]
    assert r["PROD-10"]["ev"][0]["at"] == "2026-11-10T10:00+05:30"            # IST, to the minute
    assert [e["kind"] for e in r["PROD-12"]["ev"]] == ["entered"] and r["PROD-12"]["ev"][0]["to"] == "at creation"      # created in the sprint, so no change-log entry
    assert r["PROD-11"]["p"] == "PROD-10" and r["PROD-11"]["ep"] == "PROD-1" and r["PROD-10"]["ep"] == "PROD-1"       # a sub-task carries its story's epic
    assert r["PROD-1"]["ty"] == "Epic" and m["discrepancies"] == [] and m["meta"]["all_match"]
    assert set(r["PROD-10"]) >= {"k", "ty", "t", "p", "ep", "a", "s", "sn", "ns", "oe", "ev"}


def test_counts_a_story_with_its_own_estimate_and_no_subtasks_as_one_task(env):
    run, _ = env; m = run(Jira(SPR, base()), T1)
    s25 = m["counts"]["S25"]["live"]
    # Sprint 25: stories PROD-10, 20, 30; tasks PROD-11, PROD-12 and PROD-20 (own estimate, no sub-tasks); PROD-30 has neither and is only a story
    assert s25 == {"stories": 3, "tasks": 3, "stories_as_tasks": 1}, s25
    assert m["counts"]["S24"]["live"] == {"stories": 1, "tasks": 1, "stories_as_tasks": 0}
    assert all(c["match"] for c in m["counts"].values())


def test_second_run_only_appends(env):
    run, _ = env; j = Jira(SPR, base()); m1 = run(j, T1)
    j.issues["PROD-12"]["fields"]["status"]["name"] = "Done"
    j.issues["PROD-12"]["fields"]["assignee"] = {"displayName": "Sumit Patil"}
    j.issues["PROD-40"] = issue("PROD-40", "Story", [25], parent="PROD-1", oe=3, created="2026-12-24T09:00:00.000+0530", hist=[sprint_hist("2026-12-24T09:05:00.000+0530", "", "Sprint 25")])
    m2 = run(j, T2); a, b = rows(m1), rows(m2)
    for k in a:
        assert b[k]["ev"][:len(a[k]["ev"])] == a[k]["ev"], k                      # nothing already written changes
    new = b["PROD-12"]["ev"][len(a["PROD-12"]["ev"]):]
    assert [(e["kind"], e["from"], e["to"]) for e in new] == [("status", "In Progress", "Done"), ("assignee", "Nikita", "Sumit")]
    assert "PROD-40" in b and m2["meta"]["new_this_pull"] == 1 and m2["meta"]["pulls"] == 2 and not m2["meta"]["first_seed"]
    assert m2["discrepancies"] == [], "a new ticket that entered after the last pull is normal, not a discrepancy"


def test_silent_move_is_found_and_stays_listed(env):
    run, _ = env; j = Jira(SPR, base()); run(j, T1)
    j.issues["PROD-12"]["fields"]["customfield_10020"] = []                      # gone from the sprint, and the change log says nothing
    m = run(j, T2)
    assert kinds(m) == [("silent_move", "PROD-12")]
    d = m["discrepancies"][0]
    assert d["sprint"] == "S25" and "change log has no entry" in d["detail"] and d["seen_at"].startswith("2026-12-24")
    assert set(d) == {"key", "sprint", "kind", "detail", "seen_at"}
    assert [e["kind"] for e in rows(m)["PROD-12"]["ev"]][-1] == "left" and rows(m)["PROD-12"]["sn"] == []
    m3 = run(j, T3)
    assert kinds(m3) == [("silent_move", "PROD-12")], "the finding stays until someone looks at it"


def test_a_move_the_change_log_explains_is_not_a_discrepancy(env):
    run, _ = env; j = Jira(SPR, base()); run(j, T1)
    x = j.issues["PROD-12"]; x["fields"]["customfield_10020"] = []
    x["changelog"]["histories"].append(sprint_hist("2026-12-23T18:00:00.000+0530", "Sprint 25", ""))
    m = run(j, T2)
    assert m["discrepancies"] == []
    last = rows(m)["PROD-12"]["ev"][-1]
    assert last["kind"] == "left" and last["at"] == "2026-12-23T18:00+05:30" and "silent" not in last


def test_old_history_does_not_explain_a_new_silent_move(env):
    run, _ = env; j = Jira(SPR, base())
    j.issues["PROD-12"]["changelog"]["histories"].append(sprint_hist("2026-11-01T10:00:00.000+0530", "Sprint 25", ""))      # an old removal of Sprint 25 (it was added back at creation of the data, unexplained now)
    run(j, T1); j.issues["PROD-12"]["fields"]["customfield_10020"] = []
    assert ("silent_move", "PROD-12") in kinds(run(j, T2))


def test_parent_change_without_a_record_and_with_one(env):
    run, _ = env; j = Jira(SPR, base()); run(j, T1)
    j.issues["PROD-12"]["fields"]["parent"] = {"key": "PROD-20", "fields": {"issuetype": {"name": "Story"}}}              # silent (the Zippy bulk move)
    j.issues["PROD-11"]["fields"]["parent"] = {"key": "PROD-20", "fields": {"issuetype": {"name": "Story"}}}
    j.issues["PROD-11"]["changelog"]["histories"].append(parent_hist("2026-12-23T19:00:00.000+0530", "PROD-10", "PROD-20"))   # recorded
    m = run(j, T2)
    assert kinds(m) == [("reparented", "PROD-12")]
    assert rows(m)["PROD-12"]["p"] == "PROD-20" and rows(m)["PROD-11"]["p"] == "PROD-20"
    ev = [e for e in rows(m)["PROD-11"]["ev"] if e["kind"] == "reparented"]
    assert ev == [{"at": "2026-12-23T19:00+05:30", "kind": "reparented", "from": "PROD-10", "to": "PROD-20"}]
    assert rows(m)["PROD-12"]["ep"] == "PROD-1"


def test_deleted_ticket(env):
    run, _ = env; j = Jira(SPR, base()); run(j, T1)
    del j.issues["PROD-30"]
    m = run(j, T2)
    assert kinds(m) == [("deleted_in_jira", "PROD-30")] and rows(m)["PROD-30"]["del"].startswith("2026-12-24")
    assert "PROD-30" not in {d["key"] for d in m["discrepancies"] if d["kind"] != "deleted_in_jira"}
    assert m["counts"]["S25"]["live"]["stories"] == 2 and m["counts"]["S25"]["memory"]["stories"] == 2, "a deleted ticket leaves the counts of both"
    assert kinds(run(j, T3)) == [("deleted_in_jira", "PROD-30")]


def test_missing_in_memory_when_it_entered_before_the_last_pull(env):
    run, _ = env; j = Jira(SPR, base()); run(j, T1)
    j.issues["PROD-50"] = issue("PROD-50", "Story", [25], oe=2, created="2026-12-20T09:00:00.000+0530", hist=[sprint_hist("2026-12-20T09:05:00.000+0530", "", "Sprint 25")])
    m = run(j, T2)
    assert kinds(m) == [("missing_in_memory", "PROD-50")]


def test_seed_flags_a_ticket_the_change_log_puts_in_a_sprint_but_jira_does_not(env):
    run, _ = env
    w = base(); w["PROD-60"] = issue("PROD-60", "Story", [25], oe=2, hist=[sprint_hist("2026-11-10T10:00:00.000+0530", "", "Sprint 24"), sprint_hist("2026-11-23T10:00:00.000+0530", "Sprint 24", "Sprint 25")])
    w["PROD-60"]["fields"]["customfield_10020"] = [{"name": "Sprint 25", "state": "active"}]
    w["PROD-61"] = issue("PROD-61", "Story", [25], oe=2, hist=[sprint_hist("2026-11-10T10:00:00.000+0530", "", "Sprint 24")])        # Jira shows only Sprint 25, the log says Sprint 24 only
    m = run(Jira(SPR, w), T1)
    assert kinds(m) == [("silent_move", "PROD-61")]
    assert sorted(e["sprint"] for e in rows(m)["PROD-61"]["ev"] if e["kind"] == "entered") == ["S24", "S25"] and rows(m)["PROD-61"]["ev"][-1]["kind"] == "left"
    assert m["counts"]["S24"]["match"] and m["counts"]["S25"]["match"]


def test_a_broken_pull_never_wipes_the_memory(env):
    run, tmp = env; j = Jira(SPR, base()); run(j, T1)
    before = (tmp / "board_memory.json").read_text()
    j.issues = {"PROD-1": j.issues["PROD-1"]}               # Jira suddenly returns almost nothing for the sprints
    j2 = Jira(SPR, {})
    with pytest.raises(RuntimeError): run(j2, T2)
    assert (tmp / "board_memory.json").read_text() == before


def test_seed_reads_the_backlog_list_for_tickets_cleared_from_every_sprint(env):
    run, tmp = env
    w = base(); w["PROD-70"] = issue("PROD-70", "Story", [], oe=5, hist=[sprint_hist("2026-11-10T10:00:00.000+0530", "", "Sprint 24"), sprint_hist("2026-11-23T10:00:00.000+0530", "Sprint 24", "")])
    (tmp / "backlog.json").write_text(json.dumps({"items": [{"k": "PROD-70"}]}))
    m = run(Jira(SPR, w), T1)
    assert [(e["kind"], e["sprint"]) for e in rows(m)["PROD-70"]["ev"]] == [("entered", "S24"), ("left", "S24")] and m["discrepancies"] == []


def test_file_stays_small_and_compact(env):
    run, tmp = env
    w = base()
    for i in range(300): w[f"PROD-{1000 + i}"] = issue(f"PROD-{1000 + i}", "Story sub-task", [24, 25], parent="PROD-10", parent_ty="Story", oe=2, title="Some reasonably long ticket title for a sub-task " + str(i))
    run(Jira(SPR, w), T1); text = (tmp / "board_memory.json").read_text()
    assert len(text) < 400_000 and "\n" not in text and ": " not in text[:2000]
