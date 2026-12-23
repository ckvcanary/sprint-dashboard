"""Fixes from the 24 Dec 2026 Jira audit (state/jira-audit-5-sprints-20261224.md), and the proof that every pull really ran.
A. time logged on tickets that later left their sprint for the backlog counts as Logged in the sprint the ticket was in when the time was logged
B. an unassigned ticket's time counts for the person who logged it (Logged only, no estimate)
C. tickets of any project in the board's sprints are pulled (SUP-49)
Pull proof: every runs.json row that says it pulled carries a GitHub run id that GitHub confirms (tests/audit_pulls.py)."""
import datetime as dt, json, pathlib, re, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "tests"))
import refresh as R  # noqa: E402
import audit_pulls as AP  # noqa: E402

pytestmark = pytest.mark.guard
STARTS = {"S21": "2026-09-28", "S22": "2026-10-12", "S23": "2026-10-26", "S24": "2026-11-09", "S25": "2026-11-30"}
WINS = {"S21": ("2026-09-28", "2026-10-09"), "S22": ("2026-10-12", "2026-10-23"), "S23": ("2026-10-26", "2026-11-06"), "S24": ("2026-11-09", "2026-11-20"), "S25": ("2026-11-30", "2026-12-11")}


def log(started, h, who):
    return {"id": str(abs(hash((started, h, who))) % 10**8), "started": started, "timeSpentSeconds": int(h * 3600), "author": {"displayName": who}}


def iss(key, ty="Sub-task", parent=None, who="Sumit Patil", logs=(), hist=(), subs=()):
    f = {"issuetype": {"name": ty, "subtask": "ub-task" in ty}, "assignee": {"displayName": who} if who else None, "customfield_10020": [], "subtasks": [{"key": s} for s in subs],
         "worklog": {"worklogs": list(logs), "total": len(logs)}, "timeoriginalestimate": 3600 * 4, "summary": key, "status": {"name": "In Testing"}}
    if parent: f["parent"] = {"key": parent}
    return {"key": key, "id": key[5:], "fields": f, "changelog": {"histories": list(hist)}}


def sp(when, frm, to): return {"created": when, "items": [{"field": "Sprint", "fromString": frm, "toString": to}]}
def pa(when, frm, to): return {"created": when, "items": [{"field": "IssueParentAssociation", "from": "1" if frm else None, "fromString": frm, "to": "2", "toString": to}]}      # as Jira writes it: no 'from' at creation


def run_left(monkeypatch, gone, parents):
    def search(jql, fields, expand=None):
        if "sprint is EMPTY" in jql: return gone
        m = re.search(r"key in \(([^)]*)\)", jql)
        if m: return [parents[k] for k in m.group(1).split(",") if k in parents]      # a deleted parent is simply not returned
        raise AssertionError(jql)
    monkeypatch.setattr(R, "search", search); monkeypatch.setattr(R, "api", lambda *a, **k: {"worklogs": []})
    return R.left_logs(STARTS, WINS)


def test_a_sub_task_follows_its_parent_sprint_at_the_moment_the_time_was_logged(monkeypatch):
    story = iss("PROD-3979", "Story", hist=[sp("2026-11-19T11:36:00.000+0530", "Sprint 24", ""), sp("2026-11-30T18:40:00.000+0530", "", "Sprint 25"), sp("2026-12-11T18:57:00.000+0530", "Sprint 25", "")])
    t = iss("PROD-3813", parent="PROD-3979", logs=[log("2026-11-12T12:00:00.000+0530", 6, "Sumit Patil"), log("2026-11-25T12:00:00.000+0530", 3, "Sumit Patil"), log("2026-12-03T12:00:00.000+0530", 2, "Sumit Patil")])
    out = run_left(monkeypatch, [t], {"PROD-3979": story})
    assert out == {"S24": [("2026-11-12", 6.0, "Sumit")], "S25": [("2026-12-03", 2.0, "Sumit")]}, "25 Nov: the story sat in no sprint, so that time counts nowhere"


def test_a_deleted_parent_falls_back_to_the_sprint_whose_window_holds_the_day(monkeypatch):
    t = iss("PROD-3801", parent="PROD-3979", logs=[log("2026-10-29T12:00:00.000+0530", 8, "Sumit Patil")], hist=[pa("2026-11-10T23:06:00.000-0500", "PROD-3774", "PROD-3979")])      # PROD-3774 was deleted
    story = iss("PROD-3979", "Story", hist=[sp("2026-11-19T11:36:00.000+0530", "Sprint 24", "")])
    assert run_left(monkeypatch, [t], {"PROD-3979": story}) == {"S23": [("2026-10-29", 8.0, "Sumit")]}


