import re
"""The 'show the math' panels (Burndown "Can the work be finished?" and the Capacity page), the grouped leave table and the Sprint success info box.
The numbers inside the panels are compared with the independent model in test_math_fuzz.py; this file checks what a person does and sees:
opening and closing, the hover hint, the keyboard, what survives a redraw, the Leave number on Capacity, a phone, safety against odd names, and sums that always add up."""
import random, re
from decimal import Decimal
import pytest
import mathmodel as mm, mathdriver as md
from test_math_fuzz import POOL

pytestmark = pytest.mark.math

AT = "2026-12-20T16:20"        # Sunday 20 Dec, 4:20 PM IST: two capacity days of Sprint 26 have passed (Thu 17, Fri 18), Monday 21 is next
PEOPLE = {"Nikita": {"E": 56.0, "logs": {"2026-12-17": 3.5, "2026-12-18": 3.6}, "burn": {"2026-12-17": 3.5, "2026-12-18": 3.6}},
          "Sumit": {"E": 40.0, "logs": {"2026-12-17": 8.0}, "burn": {"2026-12-17": 8.0}}}
LEAVE = {"_all": [{"name": "Nikita", "date": "2026-12-28", "hours": 8}, {"name": "Nikita", "date": "2026-12-29", "hours": 8},
                  {"name": "Sumit", "date": "2026-12-18", "hours": 8}, {"name": "Sumit", "date": "2026-12-21", "hours": 4}]}


@pytest.fixture
def bd(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())      # nothing may be loaded behind the made-up sprint's back
    md.load_bd(pg, md.bd_scenario("S26", PEOPLE, LEAVE, AT, open_panels=False)); return pg


def cap_page(pg, leave=LEAVE, open_rows=(), people=("Nikita", "Sumit"), sid="S26"):
    sp = md.SPRINTS[sid]
    stories = [{"key": f"PROD-{8100 + i}", "title": f"Story {i}", "sprint": sid, "a": n, "own": 0, "sp": None, "s": "Backlog", "epic": None, "tasks": [{"a": n, "h": 40 if n == "Nikita" else 24, "st": 0}, {"a": n, "h": 16, "st": 0}]} for i, n in enumerate(people)]
    pg.evaluate(md.SET_CAP, dict(id=sid, name=sp["name"], start=sp["start"], end=sp["end"], win=sp["win"], stories=stories, leave=leave, asofIso=md.ist_to_iso(AT), open=list(open_rows)))
    pg.wait_for_selector("table.capx")


def row(pg, name, table="#tplan"): return pg.locator(f"{table} tbody tr.mrow").filter(has_text=name).first
def panels(pg): return pg.locator("section:not([hidden]) tr.mathrow")      # the page that is showing (the others stay in the page, hidden)
def blocks_of(pg, who): return {b["p"]: b for p in pg.evaluate(md.READ_PANELS) if p["key"].split("|", 2)[2] == who for b in p["blocks"]}


# ---------------------------------------------------------------- opening and closing
def test_a_click_on_a_row_opens_its_math_and_another_click_closes_it(bd):
    assert panels(bd).count() == 0
    row(bd, "Nikita").locator("td").first.locator("b").click()
    assert panels(bd).count() == 1 and panels(bd).first.get_attribute("data-mf") == "bd|S26|Nikita"
    assert row(bd, "Nikita").locator(".mbtn").get_attribute("aria-expanded") == "true"
    txt = panels(bd).first.inner_text(); assert "The math for Nikita" in txt
    assert [b["p"] for b in bd.evaluate(md.READ_PANELS)[0]["blocks"]] == ["capacity", "estimate", "remaining", "left", "verdict"]
    row(bd, "Nikita").locator("td").nth(3).click()                      # a number cell closes it too
    assert panels(bd).count() == 0 and row(bd, "Nikita").locator(".mbtn").get_attribute("aria-expanded") == "false"


def test_rows_open_one_at_a_time_or_together_and_the_everyone_row_has_its_own(bd):
    for n in ("Nikita", "Sumit", "Everyone"): row(bd, n).locator("td").first.click()
    assert panels(bd).count() == 3
    assert {p.get_attribute("data-mf") for p in panels(bd).all()} == {"bd|S26|Nikita", "bd|S26|Sumit", "bd|S26|Everyone"}
    each = {p["key"].split("|")[2]: p["title"] for p in bd.evaluate(md.READ_PANELS)}
    assert each == {"Nikita": "The math for Nikita", "Sumit": "The math for Sumit", "Everyone": "The math for everyone"}
    row(bd, "Sumit").locator("td").first.click(); assert {p.get_attribute("data-mf") for p in panels(bd).all()} == {"bd|S26|Nikita", "bd|S26|Everyone"}


