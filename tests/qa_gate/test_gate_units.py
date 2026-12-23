"""QA gate, unit level: the smallest rules of the dashboard, each with a worked example computed by hand from CLAUDE.md.
Two kinds of check:
  * the data script (scripts/refresh.py) and the leave script (scripts/apply_leave.py), at every boundary;
  * the independent model (tests/mathmodel.py) itself. Every page number is compared with that model, so the model is checked here against hand-worked numbers.
No browser, no network."""
import datetime as dt, importlib.util, pathlib, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import mathmodel as mm


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


R = _load("refresh")
AL = _load("apply_leave")

S26 = mm.weekdays("2026-12-17", "2026-12-29")          # nine capacity days of Sprint 26: Thu 17, Fri 18, Mon 21 ... Tue 29 Dec
S24 = mm.weekdays("2026-11-11", "2026-11-20")          # eight capacity days of Sprint 24 (two Sprint Planning days before them)


# ---------------------------------------------------------------- sprint calendar
def test_sprint_26_has_nine_capacity_days_and_sprint_24_eight():
    assert len(S26) == 9 and S26[0] == "2026-12-17" and S26[-1] == "2026-12-29"
    assert len(S24) == 8 and S24[0] == "2026-11-11" and S24[-1] == "2026-11-20"


@pytest.mark.parametrize("start,last", [
    ("2026-11-09T05:30:00.000+0000", "2026-11-20"),       # Sprint 24: Mon 9 Nov 11:00 IST, ten working days end Fri 20 Nov
    ("2026-12-16T11:57:00.000+0000", "2026-12-29"),       # Sprint 26 started 5:27 PM IST on Wed 16 Dec: day 10 is Tue 29 Dec, never 30 Dec
    ("2026-11-30T05:30:00.000+0000", "2026-12-11"),       # Sprint 25: Mon 30 Nov to Fri 11 Dec
])
def test_tenth_working_day(start, last):
    assert R.tenth_working_day(start) == last


@pytest.mark.parametrize("start,first", [
    ("2026-11-30T05:30:00.000Z", "2026-12-01"),           # Sprint 25: planning Mon 30 Nov, work from Tue 1 Dec
    ("2026-12-16T11:57:00.000Z", "2026-12-17"),           # Sprint 26: planning Wed 16 Dec, work from Thu 17 Dec
    ("2026-12-18T05:30:00.000Z", "2026-12-21"),           # a Friday start: planning Fri, work from Mon
    ("2026-12-19T05:30:00.000Z", "2026-12-22"),           # a Saturday start counts from Monday (planning Mon 21), work from Tue 22
])
def test_work_starts_the_working_day_after_sprint_planning(start, first):
    assert R.after_planning(start) == first


def test_week_days_skip_the_weekend():
    days = R.week_days("2026-11-09", "2026-11-22")       # two calendar weeks
    assert len(days) == 10 and all(d.weekday() < 5 for d in days)


# ---------------------------------------------------------------- capacity: 64 h for Sprint 24 and earlier, working days x 8 h from Sprint 25
@pytest.mark.parametrize("sid,days,cap", [("S20", 10, 64), ("S24", 8, 64), ("S25", 9, 72), ("S26", 9, 72), ("S27", 10, 80), ("S30", 8, 64)])
def test_fixed_capacity(sid, days, cap):
    wd = mm.weekdays("2027-01-04", "2027-01-29")[:days]
    assert mm.cap_of(sid, wd) == cap, "(9 capacity days) x (8 h) = 72 h from Sprint 25; Sprint 24 and earlier are a fixed 64 h"


