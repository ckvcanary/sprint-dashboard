"""Adversarial tests of 23 Dec 2026 for the Python side (scripts/refresh.py, scripts/apply_leave.py, scripts/retro_pdf.py). No Jira, no network.
Each test encodes one rule from CLAUDE.md and FAILS while the bug it names is in the code.
Run:  DASH_PASSWORD=x python3 -m pytest -q tests/test_break_23dec_py.py"""
import copy, datetime as dt, importlib.util, json, pathlib, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py"); m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m); return m


R = load("refresh"); AL = load("apply_leave"); RP = load("retro_pdf")


# ---------------------------------------------------------------- story points bands (CLAUDE.md: up to 4 h = 1, 8 = 2, 16 = 3, 40 = 5, 64 = 8, 100 = 13)
@pytest.mark.parametrize("h,p", [(0, None), (-3, None), (None, None), (0.01, 1), (4, 1), (4.01, 2), (8, 2), (8.01, 3), (16, 3), (16.01, 5), (40, 5), (40.01, 8), (64, 8), (64.01, 13), (100, 13), (100.5, 13), (1000, 13)])
def test_points_bands_at_every_boundary(h, p):
    assert R.points_from_hours(h) == p


def test_points_from_hours_of_not_a_number_is_no_points():
    assert R.points_from_hours(float("nan")) is None, "NaN hours fall through every band and come back as 13 points"


# ---------------------------------------------------------------- Story points / Time logging page agrees with the Map and Capacity hours

def test_story_coverage_uses_the_same_hours_as_the_map_for_rolled_over_stories():
    """CLAUDE.md hours rule (12 Nov) and story point sizing (11 Nov, 18 Dec audit): a rolled-over story is sized from its original estimate minus the time logged
    before the sprint started, exactly the hours the Map and Capacity pages show. refresh.py fills the coverage from the raw original estimate instead,
    so the Story points page flags a correct Jira value as 'Differs from hours' (PROD-3913: 4 h left = 1 point in Jira, the page says 3) and misses real differences."""
    cov = json.loads((DATA / "story_coverage.json").read_text()); m = json.loads((DATA / "map.json").read_text())
    ms = {s["key"]: s for s in m["stories"]}; bad = []
    for sk, v in cov["sprints"].items():
        for s in v["stories"]:
            x = ms.get(s["k"])
            if not x or x["sprint"] != sk: continue
            h = round(sum(t["h"] for t in x["tasks"]), 2) if x["tasks"] else x["own"]
            if abs(h - s["est"]) > .05: bad.append((sk, s["k"], "coverage", s["est"], "map", h, "points from hours", s["points_from_hours"], "should be", R.points_from_hours(h)))
    assert not bad, bad


# ---------------------------------------------------------------- board sprints: one odd sprint must not hide every new sprint

def test_one_sprint_with_an_odd_date_does_not_drop_every_later_sprint(monkeypatch):
    """Jira dates normally carry milliseconds; a sprint saved without them (or any one odd date) raises inside the loop, and the try around the whole loop
    then skips every sprint after it, so a new sprint never appears."""
    page = {"values": [{"id": 1300, "name": "Sprint 30", "state": "closed", "startDate": "2027-01-11T05:30:00Z", "endDate": "2027-01-22T05:30:00Z"},
                       {"id": 1301, "name": "Sprint 31", "state": "active", "startDate": "2027-01-25T05:30:00.000Z", "endDate": "2027-02-05T12:30:00.000Z"}], "isLast": True}
    monkeypatch.setattr(R, "api", lambda path, *a, **k: page)
    sp, names = {}, {}
    R.board_sprints(sp, names)
    assert "S31" in sp and "S31" in R.WIN, f"Sprint 31 was dropped because Sprint 30 has an unusual date: {sp}"


@pytest.mark.parametrize("start,end", [("2027-01-11T05:30:00.000Z", "2027-01-08T12:30:00.000Z"),      # end before the start (a sprint edited by hand)
                                       ("2027-01-11T05:30:00.000Z", "2027-01-11T12:30:00.000Z")])     # a one-day sprint: its only day is Sprint Planning