def test_a_click_that_is_not_meant_to_open_the_math_does_not(bd):
    row(bd, "Nikita").locator("td").first.click(); assert panels(bd).count() == 1
    panels(bd).first.locator(".mans").click(); assert panels(bd).count() == 1, "a click inside the panel must not close it"
    panels(bd).first.locator(".mtl").nth(1).click(); assert panels(bd).count() == 1
    row(bd, "Nikita").locator("td").first.click(); assert panels(bd).count() == 0
    # text that is being selected is not a click on the row
    bd.evaluate("() => { const r = document.createRange(); r.selectNodeContents(document.querySelector('#tplan tbody tr.mrow td:nth-child(3)')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }")
    row(bd, "Nikita").locator("td").nth(2).dispatch_event("click"); assert panels(bd).count() == 0
    bd.evaluate("() => getSelection().removeAllRanges()")
    row(bd, "Nikita").locator("td").nth(2).dblclick(); assert panels(bd).count() == 1, "a double click opens it once and leaves it open"


def test_the_hint_says_a_row_opens(bd):
    assert "Open a row to see the math" in bd.locator("#v-bd .mhint").first.inner_text()
    cap_page(bd); assert "Open a row to see the math" in bd.locator("#v-cap .mhint").first.inner_text()


# ---------------------------------------------------------------- the hover effect
def test_pointing_at_a_row_tints_it_and_lights_the_arrow(bd):
    r = row(bd, "Nikita"); cell, btn = r.locator("td").nth(2), r.locator(".mbtn")
    bg0, col0, tf0 = cell.evaluate("e => getComputedStyle(e).backgroundColor"), btn.evaluate("e => getComputedStyle(e).color"), btn.locator("svg").evaluate("e => getComputedStyle(e).transform")
    bd.mouse.move(5, 5); r.hover(); bd.wait_for_timeout(300)
    bg1, col1, tf1 = cell.evaluate("e => getComputedStyle(e).backgroundColor"), btn.evaluate("e => getComputedStyle(e).color"), btn.locator("svg").evaluate("e => getComputedStyle(e).transform")
    assert bg1 != bg0 and "0, 0, 0, 0" in bg0, (bg0, bg1)
    assert col1 != col0, "the arrow darkens when the row is pointed at"
    assert tf0 != tf1, "and nudges toward the click"
    assert r.evaluate("e => getComputedStyle(e).cursor") == "pointer"
    bd.mouse.move(5, 5); bd.wait_for_timeout(300); assert cell.evaluate("e => getComputedStyle(e).backgroundColor") == bg0, "the tint goes away with the pointer"


def test_an_open_row_keeps_its_arrow_turned_down(bd):
    row(bd, "Sumit").locator("td").first.click()
    t = row(bd, "Sumit").locator(".mbtn svg").evaluate("e => getComputedStyle(e).transform"); assert t != "none" and t.startswith("matrix"), t


# ---------------------------------------------------------------- the keyboard
def test_the_arrow_button_works_from_the_keyboard(bd):
    b = row(bd, "Nikita").locator(".mbtn"); b.focus()
    assert b.evaluate("e => getComputedStyle(e).outlineStyle") != "none", "a focused arrow shows a ring"
    bd.keyboard.press("Enter"); assert panels(bd).count() == 1 and b.get_attribute("aria-expanded") == "true"
    assert bd.evaluate("document.activeElement.className") == "mbtn", "focus stays on the arrow after it opens"
    bd.keyboard.press("Space"); assert panels(bd).count() == 0 and b.get_attribute("aria-expanded") == "false"
    assert b.get_attribute("aria-label") == "Show the math for Nikita"


def test_the_panel_is_a_labelled_region(bd):
    row(bd, "Nikita").locator("td").first.click()
    assert panels(bd).first.locator(".mp").get_attribute("role") == "region" and panels(bd).first.locator(".mp").get_attribute("aria-label") == "The math"


# ---------------------------------------------------------------- what survives a redraw
def test_open_panels_stay_open_when_the_page_is_drawn_again(bd):
    row(bd, "Nikita").locator("td").first.click(); row(bd, "Everyone").locator("td").first.click()
    bd.evaluate("() => renderBd()"); assert {p.get_attribute("data-mf") for p in panels(bd).all()} == {"bd|S26|Nikita", "bd|S26|Everyone"}
    bd.select_option("#bdwho", "Nikita"); assert panels(bd).count() == 1 and panels(bd).first.get_attribute("data-mf") == "bd|S26|Nikita"       # one person chosen: the same panel
    bd.select_option("#bdwho", "Team"); assert panels(bd).count() == 2
    bd.evaluate("() => { selOne = 'S25'; show(); }"); assert panels(bd).count() == 0, "another sprint has its own panels"
    bd.evaluate("() => { selOne = 'S26'; show(); }"); assert panels(bd).count() == 2, "and they are still open when you come back"


