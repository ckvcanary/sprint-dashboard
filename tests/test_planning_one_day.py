"""Sprint Planning is the first day of a sprint, so a 10 day sprint has 9 working days and 72 h of capacity per person (Sprint 25 onwards).
Sprint 24 and older sprints keep their own windows (Sprint 24 had two planning days, 8 working days, 64 h)."""
import json
import pytest
from test_burndown_math import SCEN, cells, num

pytestmark = pytest.mark.math
WIN9 = ["2026-11-10", "2026-11-20"]        # the fixture sprint with only Monday 9 Nov as Sprint Planning


def nine_day(ctx_factory, mock, leave=None, width=1440):
    """The fixture sprint relabelled as Sprint 25 with Monday 9 Nov as the only Sprint Planning day."""
    pg = ctx_factory(width=width)
    def bd(route):
        r = route.fetch(); d = r.json(); x = d.pop("S24"); x["people"] = SCEN["baseline"]["people"]; x["win"] = WIN9; x["start"] = "2026-11-09"; x["name"] = "Sprint 25"; d["S25"] = x
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    def mp(route):
        r = route.fetch(); d = r.json(); d["sprints"] = [x for x in d["sprints"] if x["id"] != "S24"] + [{"id": "S25", "name": "Sprint 25", "r": ""}]
        for st in d["stories"]:
            if st["sprint"] == "S24": st["sprint"] = "S25"
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/burndown.json*", bd); pg.route("**/data/map.json*", mp)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": leave or []}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); return pg


def test_burndown_shows_one_planning_day_and_nine_capacity_days(ctx_factory, mock):
    pg = nine_day(ctx_factory, mock); pg.click('[data-tab="bd"]'); pg.click('[data-bdview="overall"]'); pg.wait_for_selector(".term")
    t = pg.locator(".term"); assert t.locator(".sdc").count() == 10 and t.locator(".sdc.plan").count() == 1 and t.locator(".sdc.cap").count() == 9
    assert [" ".join(c.split()) for c in t.locator(".sdc").all_inner_texts()][:2] == ["MON 9 Planning", "TUE 10 Day 2"]
    tiles = {" ".join(x.split()) for x in t.locator(".sfc").all_inner_texts()}
    assert tiles == {"CAPACITY PER PERSON 72 h 9 days × 8 h", "WORKING TIME 11:00 – 19:00 IST, every working day", "CAPACITY DAYS 9 Days 2 to 10", "SPRINT PLANNING 1 day Day 1, no capacity"}, tiles
    assert "of 9" in pg.locator("#wcap").inner_text() and "72 hours" in pg.locator("#capov").inner_text() and "216 hours" in pg.locator("#capov").inner_text()


def test_capacity_page_and_people_page_use_72_hours(ctx_factory, mock):
    pg = nine_day(ctx_factory, mock); pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx")
    rows = {r[0]: r for r in cells(pg, ".capx")}
    assert all(num(rows[n][3]) == 72 for n in ("Nikita", "Sumit", "Aditi")), rows
    assert "9 capacity days" in pg.evaluate("() => TT.capleg.rows[0][2]")      # 28 Dec: the legend is a short label; the formula sits under its (i)
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", "Nikita"); assert "of 72 h capacity" in pg.locator("#v-people .pplstats .stat:last-child").inner_text()


def test_leave_on_the_planning_day_carries_nothing_and_leave_on_a_working_day_takes_hours_off_72(ctx_factory, mock):
    pg = nine_day(ctx_factory, mock, leave=[{"name": "Nikita", "date": "2026-11-09", "hours": 8}, {"name": "Sumit", "date": "2026-11-10", "hours": 8}, {"name": "Aditi", "date": "2026-11-12", "hours": 3}])
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); rows = {r[0]: r for r in cells(pg, ".capx")}
    assert (num(rows["Nikita"][2]), num(rows["Nikita"][3])) == (0, 72), "Monday 9 Nov is Sprint Planning"
    assert (num(rows["Sumit"][2]), num(rows["Sumit"][3])) == (8, 64) and (num(rows["Aditi"][2]), num(rows["Aditi"][3])) == (3, 69)
    pg.wait_for_selector("#leavep"); assert pg.locator("#leavep").inner_text().count("Sumit") >= 1      # 27 Dec: the leave card sits on Capacity and no longer repeats the capacity table (rows above hold 8 h and 64 h)


def test_sprint_24_and_older_keep_their_own_64_hours_and_sprint_25_onwards_follow_their_working_days(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx")
    assert "64 h, fixed for Sprint 24 and earlier" in pg.evaluate("() => TT.capleg.rows[0][2]") and pg.evaluate("capOf('S24')") == 64 and pg.evaluate("capOf('S22')") == 64 and pg.evaluate("capOf('S23')") == 64 and pg.evaluate("capOf('NOPE')") == 64
    pg.evaluate("BD.S25 = { name: 'Sprint 25', win: ['2026-12-01', '2026-12-11'], start: '2026-11-30', end: '2026-12-11', people: {} }; BD.S26 = { name: 'Sprint 26', win: ['2026-12-15', '2026-12-25'], start: '2026-12-14', end: '2026-12-25', people: {} }")
    assert pg.evaluate("capOf('S25')") == 72 and pg.evaluate("capOf('S26')") == 72, "Sprint 25 onwards: one planning day, 9 working days, 72 h"