def test_no_parent_at_creation_means_the_parent_linked_next(monkeypatch):
    """PROD-3607: Jira links a new sub-task to its parent a moment after it is created; time logged on that first morning belongs to that parent's sprint (Sprint 21 for PROD-3589)."""
    par = iss("PROD-3589", "New Feature", hist=[sp("2026-10-08T12:00:00.000+0530", "", "Sprint 21"), sp("2026-12-11T18:00:00.000+0530", "Sprint 21", "")])
    t = iss("PROD-3607", parent="PROD-3589", who="Aditi Mishra", logs=[log("2026-10-12T10:00:00.000+0530", 2, "Aditi Mishra")], hist=[pa("2026-10-12T02:04:05.000-0400", None, "PROD-3589")])
    assert R.parent_periods(t)[0][1] == "PROD-3589"
    assert run_left(monkeypatch, [t], {"PROD-3589": par}) == {"S21": [("2026-10-12", 2.0, "Aditi")]}


def test_a_top_level_ticket_uses_its_own_sprint_history(monkeypatch):
    t = iss("PROD-3543", "Story", who="Chetan Kumar Verma", logs=[log("2026-10-15T12:00:00.000+0530", 16, "Chetan Kumar Verma")], hist=[sp("2026-12-11T18:00:00.000+0530", "Sprint 21", "")])
    assert run_left(monkeypatch, [t], {}) == {"S21": [("2026-10-15", 16.0, "Chetan")]}, "it sat in Sprint 21 until 11 Dec"


def test_never_in_a_sprint_outside_the_team_before_the_start_or_with_sub_tasks_counts_nowhere(monkeypatch):
    never = iss("PROD-4081", parent="PROD-4084", who="Rushikesh Jagtap", logs=[log("2026-12-02T12:00:00.000+0530", 2, "Rushikesh Jagtap")])
    story = iss("PROD-4084", "Story")
    outsider = iss("PROD-1", "Story", logs=[log("2026-11-12T12:00:00.000+0530", 5, "Robert Thomas")], hist=[sp("2026-11-30T12:00:00.000+0530", "Sprint 24", "")])
    early = iss("PROD-2", "Story", logs=[log("2026-11-05T12:00:00.000+0530", 5, "Sumit Patil")], hist=[sp("2026-11-01T12:00:00.000+0530", "", "Sprint 24"), sp("2026-11-30T12:00:00.000+0530", "Sprint 24", "")])
    parent = iss("PROD-3", "Story", logs=[log("2026-11-12T12:00:00.000+0530", 5, "Sumit Patil")], subs=["PROD-4"], hist=[sp("2026-11-30T12:00:00.000+0530", "Sprint 24", "")])
    assert run_left(monkeypatch, [never, outsider, early, parent], {"PROD-4084": story}) == {}


def test_unassigned_ticket_time_counts_for_the_india_team_member_who_logged_it(monkeypatch):
    src = (ROOT / "scripts" / "refresh.py").read_text()
    assert "for d, h, who in inwin:                      # the time still counts as Logged for the person who logged it" in src and 'if who in TEAM: ppl[who]["logs"][d] += h' in src
    s26 = [{"id": 1261, "startDate": "2026-12-16T05:30:00.000+0000"}]
    found = [iss("PROD-9", who=None, logs=[log("2026-12-03T10:00:00.000+0530", 8, "Nikita Rao"), log("2026-12-03T11:00:00.000+0530", 1, "Robert Thomas")])]
    found[0]["fields"]["customfield_10020"] = s26
    monkeypatch.setattr(R, "full_worklogs", lambda x: x["fields"]["worklog"]["worklogs"])
    assert R.moved_on_logs("2026-12-01", "2026-12-11", set(), found=found) == [("2026-12-03", 8.0, "Nikita")], "only the India team member's hours"