def test_a_new_pull_changes_the_numbers_inside_an_open_panel(bd):
    row(bd, "Nikita").locator("td").first.click()
    before = bd.evaluate(md.READ_PANELS)[0]["blocks"][2]["value"]
    bd.evaluate("() => { BD.S26.people.Nikita.burn['2026-12-18'] += 4; BD.S26.people.Nikita.logs['2026-12-18'] += 4; renderBd(); }")
    after = bd.evaluate(md.READ_PANELS)[0]["blocks"][2]["value"]
    assert (before, after) == ("48.9 h", "44.9 h"), (before, after)
    assert bd.locator("#tplan tbody tr.mrow").filter(has_text="Nikita").locator("td").nth(3).inner_text().strip() == "44.9"


# ---------------------------------------------------------------- Burndown: the numbers a person would check by hand
def test_nikitas_forty_hours_are_explained_step_by_step(bd):
    """56 h capacity, 16 h of it already passed (Thu 17 and Fri 18 Dec), so 40 h are left: five days from Monday 21 to Friday 25"""
    row(bd, "Nikita").locator("td").first.click(); b = blocks_of(bd, "Nikita")
    assert b["capacity"]["lines"][0] == "(9 working days) × (8 h a day) = 72 h" and b["capacity"]["lines"][1] == "(72 h) − (16 h of leave) = 56 h"
    assert b["capacity"]["chips"] == [["leave", "Leave taken off Mon 28 Dec – Tue 29 Dec"]]
    assert b["left"]["lines"] == ["(56 h capacity) − (16 h already passed) = 40 h"]
    assert b["left"]["chips"] == [["passed", "Passed Thu 17 Dec – Fri 18 Dec"], ["left", "Left Mon 21 Dec – Fri 25 Dec"]], "the two leave days (Mon 28 and Tue 29 Dec) carry no capacity, so they are not left"
    assert b["remaining"]["lines"] == ["(56 h) − (7.1 h logged against the estimates) = 48.9 h"]
    assert b["verdict"]["lines"] == ["(48.9 h remaining) − (40 h time left) = 8.9 h more than the time left"] and b["verdict"]["value"] == "Not achievable"


def test_part_days_and_leave_on_a_day_are_named_in_the_time_left_note(bd):
    row(bd, "Sumit").locator("td").first.click(); b = blocks_of(bd, "Sumit")
    assert b["capacity"]["lines"][1] == "(72 h) − (12 h of leave) = 60 h" and b["capacity"]["chips"] == [["leave", "Leave taken off Fri 18 Dec, Mon 21 Dec (4 h)"]]
    assert b["left"]["chips"] == [["passed", "Passed Thu 17 Dec"], ["left", "Left Mon 21 Dec (4 h), Tue 22 Dec – Tue 29 Dec"]]