# ---------------------------------------------------------------- leave cleaning rules
@pytest.mark.parametrize("entry,hours", [
    ({"name": "Sumit", "date": "2026-12-21", "hours": 8}, 8.0),
    ({"name": "Sumit", "date": "2026-12-21", "hours": 4}, 4.0),
    ({"name": "Sumit", "date": "2026-12-21", "hours": "4"}, 4.0),        # a number written as text still reads as a number
    ({"name": "Sumit", "date": "2026-12-21", "hours": 0.5}, 0.5),
    ({"name": "Sumit", "date": "2026-12-21", "hours": 0}, None),          # zero hours is no leave
    ({"name": "Sumit", "date": "2026-12-21", "hours": -2}, None),
    ({"name": "Sumit", "date": "2026-12-21", "hours": "abc"}, None),
    ({"name": "Sumit", "date": "2026-12-21", "hours": None}, None),
    ({"name": "Sumit", "date": "2026-12-21", "hours": float("inf")}, None),
    ({"name": "Sumit", "date": "2026-12-21", "hours": float("nan")}, None),
    ({"name": "Sumit", "date": "21-12-2026", "hours": 8}, None),          # not a real ISO date
    ({"name": "Sumit", "date": None, "hours": 8}, None),
    ({"name": "", "date": "2026-12-21", "hours": 8}, None),               # no name
    ({"name": None, "date": "2026-12-21", "hours": 8}, None),
    ("Sumit 2026-12-21 8", None),                                         # not an entry at all
    (None, None),
])
def test_a_leave_entry_counts_only_with_a_name_a_real_date_and_positive_hours(entry, hours):
    assert mm.valid_leave(entry) == hours


def test_leave_is_at_most_8_h_a_day_the_later_entry_wins_and_only_capacity_days_count():
    leave = [{"name": "Nikita", "date": "2026-12-21", "hours": 12},                                   # 12 h is capped at 8 h
             {"name": "Nikita", "date": "2026-12-22", "hours": 8}, {"name": "Nikita", "date": "2026-12-22", "hours": 4},   # the later entry (4 h) wins
             {"name": "Nikita", "date": "2026-12-16", "hours": 8},                                    # Sprint Planning day: no capacity, not counted
             {"name": "Nikita", "date": "2026-12-26", "hours": 8},                                    # a Saturday
             {"name": "Nikita", "date": "2027-01-04", "hours": 8},                                    # after the sprint
             {"name": "Sumit", "date": "2026-12-23", "hours": 8}]                                     # another person
    assert mm.leave_by_day(leave, "Nikita", S26) == {"2026-12-21": 8, "2026-12-22": 4}
    assert sum(mm.leave_by_day(leave, "Nikita", S26).values()) == 12, "(8 h) + (4 h) = 12 h of leave"
    assert max(0, mm.cap_of("S26", S26) - 12) == 60, "(72 h) - (12 h of leave) = 60 h of capacity"


# ---------------------------------------------------------------- working hours that have passed (11:00 to 19:00 IST, 8 h a day)
@pytest.mark.parametrize("at,hours", [
    ("2026-12-17T10:30", 0),          # before the working day starts
    ("2026-12-17T11:00", 0),
    ("2026-12-17T15:30", 4.5),        # 11:00 to 15:30 = 4.5 h
    ("2026-12-17T19:00", 8),
    ("2026-12-17T22:00", 8),          # the evening adds nothing
    ("2026-12-18T13:00", 10),         # (8 h) + (2 h) = 10 h
    ("2026-12-20T12:00", 16),         # Sunday: two full days have passed
    ("2027-01-05T12:00", 72),         # after the sprint: never more than (9 days) x (8 h) = 72 h
])
def test_elapsed_working_hours(at, hours):
    assert mm.elapsed_hours(S26, at) == pytest.approx(hours)


# ---------------------------------------------------------------- one person: worked examples of every Burndown number
def P(E, logs, burn=None, over=None):
    p = {"E": float(E), "logs": logs, "burn": burn if burn is not None else dict(logs)}
    if over is not None: p["over"] = over
    return p


def test_worked_example_on_pace_math():
    """Sumit, Sprint 26, 40 h of work, 8 h logged on Thu 17 Dec, as of Fri 18 Dec 19:00.
    capacity 72 h; used (2 days) x (8 h) = 16 h; time left (72) - (16) = 56 h; remaining (40) - (8) = 32 h; 32 h fits in 56 h: Achievable.
    pace target (40 h) x (16 / 72) = 8.9 h; logged 8 h; pace gap (8.9) - (8) = 0.9 h: Behind pace."""
    m = mm.person("S26", S26, "Sumit", P(40, {"2026-12-17": 8}), [], "2026-12-18T19:00")
    assert (m["cap"], m["capP"], m["used"], m["left"], m["remain"]) == (72, 72, 16, 56, 32)
    assert m["verdict"] == "Achievable" and m["gap"] == pytest.approx(-24)
    assert m["exp"] == pytest.approx(40 * 16 / 72) and round(m["exp"], 1) == 8.9 and round(m["miss"], 1) == 0.9 and m["flag"] == "Behind pace"