def test_board_window_is_never_reversed(monkeypatch, start, end):
    """an end date on or before the first working day after planning must not give a window whose first day is after its last: board_sprints skips the window
    (the sprint is still listed, with no burndown window, like a sprint without dates). The raw helpers cannot know about each other, so the check lives in board_sprints.
    (Rewritten 23 Dec 2026: the first version compared after_planning and end_day directly, which no fix in board_sprints can change.)"""
    page = {"values": [{"id": 1400, "name": "Sprint 40", "state": "future", "startDate": start, "endDate": end}], "isLast": True}
    monkeypatch.setattr(R, "api", lambda path, *a, **k: page)
    monkeypatch.setattr(R, "WIN", dict(R.WIN))
    sp, names = {}, {}
    R.board_sprints(sp, names)
    assert "S40" in sp, "the sprint itself is still listed"
    w = R.WIN.get("S40")
    assert w is None or w[0] <= w[1], w


# ---------------------------------------------------------------- apply_leave: one bad line in leave.json must not block every later save

@pytest.mark.parametrize("junk", [None, 5, "x", {"date": "2026-12-28", "hours": 4}, {"name": "Sumit", "hours": 4}, {"name": "Sumit", "date": None, "hours": 4}])
def test_leave_save_survives_a_bad_line_already_in_the_file(junk):
    data = {"S24": [junk], "_all": [{"name": "Sumit", "date": "2026-12-28", "hours": 8}]}
    try: out = AL.apply(copy.deepcopy(data), "Aditi", [("2026-12-29", 8)], "2026-12-23T10:00Z")
    except Exception as e: pytest.fail(f"saving Aditi's leave crashed on {junk!r}: {type(e).__name__}: {e}")
    assert {"name": "Aditi", "date": "2026-12-29", "hours": 8, "at": "2026-12-23T10:00Z"} in out["_all"]


def test_leave_save_with_a_bad_line_in_the_all_list():
    data = {"_all": [{"name": "Sumit", "date": "2026-12-28", "hours": 8}, {"name": "Nikita", "hours": 4}]}
    try: AL.apply(copy.deepcopy(data), "Aditi", [("2026-12-29", 8)], "2026-12-23T10:00Z")
    except Exception as e: pytest.fail(f"{type(e).__name__}: {e}")


# ---------------------------------------------------------------- retrospective PDF: hours agree with the dashboard, odd backlog rows do not crash

def test_retro_hours_do_not_count_moved_hours_twice():
    """refresh.py already adds hours on tickets that moved on into people.logs (and keeps them apart in people.moved for the page note).
    retro_pdf adds people.moved on top of people.logs, so Aditi's Sprint 24 time logged prints 129.5 h while the dashboard says 69.5 h."""
    D = RP.load_data(); bad = []
    for sp in ("S24", "S25"):
        M = RP.model(D, sp); B = D["bd"][sp]
        for p in M["people"]:
            v = B["people"].get(p["name"]) or {}
            if not v.get("moved"): continue
            want = sum((v.get("logs") or {}).values()) + p["late"]
            if abs(p["logged"] - want) > .01: bad.append((sp, p["name"], "retro", p["logged"], "dashboard logs (+ late)", want))
    assert not bad, bad


def synthetic(tmp, state, late_counted):
    d = pathlib.Path(tmp); d.mkdir(exist_ok=True)
    W = lambda n, o: (d / n).write_text(json.dumps(o))
    W("map.json", {"sprints": [], "asOf": "2026-06-16T12:00:00Z", "epics": [], "stories": [{"key": "PROD-10", "title": "Alpha", "epic": None, "sprint": "S30", "a": "Nikita", "sp": 2, "own": 0, "s": "In Progress",
                    "tasks": [{"key": "PROD-11", "t": "Alpha one", "a": "Nikita", "h": 8.0, "s": "In Progress", "ty": "Sub-task"}]}]})
    logs = {"2026-06-02": 4.0}
    if late_counted: logs["2026-06-15"] = 3.0      # an active sprint: split_logs puts a log after the end into inwin, so it is in people.logs already
    W("burndown.json", {"S30": {"name": "Sprint 30", "win": ["2026-06-02", "2026-06-12"], "start": "2026-06-01", "end": "2026-06-12", "tasks": [{"k": "PROD-11", "a": "Nikita", "e": 8, "d": None, "ty": "Sub-task"}],
                                "stories": [{"k": "PROD-10", "a": "Nikita", "d": None}], "epics": [], "people": {"Nikita": {"E": 8.0, "logs": logs, "burn": logs}},
                                "lateLogs": [{"k": "PROD-11", "a": "Nikita", "d": "2026-06-15", "h": 3.0, "c": late_counted}]}})
    W("backlog.json", {"asOf": "x", "from": 20, "sprints": {"30": state}, "items": []}); W("meta.json", {"refreshedAt": "2026-06-16T12:00:00Z"})
    return d


