"""Chetan's question (24 Dec 2026): a ticket with no sprint is put in Sprint 26, taken out again, then put in Sprint 25, with a refresh before the first move and
one after the last. Does the dashboard capture the movement? Each case runs a fake Jira change log through the real refresh.py functions:
sprint_timeline, began, MISMOVE_H, build_backlog (Backlog page), build_board_memory (board check) and the burndown time placement (split_logs, later_start, moved_on_logs).

What the dashboard shows after the second refresh (the first refresh, before any move, shows the ticket nowhere: it is in no sprint and has no Sprint history):
  * Map, Capacity, Burndown: the ticket sits in Sprint 25 with its estimate; every hour logged on it from Sprint 25's start counts in Sprint 25, including hours logged
    while it sat in Sprint 26; Sprint 26 never shows it and counts none of its hours (no hour twice).
  * Backlog page: it is listed as "Moved out of Sprint 26", where it is now "Sprint 25", only when the Sprint 26 stint was a real move:
    Sprint 26 had started (or Jira still calls it future but its planned start date has passed) AND it stayed in Sprint 26 for 2 hours or more.
    A stint under 2 hours is a mis-move put right; a removal before Sprint 26's planned start is re-planning. In those cases it is not listed.
  * Board check (data/board_memory.json): always records entered Sprint 26, left Sprint 26, entered Sprint 25 with their times, and no discrepancy.
"""
import datetime as dt, importlib.util, json, pathlib, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from board_fakes import Jira  # noqa: E402
spec = importlib.util.spec_from_file_location("refresh_mv", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

S25_START, S26_START_STARTED, S26_START_LATER = "2026-11-30T05:30:00.000Z", "2026-12-16T05:30:00.000Z", "2026-12-30T05:30:00.000Z"
T1 = dt.datetime(2026, 12, 18, 10, 0, tzinfo=R.IST)        # put in Sprint 26
REFRESH_1 = dt.datetime(2026, 12, 18, 9, 0, tzinfo=R.IST)   # the refresh before the first move
TS = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000+0530")

# Sprint 26 as Jira shows it in each case: board state and planned start date
S26 = {"started": ("active", S26_START_STARTED), "not started": ("future", S26_START_LATER),
       "future, start date passed": ("future", S26_START_STARTED), "future, no dates": ("future", None)}


def history(stint, swap=False):
    t2 = T1 + stint; t3 = t2 + dt.timedelta(minutes=10)
    if swap: moves = [(T1, "", "Sprint 26"), (t2, "Sprint 26", "Sprint 25")]       # one edit: Sprint 26 replaced by Sprint 25
    else: moves = [(T1, "", "Sprint 26"), (t2, "Sprint 26", ""), (t3, "", "Sprint 25")]
    return [{"created": TS(t), "items": [{"field": "Sprint", "fromString": a, "toString": b}]} for t, a, b in moves], t2, (t2 if swap else t3)


def ticket(stint, swap=False, logs=(), sprinted=True):
    hist, t2, t3 = history(stint, swap)
    f = {"summary": "Applicant can upload a resume", "status": {"name": "In Progress"}, "issuetype": {"name": "Story", "subtask": False}, "assignee": {"displayName": "Nikita Shah"},
         "created": "2026-12-01T10:00:00.000+0530", "timeoriginalestimate": 8 * 3600, "timespent": int(sum(h for _, h in logs) * 3600), "labels": [], "customfield_10044": 2,
         "customfield_10020": [{"id": 1229, "name": "Sprint 25", "state": "active", "startDate": S25_START}] if sprinted else [], "subtasks": [],
         "worklog": {"total": len(logs), "worklogs": [{"id": str(i), "started": TS(t), "timeSpentSeconds": int(h * 3600), "author": {"displayName": "Nikita Shah"}} for i, (t, h) in enumerate(logs)]}}
    return {"key": "PROD-9000", "id": "9000", "fields": f, "changelog": {"histories": hist if sprinted else [], "total": len(hist) if sprinted else 0}}


def backlog(monkeypatch, tmp_path, x, s26):
    state, start = S26[s26]
    monkeypatch.setattr(R, "DATA", tmp_path)
    sp = [{"id": 1229, "name": "Sprint 25", "state": "active", "startDate": S25_START}, {"id": 1261, "name": "Sprint 26", "state": state, **({"startDate": start} if start else {})}]
    monkeypatch.setattr(R, "api", lambda path, body=None, method=None: {"values": sp, "isLast": True})
    monkeypatch.setattr(R, "search", lambda jql, fields, expand=None: [] if jql.startswith(("parent in", "key in")) else [x])
    return R.build_backlog(write=False)["items"]


# ------------------------------------------------------------------ the change log itself
def test_the_change_log_gives_the_full_timeline():
    x = ticket(dt.timedelta(hours=5))
    tl = R.sprint_timeline(x)
    assert [s for _, s in tl] == [set(), {26}, set(), {25}], tl
    assert R.at_time(tl, R.jdt(TS(T1 + dt.timedelta(hours=1)))) == {26} and R.at_time(tl, R.jdt(TS(T1 + dt.timedelta(hours=6)))) == {25}


# ------------------------------------------------------------------ Backlog page, refresh before the first move
def test_first_refresh_before_any_move_shows_the_ticket_nowhere(monkeypatch, tmp_path):
    assert backlog(monkeypatch, tmp_path, ticket(dt.timedelta(hours=5), sprinted=False), "started") == []


# ------------------------------------------------------------------ Backlog page, refresh after the last move
CASES = [  # (Sprint 26 as Jira shows it, time in Sprint 26, listed as moved out of Sprint 26?)
    ("started", dt.timedelta(minutes=30), False),
    ("started", dt.timedelta(hours=1, minutes=59), False),
    ("started", dt.timedelta(hours=2), True),
    ("started", dt.timedelta(hours=5), True),
    ("future, start date passed", dt.timedelta(minutes=30), False),
    ("future, start date passed", dt.timedelta(hours=5), True),
    ("not started", dt.timedelta(minutes=30), False),
    ("not started", dt.timedelta(hours=5), False),
    ("future, no dates", dt.timedelta(hours=5), False),
]


@pytest.mark.parametrize("s26,stint,listed", CASES, ids=[f"{a}-{int(b.total_seconds() // 60)}min" for a, b, _ in CASES])
@pytest.mark.parametrize("swap", [False, True], ids=["remove-then-add", "one-edit-swap"])
def test_backlog_after_the_last_move(monkeypatch, tmp_path, s26, stint, listed, swap):
    x = ticket(stint, swap)
    out = backlog(monkeypatch, tmp_path, x, s26)
    if listed:
        assert [(i["k"], i["left"], i["leftOn"], i["now"]) for i in out] == [("PROD-9000", 26, "2026-12-18", [25])], out      # "Moved out of Sprint 26", where it is now: Sprint 25
    else:
        assert out == [], out                                                                                                  # a mis-move put right, or re-planning before Sprint 26 began
    # the two rules behind it, checked directly
    _, t2, _ = history(stint, swap)
    assert R.began(R.shift(TS(T1), R.MISMOVE_H / 24), TS(t2)) == (stint >= dt.timedelta(hours=R.MISMOVE_H))


# ------------------------------------------------------------------ Board check (data/board_memory.json)
def other():      # the board needs some live work besides our ticket
    return {"key": "PROD-1", "fields": {"summary": "Other work", "status": {"name": "In Progress"}, "issuetype": {"name": "Story", "subtask": False}, "created": "2026-11-30T10:00:00.000+0530",
            "customfield_10020": [{"name": "Sprint 25", "state": "active"}], "timeoriginalestimate": 4 * 3600, "subtasks": [], "assignee": {"displayName": "Sumit Patil"}},
            "changelog": {"histories": [], "total": 0}}


@pytest.mark.parametrize("stint", [dt.timedelta(minutes=30), dt.timedelta(hours=5)], ids=["30min", "5h"])
def test_board_check_records_every_move_and_finds_nothing_wrong(monkeypatch, tmp_path, stint):
    monkeypatch.setattr(R, "DATA", tmp_path)
    def run(issues, now):
        j = Jira({1229: "Sprint 25", 1261: "Sprint 26"}, {x["key"]: x for x in issues})
        monkeypatch.setattr(R, "api", j.api); monkeypatch.setattr(R, "search", j.search)
        R.build_board_memory(now.astimezone(dt.timezone.utc)); return json.loads((tmp_path / "board_memory.json").read_text())
    m1 = run([other(), ticket(stint, sprinted=False)], REFRESH_1)
    assert "PROD-9000" not in {r["k"] for r in m1["rows"]}, "before the moves it is in no sprint, so the board check does not hold it"
    _, t2, t3 = history(stint)
    m2 = run([other(), ticket(stint)], t3 + dt.timedelta(minutes=30))
    row = {r["k"]: r for r in m2["rows"]}["PROD-9000"]
    assert [(e["kind"], e["sprint"], e["at"]) for e in row["ev"] if e["kind"] in ("entered", "left")] == [
        ("entered", "S26", "2026-12-18T10:00+05:30"), ("left", "S26", R._iso(t2)), ("entered", "S25", R._iso(t3))], row["ev"]
    assert row["sn"] == [25] and not [d for d in m2["discrepancies"] if d["key"] == "PROD-9000"], m2["discrepancies"]


# ------------------------------------------------------------------ Burndown: where the hours go
@pytest.mark.parametrize("stint", [dt.timedelta(minutes=30), dt.timedelta(hours=5)], ids=["30min", "5h"])
def test_hours_logged_while_it_sat_in_sprint_26_count_once_in_sprint_25(stint):
    logs = [(T1 + dt.timedelta(minutes=20), 3.0), (dt.datetime(2026, 12, 19, 11, 0, tzinfo=R.IST), 2.0)]      # 3 h logged during the Sprint 26 stint, 2 h the next day
    x = ticket(stint, logs=logs)
    s25_start, s25_end = "2026-11-30", "2026-12-11"
    cut = R.later_start(x["fields"]["customfield_10020"], s25_start)
    pre, inwin, late = R.split_logs(R.full_worklogs(x), s25_start, s25_end, True, cut)
    assert cut is None and pre == 0 and late == 0 and sorted((d, h) for d, h, _ in inwin) == [("2026-12-18", 3.0), ("2026-12-19", 2.0)], "both logs count in Sprint 25, the ticket's sprint"
    assert R.moved_on_logs("2026-12-16", "2026-12-29", set(), found=[x]) == [], "Sprint 26 counts none of its hours (it never moved to a later sprint)"