def test_worked_example_leave_lowers_capacity_and_the_pace_target_but_never_the_estimates():
    """Same as above with 8 h of leave on Mon 21 Dec: capacity (72) - (8) = 64 h; time left (64) - (16) = 48 h;
    pace target (40 h) x (16 / 64) = 10 h; logged 8 h; gap 2 h: Behind pace. Original 40 h and remaining 32 h do not change."""
    m = mm.person("S26", S26, "Sumit", P(40, {"2026-12-17": 8}), [{"name": "Sumit", "date": "2026-12-21", "hours": 8}], "2026-12-18T19:00")
    assert (m["capP"], m["left"], m["E"], m["remain"]) == (64, 48, 40, 32)
    assert m["exp"] == pytest.approx(10) and m["miss"] == pytest.approx(2) and m["flag"] == "Behind pace"


def test_worked_example_well_behind_pace_is_more_than_8_h_short():
    """72 h of work, nothing logged, after three full days: pace target (72) x (24 / 72) = 24 h, gap 24 h > 8 h: Well behind pace."""
    m = mm.person("S26", S26, "Nikita", P(72, {}), [], "2026-12-21T19:00")
    assert m["exp"] == pytest.approx(24) and m["flag"] == "Well behind pace"


def test_worked_example_on_pace_when_logged_equals_the_target():
    m = mm.person("S26", S26, "Nikita", P(72, {"2026-12-17": 8, "2026-12-18": 8}), [], "2026-12-18T19:00")
    assert m["exp"] == pytest.approx(16) and m["miss"] == 0 and m["flag"] == "On pace"


def test_worked_example_not_achievable_and_not_started():
    """80 h of work on 72 h of capacity at the very start: (80) - (72) = 8 h short, Not achievable; nothing has passed, Not started."""
    m = mm.person("S26", S26, "Nikita", P(80, {}), [], "2026-12-17T11:00")
    assert m["verdict"] == "Not achievable" and m["gap"] == pytest.approx(8) and m["flag"] == "Not started"


def test_worked_example_overtime_never_goes_below_zero_remaining():
    """30 h logged on 18 h of tasks: burned 18 h (capped per task), remaining (18) - (18) = 0 h, over estimate (30) - (18) = 12 h."""
    m = mm.person("S26", S26, "Nikita", P(18, {"2026-12-17": 10, "2026-12-18": 10, "2026-12-21": 10}, {"2026-12-17": 6, "2026-12-18": 6, "2026-12-21": 6}), [], "2026-12-21T19:00")
    assert (m["remain"], m["over"], m["logged"]) == (0, 12, 30) and m["verdict"] == "Completed"


def test_worked_example_zero_left_with_an_open_task_is_not_completed():
    tasks = [{"a": "Nikita", "d": None}]
    m = mm.person("S26", S26, "Nikita", P(8, {"2026-12-17": 8}), [], "2026-12-18T19:00", tasks=tasks)
    assert m["remain"] == 0 and m["verdict"] == "Achievable", "0 h left but a task is still open: not Completed yet"
    m = mm.person("S26", S26, "Nikita", P(8, {"2026-12-17": 8}), [], "2027-01-05T12:00", tasks=tasks)
    assert m["verdict"] == "Not completed", "after the sprint the open task makes it Not completed"


def test_worked_example_no_estimate_means_no_work_planned():
    assert mm.person("S26", S26, "Aditi", P(0, {}), [], "2026-12-18T19:00")["verdict"] == "No work planned"


def test_worked_example_sprint_over_with_work_left_is_not_completed():
    m = mm.person("S26", S26, "Nikita", P(40, {"2026-12-17": 8}), [], "2027-01-05T12:00")
    assert m["remain"] == 32 and m["late"] and m["verdict"] == "Not completed"


def test_worked_example_leave_every_day_gives_zero_capacity_and_no_error():
    leave = [{"name": "Nikita", "date": d, "hours": 8} for d in S26]
    m = mm.person("S26", S26, "Nikita", P(10, {}), leave, "2026-12-18T19:00")
    assert m["capP"] == 0 and m["left"] == 0 and m["exp"] == 0 and m["verdict"] == "Not achievable"


