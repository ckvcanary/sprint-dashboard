"""The data pull script, tested without Jira: which tickets count as closed, and how the timetable retries behave"""
import datetime as dt, importlib.util, json, pathlib
import pytest

pytestmark = pytest.mark.guard

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def issue(kind, status, subtask=False, history=None, **extra):
    f = {"issuetype": {"name": kind, "subtask": subtask}, "status": {"name": status}, "updated": "2026-11-13T10:00:00.000+0530", "statuscategorychangedate": "2026-11-13T10:00:00.000+0530"}
    f.update(extra); return {"fields": f, "changelog": {"histories": history or []}}


TASK_TYPES = [("Sub-task", True), ("Story sub-task", True), ("Bug sub-task", True), ("New Feature sub-task", True), ("Task", False), ("Bug", False), ("New Feature", False)]


@pytest.mark.parametrize("kind,sub", TASK_TYPES)
def test_every_task_type_closes_on_the_six_task_statuses(kind, sub):
    for st in ("Done", "Fixed", "Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Invalid", "Deferred"): assert R.finished(issue(kind, st, sub, summary="Update the documentation")), (kind, st)
    for st in ("Technical Review", "In Documentation"): assert not R.finished(issue(kind, st, sub, summary="Update the documentation")), (kind, st)      # never closing, label or not
    for st in ("Backlog", "In Progress", "In Testing", "Code_Review", "Research", "On-Hold", "Spec_Completed", "Accepted by Developer", "Ready for Development", "New", "Triaged", "Reopened", "Verified", "ACTIVE"): assert not R.finished(issue(kind, st, sub)), (kind, st)


def test_user_stories_close_only_at_done_or_deployed():
    for st in ("Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"): assert R.finished(issue("Story", st)), st
    for st in ("Technical Review", "Fixed", "In Documentation", "Invalid", "Deferred", "In Testing", "Backlog"): assert not R.finished(issue("Story", st)), st


def test_epics_close_only_in_done_because_their_workflow_has_no_deployed_status():
    assert R.finished(issue("Epic", "Done"))
    for st in ("Backlog", "In Progress", "In Testing", "In Documentation"): assert not R.finished(issue("Epic", st)), st


def moves(*pairs):   # (when, to_status)
    return [{"created": w, "items": [{"field": "status", "toString": s}]} for w, s in pairs]


def test_closed_date_is_when_the_ticket_entered_its_closed_state():
    h = moves(("2026-11-10T09:00:00.000+0530", "In Progress"), ("2026-11-12T16:00:00.000+0530", "Technical Review"), ("2026-11-13T11:00:00.000+0530", "Deployed to UAT"))
    assert R.done_date(issue("Story sub-task", "Deployed to UAT", True, h, summary="Release documentation", labels=["documentation-task"])) == "2026-11-13", "Technical Review is only a step, with or without the label"
    assert R.done_date(issue("Story sub-task", "Deployed to UAT", True, h, summary="Release documentation")) == "2026-11-13"


def test_a_ticket_that_was_reopened_keeps_its_first_closing_date():
    h = moves(("2026-11-10T10:00:00.000+0530", "Done"), ("2026-11-11T10:00:00.000+0530", "In Progress"), ("2026-11-13T10:30:00.000+0530", "Fixed"))
    assert R.done_date(issue("Bug sub-task", "Fixed", True, h)) == "2026-11-10", "closed now, so the first time it reached a closed status counts (23 Dec 2026)"


def test_open_tickets_have_no_closed_date_and_late_night_uses_india_time():
    assert R.done_date(issue("Story sub-task", "In Progress", True)) is None
    h = moves(("2026-11-12T20:30:00.000+0000", "Done"))      # 02:00 IST on 13 Nov
    assert R.done_date(issue("Sub-task", "Done", True, h)) == "2026-11-13"


def test_nothing_in_technical_review_is_closed_and_done_with_the_label_is():
    assert R.done_date(issue("Story", "Technical Review")) is None and R.done_date(issue("Task", "Technical Review", summary="Jira clean-up", labels=["documentation-task"])) is None and R.done_date(issue("Task", "Technical Review", summary="Jira clean-up")) is None
    assert R.done_date(issue("Task", "Done", summary="Jira clean-up", labels=["documentation-task"])) is not None


# ---------- the timetable retries
def write_runs(tmp_path, monkeypatch, runs):
    (tmp_path / "runs.json").write_text(json.dumps(runs)); monkeypatch.setattr(R, "DATA", tmp_path)


def at(h, m=0): return dt.datetime(2026, 11, 13, h, m, tzinfo=dt.timezone.utc)


def test_a_retry_stands_down_when_the_slot_already_has_a_scheduled_pull(tmp_path, monkeypatch):
    write_runs(tmp_path, monkeypatch, [{"at": "2026-11-13T05:16:00Z", "trigger": "schedule", "ok": True}])
    assert R.scheduled_pull_done_recently(now=at(5, 46)) and R.scheduled_pull_done_recently(now=at(6, 16))


