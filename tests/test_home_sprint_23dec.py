"""Two rules from Chetan (23 Dec 2026): time logged after a sprint ended counts for the ticket's sprint even once Jira closed it,
unless the ticket moved to a later sprint; a ticket Jira lists in several sprints belongs to the sprint where its assignee last logged time."""
import importlib.util, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("refresh_hs", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec)
sys.modules["refresh_hs"] = R; spec.loader.exec_module(R)
STARTS = {"S25": "2026-12-01", "S26": "2026-12-17", "S27": None}


def wl(d, h, who="Sumit"): return {"started": d + "T10:00:00.000+0530", "timeSpentSeconds": int(h * 3600), "author": {"displayName": who}}


def test_late_logs_on_a_closed_sprint_count_for_that_sprint():
    pre, inwin, late = R.split_logs([wl("2026-12-05", 6), wl("2026-12-12", 28), wl("2026-12-17", 6)], "2026-12-01", "2026-12-11", False, None)
    assert pre == 0 and late == 0 and round(sum(h for _, h, _ in inwin), 2) == 40      # Sumit's Sprint 25 tickets: 6 + 28 + 6 = 40 h, all in Sprint 25


def test_after_a_move_the_later_sprint_takes_the_logs():
    pre, inwin, late = R.split_logs([wl("2026-12-05", 6), wl("2026-12-12", 28), wl("2026-12-18", 6)], "2026-12-01", "2026-12-11", False, "2026-12-17")
    assert round(sum(h for _, h, _ in inwin), 2) == 34 and late == 6      # the 6 h logged after Sprint 26 began belong to Sprint 26


def test_a_ticket_in_two_sprints_belongs_where_its_assignee_last_logged():
    c = {"S25": 1, "S27": 2}
    assert R.home_sprint(c, "2026-12-10", STARTS) == "S25"      # PROD-4040: delivered and logged in Sprint 25, later moved to Sprint 27 (no dates yet)
    assert R.home_sprint({"S25": 1, "S26": 2}, "2026-12-18", STARTS) == "S26"      # worked again after Sprint 26 began: carried over
    assert R.home_sprint({"S25": 1, "S26": 2}, "2026-12-16", STARTS) == "S25"      # last log before Sprint 26 began
    assert R.home_sprint({"S25": 1, "S26": 2}, None, STARTS) == "S26"      # nothing logged: its latest sprint
    assert R.home_sprint({"S26": 1, "S27": 2}, "2026-11-01", STARTS) == "S26"      # logged before either began: the earliest