def test_retro_does_not_count_a_late_log_twice_on_an_active_sprint(tmp_path):
    """refresh.py: on a sprint Jira lists as active, a log after the end is counted in people.logs AND listed in lateLogs with c = true. retro_pdf adds lateLogs again."""
    M = RP.model(RP.load_data(synthetic(tmp_path, "active", True)), "S30")
    nik = next(p for p in M["people"] if p["name"] == "Nikita")
    assert nik["logged"] == 7.0, f"time logged {nik['logged']} h, the dashboard shows 7 h (4 h in the window + 3 h after the end)"


def test_retro_follows_the_dashboard_for_late_logs_on_a_closed_sprint(tmp_path):
    """CLAUDE.md 17 Dec: a sprint Jira lists as closed keeps the cut at its end date (lateLogs c = false, not counted on the Burndown page). The retrospective adds them anyway."""
    M = RP.model(RP.load_data(synthetic(tmp_path, "closed", False)), "S30")
    nik = next(p for p in M["people"] if p["name"] == "Nikita")
    assert nik["logged"] == 4.0, f"time logged {nik['logged']} h, the dashboard shows 4 h"


def test_retro_builds_when_a_backlog_story_has_no_date_it_left(tmp_path):
    """build_backlog writes leftOn '' when the date is unknown (21 real items today: every Sprint 20 item). reason() then calls dparse('') and the whole PDF fails."""
    d = synthetic(tmp_path, "closed", False)
    (d / "backlog.json").write_text(json.dumps({"asOf": "x", "from": 20, "sprints": {"30": "closed"}, "items": [{"k": "PROD-40", "t": "Moved story", "ty": "Story", "ep": None, "epT": "", "a": "Aditi", "sp": 2, "s": "Backlog",
        "cr": "2026-06-01", "lab": [], "left": 30, "leftOn": "", "now": [], "tasks": [{"k": "PROD-41", "t": "Moved open", "a": "Aditi", "s": "Backlog", "h": 6.0, "l": 1.0, "r": 5.0}], "nt": 1, "eo": 6.0, "lg": 1.0, "rem": 5.0}]}))
    M = RP.model(RP.load_data(d), "S30")
    try: RP.build_html(M)
    except Exception as e: pytest.fail(f"{type(e).__name__}: {e}")


def test_retro_escapes_jira_text(tmp_path):
    d = synthetic(tmp_path, "closed", False); m = json.loads((d / "map.json").read_text())
    m["stories"][0]["title"] = "<script>alert(1)</script> & <img src=x onerror=alert(2)>"; m["stories"][0]["tasks"][0]["t"] = "<b>bold</b>"
    (d / "map.json").write_text(json.dumps(m))
    h = RP.build_html(RP.model(RP.load_data(d), "S30"))[0]
    assert "<script>alert" not in h and "<img src=x" not in h and "<b>bold</b>" not in h


@pytest.mark.parametrize("hours", ["Infinity", "1e999", True])
def test_retro_leave_follows_the_page_rule_for_odd_hours(tmp_path, hours):
    """the page counts leave only with a finite positive number of hours (lvOk: isFinite, number or numeric text); retro_pdf takes float() of anything,
    so 'Infinity' becomes a full 8 h day and true becomes 1 h, and the PDF's capacity differs from the dashboard's"""
    d = synthetic(tmp_path, "closed", False)
    (d / "leave.json").write_text(json.dumps({"_all": [{"name": "Nikita", "date": "2026-06-03", "hours": hours}]}))
    assert RP.leave_hours(RP.load_data(d), ["2026-06-02", "2026-06-12"], "Nikita") == 0