def test_a_retry_runs_when_the_first_attempt_never_happened_or_failed(tmp_path, monkeypatch):
    write_runs(tmp_path, monkeypatch, []); assert not R.scheduled_pull_done_recently(now=at(5, 46))
    write_runs(tmp_path, monkeypatch, [{"at": "2026-11-13T05:16:00Z", "trigger": "schedule", "ok": False}]); assert not R.scheduled_pull_done_recently(now=at(5, 46))


def test_manual_refreshes_never_stand_a_scheduled_slot_down(tmp_path, monkeypatch):
    write_runs(tmp_path, monkeypatch, [{"at": "2026-11-13T05:20:00Z", "trigger": "manual", "ok": True}]); assert not R.scheduled_pull_done_recently(now=at(5, 46))


def test_the_evening_slot_is_not_blocked_by_the_morning_pull(tmp_path, monkeypatch):
    write_runs(tmp_path, monkeypatch, [{"at": "2026-11-13T05:16:00Z", "trigger": "schedule", "ok": True}]); assert not R.scheduled_pull_done_recently(now=at(13, 16))


def test_cron_job_org_dispatch_is_recorded_as_a_scheduled_pull(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "DATA", tmp_path)
    for env, trig in (({"GITHUB_EVENT_NAME": "schedule"}, "schedule"),
                      ({"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "cron-job.org"}, "schedule"),
                      ({"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "", "GITHUB_ACTOR": "ckvcanary"}, "manual"),
                      ({"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "someone-else"}, "manual")):
        monkeypatch.setattr(R, "ENV", env); (tmp_path / "runs.json").unlink(missing_ok=True)
        R.record(True, 5)
        rec = json.loads((tmp_path / "runs.json").read_text())[-1]
        assert rec["trigger"] == trig, env
        assert rec["by"] == ("Scheduler" if trig == "schedule" else "ckvcanary" if env.get("GITHUB_ACTOR") else "Local run")


def test_retries_stand_down_after_a_cron_job_org_pull(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "DATA", tmp_path); monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "cron-job.org"})
    monkeypatch.setattr(R, "STAMP", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))      # the pull's own stamp is taken when the module loads; near a slot boundary an old stamp falls before the slot (the test failed at 6:50 PM IST)
    assert not R.scheduled_pull_done_recently()
    R.record(True, 5)
    assert R.scheduled_pull_done_recently() and R.is_scheduled()


def test_technical_review_never_closes_and_done_closes_audit_and_report_work():
    for t in ["Write the documentation for onboarding", "U.S. team demo of the registration flow", "Jira clean-up and maintenance", "Sprint retrospective deck"]:
        assert not R.finished(issue("Sub-task", "Technical Review", True, summary=t)), t       # the title no longer decides
        assert not R.finished(issue("Sub-task", "Technical Review", True, summary=t, labels=["documentation-task"])), t      # the label no longer decides either
        assert R.finished(issue("Sub-task", "Done", True, summary=t, labels=["documentation-task"])), t       # Done with the label: an audit or report that is finished
    assert not R.finished(issue("Sub-task", "Technical Review", True, summary="Anything", assignee={"displayName": "Chetan Kumar Verma"})), "the assignee no longer decides"
    assert R.finished(issue("Sub-task", "Done", True, summary="Build the phone sign-in service")), "Done always closes"


def wl(started, hours, who="Sumit Patil"):
    return {"started": started, "timeSpentSeconds": int(hours * 3600), "author": {"displayName": who}}


def test_work_logged_after_the_sprint_end_counts_while_jira_still_lists_the_sprint_as_active():
    logs = [wl("2026-12-04T10:00:00.000+0530", 2), wl("2026-12-12T11:00:00.000+0530", 28), wl("2026-12-17T10:15:00.000+0530", 6)]
    pre, inwin, late = R.split_logs(logs, "2026-12-01", "2026-12-11", False)      # closed sprint: time still belongs to the ticket's sprint (Chetan, 23 Dec 2026), so all 36 h count
    assert pre == 0 and sum(h for d, h, a in inwin) == 36 and late == 0
    pre, inwin, late = R.split_logs(logs, "2026-12-01", "2026-12-11", True)       # active sprint: every log to date counts, so all 36 h logged count and nothing logged is left out
    assert pre == 0 and sum(h for d, h, a in inwin) == 36 and late == 0
    pre, inwin, late = R.split_logs([wl("2026-11-20T10:00:00.000+0530", 3)] + logs, "2026-12-01", "2026-12-11", True)
    assert pre == 3, "time logged before the sprint start still belongs to the earlier sprint"


def test_time_belongs_to_the_sprint_of_its_ticket_not_the_sprint_running_on_the_day_it_was_logged():
    logs = [wl("2026-12-10T10:00:00.000+0530", 2), wl("2026-12-14T10:00:00.000+0530", 3), wl("2026-12-17T10:00:00.000+0530", 6)]
    # a ticket only in Sprint 25 (still active in Jira): the log of 17 Dec, a Sprint 26 day, is Sprint 25 time
    pre, inwin, late = R.split_logs(logs, "2026-12-01", "2026-12-11", True, None); assert sum(h for d, h, a in inwin) == 11 and late == 0
    # a ticket carried over, so it also sits in Sprint 26 (starts 16 Dec): logs from 16 Dec belong to Sprint 26 and are not counted twice
    pre, inwin, late = R.split_logs(logs, "2026-12-01", "2026-12-11", True, "2026-12-16"); assert sum(h for d, h, a in inwin) == 5 and late == 6
    s26 = [{"id": 1229, "startDate": "2026-11-30T05:30:00.000+0000"}, {"id": 1261, "startDate": "2026-12-16T05:30:00.000+0000"}]
    assert R.later_start(s26, "2026-11-30") == "2026-12-16" and R.later_start(s26, "2026-12-16") is None and R.later_start(None, "2026-11-30") is None
    assert R.later_start([{"id": 5}], "2026-11-30") is None, "a sprint without dates is ignored"


def test_jira_writes_the_new_status_in_capitals_and_the_dashboard_normalises_it():
    x = {"fields": {"status": {"name": "DEPLOYED TO TEST"}}, "changelog": {"histories": [{"items": [{"field": "status", "fromString": "In Testing", "toString": "DEPLOYED TO TEST"}, {"field": "Sprint", "toString": "DEPLOYED TO TEST"}]}]}}
    R.fix_status(x); assert x["fields"]["status"]["name"] == "Deployed to Test" and x["changelog"]["histories"][0]["items"][0]["toString"] == "Deployed to Test" and x["changelog"]["histories"][0]["items"][1]["toString"] == "DEPLOYED TO TEST", "only status changes are renamed"


def test_only_githubs_own_schedule_stands_down(monkeypatch):
    src = (ROOT / "scripts" / "refresh.py").read_text()
    assert 'if ENV.get("GITHUB_EVENT_NAME") == "schedule" and scheduled_pull_done_recently():' in src, "a run started through the relay (a click, or the cron-job.org timer a click may have joined) must always read Jira"


def _issue(key, assignee, sprints, logs, subtasks=None):
    return {"key": key, "fields": {"assignee": {"displayName": assignee} if assignee else None, "customfield_10020": sprints, "subtasks": subtasks or [], "worklog": {"worklogs": logs, "total": len(logs)}}}


def test_time_logged_before_a_ticket_moved_to_a_later_sprint_stays_in_the_earlier_sprint(monkeypatch):
    """Chetan, 21 Dec 2026: hours logged before the move count in Sprint 25, hours logged after it in Sprint 26."""
    s26 = [{"id": 1261, "startDate": "2026-12-16T05:30:00.000+0000"}]
    logs = [wl("2026-12-03T10:00:00.000+0530", 8), wl("2026-12-17T10:00:00.000+0530", 1)]      # 3 Dec: Sprint 25 day; 17 Dec: a Sprint 26 day
    found = [_issue("PROD-1", "Rushikesh Jagtap", s26, logs),
             _issue("PROD-2", "Nikita", [{"id": 1229, "startDate": "2026-11-30T05:30:00.000+0000"}], logs),      # still in Sprint 25: counted by the sprint itself, not here
             _issue("PROD-3", "Sumit", s26, logs, subtasks=[{"key": "PROD-9"}]),                                # a story with sub-tasks: its tasks carry the time
             _issue("PROD-4", None, s26, logs),                                                                  # no owner
             _issue("PROD-5", "Aditi", [{"id": 1100, "startDate": "2026-11-09T05:30:00.000+0000"}, s26[0]], logs)]      # also in an earlier sprint: not only later ones
    monkeypatch.setattr(R, "search", lambda jql, fields, expand=None: found)
    monkeypatch.setattr(R, "full_worklogs", lambda x: x["fields"]["worklog"]["worklogs"])
    out = R.moved_on_logs("2026-12-01", "2026-12-11", {"PROD-2"})
    assert out == [("2026-12-03", 8.0, "Rushikesh"), ("2026-12-03", 8.0, "Sumit")], out      # the 17 Dec log is Sprint 26 time, which Sprint 26 already counts; PROD-4 has no owner, so its time counts for the person who logged it (24 Dec 2026)


def test_a_sprint_started_late_in_the_day_still_has_ten_working_days():
    """Sprint 26 was started at 5:27 PM IST on 16 Dec and ends 30 Dec 5:27 PM IST: its last working day is 29 Dec (nine capacity days), not 30 Dec."""
    assert R.tenth_working_day("2026-12-16T11:57:57.322+0000") == "2026-12-29"
    assert R.tenth_working_day("2026-11-30T05:30:00.000+0000") == "2026-12-11"      # Sprint 25
    assert R.end_day("2026-12-30T11:57:00.000+0000") == "2026-12-30" and min(R.end_day("2026-12-30T11:57:00.000+0000"), R.tenth_working_day("2026-12-16T11:57:57.322+0000")) == "2026-12-29"