def test_the_sprint_search_has_no_project_filter_so_sup_tickets_come_in():
    assert R.sprint_jql(1229) == "sprint = 1229 AND issuetype != Epic ORDER BY key"
    src = (ROOT / "scripts" / "refresh.py").read_text()
    assert 'search(f"sprint = {sid} ORDER BY key", BM_FIELDS)' in src, "the board check reads every project too"
    assert "project = PROD AND sprint =" not in src


def test_worklog_searches_ask_one_day_more_for_the_us_eastern_date():
    assert R.window_jql("2026-11-09", "2026-11-20") == 'project = PROD AND issuetype != Epic AND worklogDate >= "2026-11-08" AND worklogDate <= "2026-11-21" ORDER BY key'


def test_page_shows_the_moved_hours_note_again():
    src = (ROOT / "template.html").read_text()
    assert "if ('moved' in p) p.moved = numMap(p.moved);" in src, "moved is hours by day; turning it into one number hid the note"


# ------------------------------------------------------------------ pull proof (tests/audit_pulls.py) against pretend GitHub data
NOW = dt.datetime(2026, 12, 26, 12, 0, tzinfo=dt.timezone.utc); SINCE = NOW - dt.timedelta(days=3)


def gh(i, started, concl="success", event="workflow_dispatch", status="completed"):
    return {"id": i, "run_started_at": started, "created_at": started, "updated_at": started, "conclusion": concl, "event": event, "status": status}


def row(at, run=None, ok=True, trig="schedule", ev="workflow_dispatch"):
    r = {"at": at, "trigger": trig, "ok": ok}
    if run: r.update({"run": str(run), "ev": ev})
    return r


def test_every_pulled_row_matches_a_successful_run_and_every_run_has_a_row():
    rows = [row("2026-12-25T05:20:40Z", 101), row("2026-12-25T06:00:00Z", 102, trig="stood-down", ev="schedule"), row("2026-12-25T13:20:30Z", 103, trig="manual")]
    runs = [gh(101, "2026-12-25T05:20:20Z"), gh(102, "2026-12-25T05:59:50Z", event="schedule"), gh(103, "2026-12-25T13:20:10Z")]
    assert AP.audit(rows, runs, NOW, SINCE) == ([], [])


@pytest.mark.parametrize("rows,runs,word", [
    ([row("2026-12-25T05:20:40Z", 999)], [], "is not a run of refresh.yml"),                                                     # a made-up run id
    ([row("2026-12-25T05:20:40Z", 101)], [gh(101, "2026-12-25T05:20:20Z", "failure")], "ended failure"),                          # the run failed, the row says pulled
    ([row("2026-12-25T05:20:40Z", 101)], [gh(101, "2026-12-25T04:00:00Z")], "more than 3 minutes"),                              # the run started long before
    ([row("2026-12-25T05:20:40Z", 101), row("2026-12-25T13:20:30Z")], [gh(101, "2026-12-25T05:20:20Z")], "without a GitHub run id"),      # a new row with no proof
    ([row("2026-12-25T05:20:40Z", 101)], [gh(101, "2026-12-25T05:20:20Z"), gh(102, "2026-12-25T13:20:10Z")], "has no row"),     # a run that is not accounted for
    ([row("2026-12-25T05:20:40Z", 101, ev="schedule")], [gh(101, "2026-12-25T05:20:20Z")], "row says schedule"),                # the event does not match
])
def test_the_pull_audit_fails_on_every_kind_of_unproven_pull(rows, runs, word):
    probs, _ = AP.audit(rows, runs, NOW, SINCE); assert probs and any(word in p for p in probs), probs


def test_older_rows_without_a_run_id_are_listed_as_unverified_never_as_proven():
    probs, notes = AP.audit([row("2026-12-24T05:20:40Z"), row("2026-12-24T13:20:40Z")], [gh(5, "2026-12-24T05:20:10Z")], NOW, SINCE)
    assert probs == [] and len(notes) == 2 and "a successful run started within 3 minutes" in notes[0] and "NO successful run" in notes[1]


def test_a_run_that_just_finished_is_given_time_to_reach_the_data():
    probs, _ = AP.audit([row("2026-12-26T11:50:00Z", 1)], [gh(1, "2026-12-26T11:49:40Z"), gh(2, "2026-12-26T11:58:00Z")], NOW, SINCE)
    assert probs == []


def test_audit_pulls_is_part_of_the_live_predeploy_checks():
    sh = (ROOT / "tests" / "predeploy.sh").read_text(); assert "tests/audit_pulls.py" in sh