def test_a_person_with_no_work_and_a_person_with_nothing_left(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    people = {"Nikita": {"E": 0.0, "logs": {"2026-12-17": 2.0}, "burn": {}}, "Sumit": {"E": 8.0, "logs": {"2026-12-17": 8.0}, "burn": {"2026-12-17": 8.0}}}
    md.load_bd(pg, md.bd_scenario("S26", people, {}, AT)); blocks = {p["key"].split("|")[2]: {b["p"]: b for b in p["blocks"]} for p in pg.evaluate(md.READ_PANELS)}
    assert blocks["Nikita"]["verdict"]["value"] == "No work planned" and blocks["Nikita"]["remaining"]["lines"] == ["No estimate, so nothing remains"]
    assert blocks["Sumit"]["verdict"]["value"] == "Completed" and blocks["Sumit"]["verdict"]["lines"] == ["(8 h original estimate) − (8 h logged) = 0 h"]


def test_everyone_follows_the_team_totals_while_the_sprint_runs_and_names_the_person_who_is_short(bd):      # 28 Dec 2026 (QA7): the team verdict compares the team's work left with the team's time left
    row(bd, "Everyone").locator("td").first.click(); b = blocks_of(bd, "Everyone")
    assert b["verdict"]["value"] == "Achievable" and b["verdict"]["lines"][0].startswith("(") and "of room" in b["verdict"]["lines"][0]
    assert "Nikita is short on their own tasks" in b["verdict"]["note"] and "the team as a whole has room" in b["verdict"]["note"]
    assert b["capacity"]["lines"] == ["(Nikita 56 h) + (Sumit 60 h) = 116 h"] and [c.strip() for c in b["capacity"]["note"].split("Leave") if c.strip()] == ["Nikita 16 h", "Sumit 12 h"]


# ---------------------------------------------------------------- Capacity: the Leave number opens the leave days
def test_the_leave_number_opens_the_days_and_hours(bd):
    cap_page(bd)
    r = row(bd, "Sumit", "table.capx"); r.locator("td.lvc .lvlk").click()
    assert panels(bd).count() == 1
    hot = panels(bd).first.locator(".mdb.hot"); assert hot.count() == 1 and hot.get_attribute("data-p") == "leave"
    chips = [c.strip() for c in hot.locator(".mdc").all_inner_texts()]; assert [re.sub(r"\s+", " ", c) for c in chips] == ["Fri 18 Dec 8 h", "Mon 21 Dec 4 h"]
    assert hot.locator(".mdf").first.inner_text() == "(1 day × 4 h) + (1 day × 8 h) = 12 h"
    r.locator("td").first.click(); assert panels(bd).count() == 0
    r.locator("td").first.click(); assert panels(bd).first.locator(".mdb.hot").count() == 0, "opened from the name, the leave block is not marked"
    r.locator("td.lvc .lvlk").click(); assert panels(bd).first.locator(".mdb.hot").count() == 1 and panels(bd).count() == 1, "the Leave number on an open row points at the leave block"
    r.locator("td.lvc .lvlk").click(); assert panels(bd).count() == 0


def test_leave_that_does_not_count_is_listed_with_its_reason(bd):
    leave = {"_all": [{"name": "Nikita", "date": "2026-12-16", "hours": 8}, {"name": "Nikita", "date": "2026-12-22", "hours": 8}, {"name": "Nikita", "date": "2026-12-30", "hours": 8}]}
    cap_page(bd, leave, ["Nikita"]); b = {x["p"]: x for x in bd.evaluate(md.READ_PANELS)[0]["blocks"]}
    assert b["leave"]["value"] == "8 h" and b["capacity"]["value"] == "64 h", "only Tue 22 Dec counts: 72 − 8"
    skipped = [c[1] for c in b["leave"]["chips"] if c[0] == "skip"]
    assert skipped == ["Wed 16 Dec, 8 h leave: Sprint Planning day, which carries no capacity, so capacity is not reduced", "Wed 30 Dec, 8 h leave: falls after the sprint ends (Tue 29 Dec), so capacity is not reduced"], skipped


def test_the_team_row_adds_up_every_persons_numbers(bd):
    cap_page(bd, LEAVE, ["Team"]); b = {x["p"]: x for x in bd.evaluate(md.READ_PANELS)[0]["blocks"]}
    assert b["estimate"]["lines"] == ["(Nikita 56 h) + (Sumit 40 h) = 96 h"] and b["leave"]["lines"] == ["(Nikita 16 h) + (Sumit 12 h) = 28 h"]
    assert b["capacity"]["lines"] == ["(5 people) × (72 h each) = 360 h", "(360 h) − (28 h of leave) = 332 h"], "Sprint 26 has five people on the Capacity page, with or without work"
    assert b["over"]["value"] == "−236 h" and b["over"]["lines"] == ["(96 h estimate) − (332 h capacity) = −236 h"]


# ---------------------------------------------------------------- sums that always add up
def test_a_sum_is_printed_with_the_decimals_it_needs_to_be_right(bd):
    got = bd.evaluate("() => [mdSub(40, 1.3), mdSub(10.04, 5.06), mdSub(0.45, 0.05), mdSum([81.05, 85.5]), mdSum([2.55, 2.55]), mdSum([1, 2, 3]), mdSub(56, 7.083333)]")
    assert got[0] == {"a": "40", "b": "1.3", "c": "38.7"}
    assert got[1] == {"a": "10.04", "b": "5.06", "c": "4.98"}, "one decimal would print 10 − 5.1 = 5"
    assert got[2] == {"a": "0.5", "b": "0.1", "c": "0.4"}, "one decimal is enough here: 0.5 − 0.1 = 0.4 is right as printed"
    assert got[3] == {"p": ["81.1", "85.5"], "t": "166.6"}, "81.1 + 85.5 = 166.6 is right as printed"
    assert got[4] == {"p": ["2.55", "2.55"], "t": "5.1"}
    assert got[5] == {"p": ["1", "2", "3"], "t": "6"}, "whole numbers stay whole"
    assert got[6]["c"] == "48.917" or got[6]["c"] == "48.9", got[6]


def test_the_printed_sum_helper_is_right_for_thousands_of_random_numbers(bd):
    rnd = random.Random(7); pairs = [(round(rnd.uniform(0, 200), rnd.choice([0, 1, 2, 3, 6])), round(rnd.uniform(0, 200), rnd.choice([0, 1, 2, 3, 6]))) for _ in range(3000)]
    subs = bd.evaluate("ps => ps.map(([a, b]) => mdSub(a, b))", pairs)
    for (a, b), s in zip(pairs, subs):
        assert Decimal(s["a"]) - Decimal(s["b"]) == Decimal(s["c"].replace("−", "-")), (a, b, s)
        assert abs(Decimal(s["a"]) - Decimal(repr(a))) <= Decimal("0.00005") or len(s["a"].split(".")[-1]) <= 4, (a, s)
    sums = bd.evaluate("ps => ps.map(([a, b]) => mdSum([a, b, a / 3]))", pairs)
    for (a, b), s in zip(pairs, sums):
        assert sum(Decimal(x) for x in s["p"]) == Decimal(s["t"]), (a, b, s)
    clean = bd.evaluate("() => [mdSub(5.5, 2.5), mdSub(72, 16), mdSum([8, 8, 4]), mdSub(48.5, 0.5)]")
    assert all("." not in x["c"] or len(x["c"].split(".")[1]) == 1 for x in clean if "c" in x), clean      # data with halves never grows extra decimals


def test_a_division_prints_the_quotient_it_really_gives(bd):
    got = bd.evaluate("() => [fitDiv(100, 7.65), fitDiv(48, 7.5), fitDiv(51, 7.5), fitDiv(10, 3)]")
    assert got[0]["c"] == "13.1" and Decimal(got[0]["a"]) / Decimal(got[0]["b"]) - Decimal(got[0]["c"]) < Decimal("0.05"), got[0]
    assert got[1] == {"a": "48", "b": "7.5", "c": "6.4"} and got[2] == {"a": "51", "b": "7.5", "c": "6.8"} and got[3]["c"] == "3.3"


# ---------------------------------------------------------------- odd names and corrupt data never break a panel
def test_a_name_with_markup_or_a_bar_does_not_run_or_break_anything(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    evil = '"><img src=x onerror="window.__pwn=1">'; people = {evil: dict(PEOPLE["Nikita"]), "A|B": dict(PEOPLE["Sumit"])}
    leave = {"_all": [{"name": evil, "date": "2026-12-28", "hours": 8}, {"name": "A|B", "date": "2026-12-21", "hours": 4}]}
    plan, log, panels_ = md.load_bd(pg, md.bd_scenario("S26", people, leave, AT)); pg.wait_for_timeout(200)
    assert pg.evaluate("window.__pwn") is None and pg.locator("#v-bd img[src='x']").count() == 0
    assert {r[0] for r in plan} == {evil, "A|B", "Everyone"} and {p["key"].split("|", 2)[2] for p in panels_} == {evil, "A|B", "Everyone"}
    cap_page(pg, leave, [evil, "A|B", "Team"], people=(evil, "A|B")); pg.wait_for_timeout(200)
    assert pg.evaluate("window.__pwn") is None and pg.locator("#v-cap img[src='x']").count() == 0 and panels(pg).count() == 1      # only names the Capacity page knows are listed


def test_corrupt_leave_entries_are_ignored_everywhere_and_never_crash(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    junk = [None, 5, "x", [1], {}, {"name": "Nikita"}, {"name": "Nikita", "date": "2026-12-21"}, {"name": "Nikita", "date": "2026-12-21", "hours": -4}, {"name": "Nikita", "date": "2026-12-21", "hours": "abc"},
            {"name": "Nikita", "date": "2026-13-40", "hours": 4}, {"name": "", "date": "2026-12-21", "hours": 4}, {"name": "Nikita", "date": "2026-12-21", "hours": 0}, {"name": "Nikita", "date": "2026-12-21", "hours": [4]}]
    plan, log, _ = md.load_bd(pg, md.bd_scenario("S26", PEOPLE, {"_all": junk, "S26": junk}, AT)); assert not pg.errors
    base, _, _ = md.load_bd(pg, md.bd_scenario("S26", PEOPLE, {}, AT))
    assert plan == base, "junk entries change nothing"
    pg.evaluate("() => { tab = 'leave'; show(); }"); pg.wait_for_selector("#v-leave"); assert not pg.errors and "NaN" not in pg.locator("#v-leave").inner_text()


def test_leave_over_eight_hours_in_a_day_counts_eight(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    plan, _, _ = md.load_bd(pg, md.bd_scenario("S26", PEOPLE, {"_all": [{"name": "Nikita", "date": "2026-12-22", "hours": 12}]}, AT))
    assert [r for r in plan if r[0] == "Nikita"][0][1] == "64", "72 h minus one day (8 h), never 12 h"


def test_later_leave_for_the_same_day_replaces_the_earlier_one(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    plan, _, _ = md.load_bd(pg, md.bd_scenario("S26", PEOPLE, {"S26": [{"name": "Nikita", "date": "2026-12-22", "hours": 8}], "_all": [{"name": "Nikita", "date": "2026-12-22", "hours": 4}]}, AT))
    assert [r for r in plan if r[0] == "Nikita"][0][1] == "68", "the Leave page's own list is newer: 4 h, not 8 h and not 12 h"


def test_a_person_on_leave_every_day_has_no_capacity_and_no_error(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    leave = {"_all": [{"name": "Nikita", "date": d, "hours": 8} for d in md.SPRINTS["S26"]["wd"]]}
    plan, log, panels_ = md.load_bd(pg, md.bd_scenario("S26", PEOPLE, leave, AT)); r = [x for x in plan if x[0] == "Nikita"][0]
    assert r[1] == "0" and r[4] == "0" and r[5].startswith("Not achievable"), r
    b = {x["p"]: x for x in [p for p in panels_ if p["key"].endswith("Nikita")][0]["blocks"]}
    assert b["capacity"]["lines"][1] == "(72 h) − (72 h of leave) = 0 h" and b["left"]["lines"] == ["(0 h capacity) − (0 h already passed) = 0 h"], b["left"]["lines"]
    assert b["left"]["chips"][:2] == [["passed", "Passed none yet"], ["left", "Left none"]] and not pg.errors


def test_an_older_sprint_with_a_fixed_64_hours_takes_leave_off_in_real_hours(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    leave = {"_all": [{"name": "Nikita", "date": "2026-10-28", "hours": 8}, {"name": "Nikita", "date": "2026-10-29", "hours": 8}]}
    plan, _, panels_ = md.load_bd(pg, md.bd_scenario("S23", {"Nikita": {"E": 40.0, "logs": {}, "burn": {}}}, leave, "2026-10-27T15:00"))
    assert [r for r in plan if r[0] == "Nikita"][0][1] == "48", "64 h minus 16 h of leave"
    cap = [b for b in panels_[0]["blocks"] if b["p"] == "capacity"][0]
    assert cap["lines"][0].startswith("64 h, fixed for Sprint 24 and earlier, spread over 10 days (6.4 h a day)") and cap["lines"][1] == "(64 h) − (16 h of leave) = 48 h"
    assert mm.check_arithmetic(cap["lines"][1]) is None


def test_leave_larger_than_the_fixed_capacity_never_gives_a_negative_capacity(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    leave = {"_all": [{"name": "Nikita", "date": d, "hours": 8} for d in md.SPRINTS["S23"]["wd"]]}      # 10 days = 80 h of leave against a fixed 64 h
    plan, _, panels_ = md.load_bd(pg, md.bd_scenario("S23", {"Nikita": {"E": 40.0, "logs": {}, "burn": {}}}, leave, "2026-10-27T15:00"))
    assert [r for r in plan if r[0] == "Nikita"][0][1] == "0"
    cap = [b for b in panels_[0]["blocks"] if b["p"] == "capacity"][0]; assert cap["lines"][1] == "(64 h) − (80 h of leave) = −16 h, so capacity is 0 h" and mm.check_arithmetic(cap["lines"][1]) is None
    cap_page(pg, leave, ["Nikita"], people=("Nikita",), sid="S23"); assert pg.evaluate(md.READ_TABLE, "table.capx")[0][3] == "0"


# ---------------------------------------------------------------- the grouped list of leave days
def grouped(pg, leave, who="Team"):
    cap_page(pg, leave, people=("Nikita", "Sumit", "Rushikesh", "Aditi"))      # 27 Dec: the days-on-leave table is on Capacity
    return pg.evaluate(md.READ_TABLE, "#leavep table.lvg:not(#leavecap)"), pg.evaluate("() => [...document.querySelector('#leavep table.lvg:not(#leavecap)').querySelectorAll('thead th')].map(t => t.innerText)")      # F11 (25 Dec 2026): leave after the sprint has its own table with the same columns under a plain heading


def test_days_on_leave_are_grouped_into_one_row_per_period(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    days = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]
    leave = {"_all": [{"name": "Sumit", "date": d, "hours": 8} for d in days] + [{"name": "Rushikesh", "date": "2026-12-16", "hours": 8}, {"name": "Nikita", "date": "2026-12-28", "hours": 8}, {"name": "Nikita", "date": "2026-12-29", "hours": 8}, {"name": "Nikita", "date": "2026-12-30", "hours": 8}]}
    rows, heads = grouped(pg, leave)
    assert [re.sub(r"\s*i$", "", h.lower().split("\n")[0]).strip() for h in heads] == ["person", "leave period", "days", "hours on leave", "counts toward capacity"]
    assert rows == [["Rushikesh", "Wed 16 Dec", "1", "8", "No, Sprint Planning day"],
                    ["Sumit", "Fri 18 Dec – Fri 25 Dec", "6", "48", "Yes"],
                    ["Nikita", "Mon 28 Dec – Tue 29 Dec", "2", "16", "Yes"],
                    ["Nikita", "Wed 30 Dec", "1", "8", "No, after the sprint"]], rows


def test_a_change_in_hours_starts_a_new_period_and_people_keep_their_rows_together(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    leave = {"_all": [{"name": "Sumit", "date": "2026-12-21", "hours": 8}, {"name": "Sumit", "date": "2026-12-22", "hours": 8}, {"name": "Sumit", "date": "2026-12-23", "hours": 4}, {"name": "Sumit", "date": "2026-12-24", "hours": 4},
                      {"name": "Aditi", "date": "2026-12-22", "hours": 8}, {"name": "Sumit", "date": "2026-12-28", "hours": 8}]}
    rows, _ = grouped(pg, leave)
    assert [r[0] for r in rows] == ["Sumit", "Sumit", "Sumit", "Aditi"], "each person's periods sit together, people ordered by their first leave day"
    assert [r[1] for r in rows] == ["Mon 21 Dec – Tue 22 Dec", "Wed 23 Dec – Thu 24 Dec", "Mon 28 Dec", "Tue 22 Dec"] and [r[2] for r in rows] == ["2", "2", "1", "1"]
    assert [r[3] for r in rows] == ["16", "8", "8", "8"]


def test_the_grouped_table_keeps_its_columns_on_a_narrow_window(ctx_factory, mock):
    pg = ctx_factory(width=900); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    grouped(pg, {"_all": [{"name": "Sumit", "date": d, "hours": 8} for d in ("2026-12-18", "2026-12-21")]})
    assert pg.evaluate("() => { const t = document.querySelector('#leavep table.lvg'); return t.scrollWidth <= t.parentElement.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth + 1; }")


# ---------------------------------------------------------------- the Sprint success info box
def test_the_sprint_success_box_is_laid_out_in_sections(bd):
    parts = bd.evaluate("""() => { const d = document.createElement('div'); d.innerHTML = ttHtml(TT.success, 'success'); const q = s => [...d.querySelectorAll(s)].map(x => x.innerText.trim());
      return { title: q('.tth'), sub: q('.ttp'), sections: q('.tpt'), formula: q('.tpf'), sym: [...d.querySelectorAll('.tsy')].map(x => x.innerText.trim()), means: [...d.querySelectorAll('.ttr td:not(.tsy)')].map(x => x.innerText.trim()),
        groups: [...d.querySelectorAll('.ttg')].map(g => [g.querySelector('.tpt').innerText.trim(), [...g.querySelectorAll('.tchip')].map(c => c.innerText.trim())]), note: q('.ttnote'), tables: d.querySelectorAll('table').length }; }""")
    assert parts["title"] == ["Sprint success"] and parts["sections"][:2] == ["Formula", "What each one means"]
    assert parts["formula"] == ["Success rate = C / T"] and parts["sym"] == ["C", "T"], "only the two letters sit in the symbol column"
    assert parts["means"] == ["Tasks closed, also work closed after the sprint ended.", "Tasks committed: every sub-task, and every user story with no sub-tasks, in the sprint at its end. A task that later moved out still counts."]      # the retrospective's rule (F01, 24 Dec 2026)
    assert [g[0] for g in parts["groups"]] == ["Epic is closed in", "User story is closed in", "Sub-task is closed in"]
    expect = bd.evaluate("() => [EPIC_CLOSED, STORY_CLOSED, TASK_CLOSED]")
    for (label, chips), want in zip(parts["groups"], expect): assert chips == want, (label, chips)
    assert parts["note"] == [bd.evaluate("TT.closed.note")]


def test_the_sprint_success_box_fits_its_card_in_the_browser(bd):
    bd.click('[data-tab="bd"]'); bd.evaluate("() => { tab = 'bd'; bdView = 'overall'; show(); }")
    btn = bd.locator('#v-bd [data-tip="@success"]').first; btn.scroll_into_view_if_needed(); btn.hover(); bd.wait_for_selector("#gtip:not([hidden])")
    box = bd.evaluate("""() => { const t = document.querySelector('#gtip'), r = t.getBoundingClientRect(); const bad = [...t.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible').length;
      return { w: r.width, right: r.right, left: r.left, over: t.scrollWidth - t.clientWidth, bad, sym: [...t.querySelectorAll('.tsy')].map(e => Math.round(e.getBoundingClientRect().width)) }; }""")
    assert box["over"] <= 1 and box["left"] >= 0 and box["right"] <= 1440 and box["bad"] == 0, box
    assert max(box["sym"]) <= 60, "the symbol column stays narrow; the explanation gets the room"
    text = bd.locator("#gtip").inner_text().lower(); assert "calculation" in text or "example" in text


# ---------------------------------------------------------------- a phone
@pytest.fixture
def phone(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())
    md.load_bd(pg, md.bd_scenario("S26", PEOPLE, LEAVE, AT, open_panels=False)); return pg


def test_on_a_phone_the_math_button_opens_the_panel_and_a_tap_on_the_card_does_not(phone):
    btn = row(phone, "Nikita").locator(".mbtn")
    assert btn.evaluate("e => getComputedStyle(e, '::before').content") == '"Math"'
    row(phone, "Nikita").locator("td").first.locator("b").tap(); assert panels(phone).count() == 0, "a tap on the card opens the card, not the math"
    btn.tap(); assert panels(phone).count() == 1 and btn.get_attribute("aria-expanded") == "true"
    p = phone.evaluate("() => { const r = document.querySelector('tr.mathrow .mp').getBoundingClientRect(); return { l: r.left, r: r.right, doc: document.documentElement.scrollWidth, w: innerWidth }; }")
    assert p["l"] >= 0 and p["r"] <= p["w"] and p["doc"] <= p["w"] + 1, p
    assert phone.evaluate("() => Math.min(...[...document.querySelectorAll('tr.mathrow *')].filter(e => e.children.length === 0 && e.innerText.trim()).map(e => parseFloat(getComputedStyle(e).fontSize)))") >= 11
    btn.tap(); assert panels(phone).count() == 0


def test_the_phone_math_button_has_a_44_pixel_touch_area(phone):
    btn = row(phone, "Nikita").locator(".mbtn"); btn.scroll_into_view_if_needed(); box = btn.bounding_box()
    hit = phone.evaluate("([x, y, h]) => [document.elementFromPoint(x, y - h / 2 - 7), document.elementFromPoint(x, y + h / 2 + 7)].map(e => !!(e && e.closest('.mbtn')))", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, box["height"]])
    assert hit == [True, True] and box["height"] + 16 >= 44, (box, hit)


def test_on_a_phone_the_panel_blocks_read_top_to_bottom_without_cut_text(phone):
    btn = row(phone, "Nikita").locator(".mbtn"); btn.tap()
    bad = phone.evaluate("() => [...document.querySelectorAll('tr.mathrow .mp *')].filter(e => !e.classList.contains('par') && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').length")
    cols = phone.evaluate("() => getComputedStyle(document.querySelector('tr.mathrow .mdb')).gridTemplateColumns.split(' ').length")
    assert bad == 0 and cols == 2, "on a phone the label and value share one line and the working runs full width underneath"


def test_on_a_phone_capacity_rows_open_with_the_math_button_too(phone):
    cap_page(phone); btn = row(phone, "Sumit", "table.capx").locator(".mbtn"); btn.tap(); assert panels(phone).count() == 1
    assert phone.locator("tr.mathrow .mdb.hot").count() == 0 and phone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


# ---------------------------------------------------------------- the summary a leader reads first
def test_the_panel_opens_on_a_plain_answer_and_four_numbers_with_the_working_one_click_away(bd):
    row(bd, "Nikita").locator("td").first.click(); p = panels(bd).first
    assert p.locator(".mans").inner_text().replace("\n", " ") == "NO Nikita cannot finish at this pace: 48.9 h of work is left but only 40 h of time. That is 8.9 h too much."
    assert [t.replace("\n", " | ") for t in p.locator(".mtl").all_inner_texts()] == ["TIME AVAILABLE | 56 h | after 16 h of leave", "WORK PLANNED | 56 h | original estimate", "WORK LEFT | 48.9 h | 7.1 h already done", "TIME LEFT | 40 h | 5 working days"]
    assert p.locator(".mtl.bad").count() == 1 and p.locator("details.mwork").get_attribute("open") is None and not p.locator(".mdf").first.is_visible(), "the working is folded"
    p.locator("details.mwork summary").click(); assert p.locator(".mdf").first.is_visible(); bd.wait_for_timeout(150)
    bd.evaluate("() => renderBd()"); assert panels(bd).first.locator("details.mwork").get_attribute("open") is not None, "an unfolded working stays unfolded when the page is drawn again"


def test_everyone_and_the_capacity_page_have_the_same_kind_of_summary(bd):
    row(bd, "Everyone").locator("td").first.click()
    assert panels(bd).first.locator(".mans").inner_text().replace("\n", " ").startswith("YES The team can finish:") and "Nikita is short on their own tasks" in panels(bd).first.locator(".mans").inner_text()
    cap_page(bd, LEAVE, ["Sumit"]); p = panels(bd).first
    assert p.locator(".mans").inner_text().replace("\n", " ") == "YES Sumit has 40 h of work for 60 h of time: room for 20 h more."
    assert [t.split("\n")[0] for t in p.locator(".mtl").all_inner_texts()] == ["WORK PLANNED", "LEAVE", "TIME AVAILABLE", "TIME TO SPARE"]
    cap_page(bd, LEAVE, []); row(bd, "Sumit", "table.capx").locator("td.lvc .lvlk").click(); assert panels(bd).first.locator("details.mwork").get_attribute("open") is not None, "the Leave number opens the working at the leave block"


def test_hours_on_tickets_that_moved_on_are_part_of_logged_and_named(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.route("**/data/**", lambda r: r.abort())
    people = {"Nikita": {"E": 56.0, "logs": {"2026-12-17": 3.5, "2026-12-18": 3.6, "2026-12-03": 8.0}, "burn": {"2026-12-17": 3.5, "2026-12-18": 3.6}, "moved": {"2026-12-03": 8.0}}}
    plan, log, _ = md.load_bd(pg, md.bd_scenario("S26", people, {}, AT))
    cell = log[0][1]; assert cell.startswith("15.1") and "incl. 8 h on tickets that moved on" in cell, cell      # Logged includes them and says so
    assert plan[0][3] == "48.9", "remaining estimate is untouched: they never reduce another ticket's estimate"


def test_the_row_arrow_never_sits_on_the_name(bd):
    bd.set_viewport_size({"width": 1280, "height": 800})
    res = bd.evaluate("""() => [...document.querySelectorAll('tr.mrow')].map(r => { const td = r.querySelector('td:first-child'), b = td.querySelector('.mbtn');
        return [td.innerText.trim().slice(0, 12), Math.round(b.getBoundingClientRect().right - td.getBoundingClientRect().left), parseFloat(getComputedStyle(td).paddingLeft)]; })""")
    assert res and all(a <= pad for _, a, pad in res), res      # the arrow ends inside the cell's left padding, so the name starts after it