def test_story_points_page_lists_only_user_stories():
    """refresh.py puts every top-level ticket of a sprint into story_coverage.json with ty 'Story', so a top-level Bug or Task (PROD-3753 Bug, PROD-3902 Task)
    shows on the Story points page as a user story with 'No points' (needs attention), although story points belong to user stories only.
    The board memory holds each ticket's real type."""
    cov = json.loads((DATA / "story_coverage.json").read_text()); bm = json.loads((DATA / "board_memory.json").read_text())
    ty = {r["k"]: r.get("ty") for r in bm["rows"]}
    wrong = [(sk, s["k"], ty[s["k"]], s["gap"]) for sk, v in cov["sprints"].items() for s in v["stories"] if ty.get(s["k"]) not in (None, "Story")]
    assert not wrong, wrong


def test_story_points_are_not_flagged_missing_before_they_existed():
    """CLAUDE.md 18 Dec: story points exist only from Sprint 24 (none in Sprints 20 to 23). The Story points page still flags every Sprint 22 and 23 story 'No points'."""
    cov = json.loads((DATA / "story_coverage.json").read_text())
    flagged = [(sk, s["k"]) for sk, v in cov["sprints"].items() if int(sk[1:]) < 24 for s in v["stories"] if s["gap"] == "no_points"]
    assert not flagged, f"{len(flagged)} stories of Sprints 22 and 23 flagged 'No points': {flagged[:5]}"


# ---------------------------------------------------------------- hours on tickets that moved to a later sprint (CLAUDE.md 21 Dec 2026)

def moved_ticket(sprints):
    return {"key": "PROD-5001", "id": "5001", "fields": {"assignee": {"displayName": "Aditi"}, "subtasks": [], "customfield_10020": sprints,
            "worklog": {"total": 2, "worklogs": [{"id": "1", "started": "2026-12-21T12:00:00.000+0530", "timeSpentSeconds": 4 * 3600, "author": {"displayName": "Aditi"}},
                                                  {"id": "2", "started": "2026-12-22T12:00:00.000+0530", "timeSpentSeconds": 3 * 3600, "author": {"displayName": "Aditi"}}]}}}


def test_hours_stay_with_the_sprint_when_the_ticket_moved_to_a_sprint_without_dates(monkeypatch):
    """Sprint 27 exists on the board with no dates yet. A Sprint 26 ticket with 7 h logged in Sprint 26 that is moved there must keep those 7 h in Sprint 26
    ('hours logged before a ticket moved to a later sprint count in the sprint it was worked in'). moved_on_logs skips any ticket whose sprints have no start date,
    so the hours are counted in no sprint at all."""
    x = moved_ticket([{"name": "Sprint 27", "state": "future"}])
    monkeypatch.setattr(R, "search", lambda jql, fields, expand=None: [x])
    got = R.moved_on_logs("2026-12-17", "2026-12-29", set())
    assert sum(h for _, h, _ in got) == 7, got


def test_hours_stay_with_the_sprint_when_the_later_sprint_has_dates(monkeypatch):
    """the control: the same ticket in a dated Sprint 27 keeps its 7 h in Sprint 26"""
    x = moved_ticket([{"name": "Sprint 27", "state": "future", "startDate": "2026-12-30T05:30:00.000Z"}])
    monkeypatch.setattr(R, "search", lambda jql, fields, expand=None: [x])
    assert sum(h for _, h, _ in R.moved_on_logs("2026-12-17", "2026-12-29", set())) == 7


def test_split_logs_never_counts_an_hour_twice():
    """every log lands in exactly one of pre, in the window, or late, for any cut and any active state"""
    logs = [{"started": f"2026-12-{d:02d}T12:00:00.000+0530", "timeSpentSeconds": 3600, "author": {"displayName": "A"}} for d in range(10, 31)]
    for active in (True, False):
        for cut in (None, "2026-12-15", "2026-12-17", "2026-12-29", "2026-12-31", "2026-12-01"):
            pre, inwin, late = R.split_logs(logs, "2026-12-16", "2026-12-29", active, cut)
            assert abs(pre + sum(h for _, h, _ in inwin) + late - len(logs)) < 1e-9, (active, cut)
