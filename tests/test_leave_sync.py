"""Leave written on the Leave page must show up everywhere the sprint is judged: Capacity, People and Burndown (capacity, time left, verdict, pace target),
and it must never change an original or remaining estimate. Every number is compared with the independent model in test_burndown_math.py."""
import pytest
from test_burndown_math import load, SCEN, cells, num, near, NAMES, CAP, DH

pytestmark = pytest.mark.math
LEAVE_SCENARIOS = ["leave", "leave_calendar", "leave_partial", "leave_outside_capacity", "leave_flips_the_verdict"]


def cap_rows(pg):
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); return {r[0]: r for r in cells(pg, ".capx")}


def people_card(pg, who):
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", who)
    return " ".join(pg.locator("#v-people .pplstats .stat:last-child").inner_text().split())


@pytest.mark.parametrize("name", LEAVE_SCENARIOS)
def test_capacity_page_shows_the_leave_of_the_model(ctx_factory, mock, name):
    pg, M, info = load(ctx_factory, mock, name); rows = cap_rows(pg)
    for n in NAMES:
        r = rows[n]; assert near(num(r[2]), M[n]["leave"]) and near(num(r[3]), CAP - M[n]["leave"]), (name, n, r, M[n]["leave"])
    assert near(num(rows["Team"][2]), sum(M[n]["leave"] for n in NAMES)) and near(num(rows["Team"][3]), sum(CAP - M[n]["leave"] for n in NAMES) + sum(num(rows[x][3]) for x in rows if x not in NAMES + ["Team"]))


@pytest.mark.parametrize("name", LEAVE_SCENARIOS)
def test_people_page_capacity_follows_the_same_leave(ctx_factory, mock, name):
    pg, M, info = load(ctx_factory, mock, name)
    for n in NAMES:
        card = people_card(pg, n); cap = CAP - M[n]["leave"]
        assert f"of {cap:g} h capacity" in card or f"of {cap:.1f} h capacity" in card, (name, n, card, cap)
        assert ("after leave" in card) == (M[n]["leave"] > 0.05), (name, n, card)


@pytest.mark.parametrize("name", LEAVE_SCENARIOS)
def test_burndown_per_person_uses_the_same_leave_for_capacity_time_left_verdict_and_pace(ctx_factory, mock, name):
    pg, M, info = load(ctx_factory, mock, name); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tplan")
    plan = {r[0]: r for r in cells(pg, "#tplan")}; log = {r[0]: r for r in cells(pg, "#tlog")}; lc = {r[0]: r for r in cells(pg, "#leavecap")} if pg.locator("#leavecap").count() else {}
    for n in NAMES:
        m = M[n]
        assert near(num(plan[n][2]), m["E"]) and near(num(plan[n][3]), m["remain"]), "estimates are never changed by leave"
        assert near(num(plan[n][4]), m["left"]) and plan[n][5].startswith(m["verdict"]), (name, n, plan[n], m["left"], m["verdict"])
        assert near(num(log[n][3]), m["exp"]) and near(num(log[n][5]), m["leave"]) and log[n][6] == m["flag"], (name, n, log[n])
        if m["leave"] > .05: assert near(num(lc[n][3]), m["leave"]) and near(num(lc[n][4]), CAP - m["leave"]), (name, n, lc.get(n))
        else: assert n not in lc


@pytest.mark.parametrize("name", LEAVE_SCENARIOS)
def test_the_three_pages_agree_with_each_other(ctx_factory, mock, name):
    pg, M, info = load(ctx_factory, mock, name); rows = cap_rows(pg)
    cards = {n: people_card(pg, n) for n in NAMES}
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tlog"); log = {r[0]: r for r in cells(pg, "#tlog")}
    for n in NAMES:
        assert near(num(rows[n][2]), num(log[n][5])), (name, n, "capacity page leave equals burndown leave")
        assert f"of {num(rows[n][3]):g} h capacity" in cards[n].replace(".0 h", " h"), (name, n, cards[n], rows[n])


def test_leave_changes_the_verdict_and_nothing_else_about_the_estimates(ctx_factory, mock):
    results = {}
    for name in ("no_leave_45h", "leave_flips_the_verdict"):
        pg, M, info = load(ctx_factory, mock, name); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tplan")
        results[name] = {r[0]: r for r in cells(pg, "#tplan")}["Nikita"]
    a, b = results["no_leave_45h"], results["leave_flips_the_verdict"]
    assert a[5].startswith("Achievable") and b[5].startswith("Not achievable"), (a, b)
    assert a[2] == b[2] and a[3] == b[3], "original and remaining estimate are the same with and without leave"
    assert near(num(a[4]) - num(b[4]), 24), "three full days of leave take 24 hours off the time left"


def test_leave_on_planning_days_after_the_sprint_and_weekends_changes_nothing(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "leave_outside_capacity")
    assert all(M[n]["leave"] == 0 for n in NAMES); rows = cap_rows(pg)
    assert all(num(rows[n][2]) == 0 and num(rows[n][3]) == CAP for n in NAMES)
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tlog"); assert pg.locator("#leavecap").count() == 0, "no capacity table when no leave counts"
    card = pg.locator("#leavep").inner_text(); assert "(planning)" in card and "No capacity that day" in card, "leave on a planning day is shown, and says it carries no capacity"
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvlist"); assert "Sumit" in pg.locator("#lvlist").inner_text(), "the leave is still listed on the Leave page, it just carries no capacity"


def test_the_same_leave_in_the_old_and_the_new_storage_form_gives_the_same_numbers(ctx_factory, mock):
    out = {}
    for name in ("leave", "leave_calendar"):
        pg, M, info = load(ctx_factory, mock, name); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tplan")
        out[name] = (cells(pg, "#tplan"), cells(pg, "#tlog"), cap_rows(pg))
    assert out["leave"] == out["leave_calendar"]