def test_leave_larger_than_a_fixed_64_h_never_gives_negative_capacity():
    leave = [{"name": "Nikita", "date": d, "hours": 8} for d in S24] + [{"name": "Nikita", "date": "2026-11-09", "hours": 8}]
    m = mm.person("S24", S24, "Nikita", P(10, {}), leave, "2026-11-12T19:00")
    assert m["capP"] == 0, "(64 h) - (64 h of leave) = 0 h, never below 0"


# ---------------------------------------------------------------- the printed-sum checker (it decides whether a math panel line is right)
@pytest.mark.parametrize("line,ok", [
    ("(72 h) − (12 h of leave) = 60 h", True),
    ("(72 h) − (12 h of leave) = 61 h", False),
    ("(Nikita 56 h) + (Sumit 40 h) = 96 h", True),
    ("(5 people) × (72 h each) = 360 h", True),
    ("(48 h) / (7.5 days) = 6.4 h a day", True),
    ("(10.04 h) − (5.06 h) = 4.98 h", True),
    ("(10.04 h) − (5.06 h) = 5 h", False),          # one decimal on its own would look like a wrong sum
    ("(3 h) − (5 h) = −2 h, counted as 0 h", True),
], ids=["minus-right", "minus-wrong", "names-sum", "times", "divide", "two-decimals-right", "rounded-alone-wrong", "clamped-to-zero"])
def test_the_printed_sum_checker(line, ok):
    assert (mm.check_arithmetic(line, names=("Nikita", "Sumit")) is None) == ok, line


# ---------------------------------------------------------------- story points bands and the story with its own estimate
@pytest.mark.parametrize("hours,points", [(0.5, 1), (4, 1), (4.5, 2), (8, 2), (12, 3), (16, 3), (17, 5), (40, 5), (41, 8), (64, 8), (65, 13), (100, 13), (250, 13)])
def test_story_points_band_for_hours(hours, points):
    assert R.points_from_hours(hours) == points


# ---------------------------------------------------------------- the leave script: what a save may contain
TODAY = dt.date(2026, 12, 23)


@pytest.mark.parametrize("changes,why", [
    ([{"date": "2026-12-26", "hours": 8}], "Weekends"),                     # Saturday
    ([{"date": "2026-12-24", "hours": 8.5}], "Hours"),                       # more than 8 h
    ([{"date": "2026-12-24", "hours": 0.25}], "Hours"),                      # not a half-hour step
    ([{"date": "2026-12-24", "hours": -1}], "Hours"),
    ([{"date": "2026-12-24", "hours": True}], "Hours"),                      # true is not a number of hours
    ([{"date": "2026-12-24", "hours": "8"}], "Hours"),                       # text is refused by the script
    ([{"date": "24 Dec", "hours": 8}], "Bad date"),
    ([{"date": "2026-10-23", "hours": 8}], "out of range"),                  # 61 days ago
    ([{"date": "2028-01-28", "hours": 8}], "out of range"),                  # more than 400 days ahead
    ([], "No days"),
    ([{"date": "2026-12-24", "hours": 8}] * 63, "Too many"),
])
def test_leave_script_refuses_each_bad_change(changes, why):
    with pytest.raises(ValueError, match=why): AL.clean("Sumit", changes, today=TODAY)


def test_leave_script_accepts_the_edges():
    name, out = AL.clean("Sumit", [{"date": "2026-12-24", "hours": 7.5}, {"date": "2026-12-28", "hours": 0}, {"date": "2026-10-26", "hours": 8}], today=TODAY)
    assert out == [("2026-10-26", 8), ("2026-12-24", 7.5), ("2026-12-28", 0)], "7.5 h is a half-hour step; 0 h removes the day; 58 days ago is in range"
    with pytest.raises(ValueError, match="Unknown person"): AL.clean("Edgar", [{"date": "2026-12-24", "hours": 8}], today=TODAY)
    assert len(AL.clean("Sumit", [{"date": "2026-12-24", "hours": 8}] * 62, today=TODAY)[1]) == 1, "62 changes is the limit; repeated days become one"


def test_leave_script_replaces_the_same_day_and_removal_with_zero_hours():
    data = {"_all": [{"name": "Sumit", "date": "2026-12-24", "hours": 8, "at": "x"}], "S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}
    out = AL.apply(data, "Sumit", [("2026-12-24", 4), ("2026-11-13", 0)], "now")
    assert out["_all"] == [{"name": "Sumit", "date": "2026-12-24", "hours": 4, "at": "now"}] and out["S24"] == []
