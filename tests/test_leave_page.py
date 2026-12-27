"""Leave page: a calendar to update your own leave and a list of who is away. It has no sprint in it. Sprint capacity is checked on the Capacity and Burndown pages."""
import pytest
from test_burndown_math import load, cells, num

pytestmark = pytest.mark.math


def open_leave(ctx_factory, mock, name="leave", width=1440):
    pg, M, info = load(ctx_factory, mock, name, width=width); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvwho"); return pg, M, info


def rows(pg, sel): return pg.evaluate("s => [...document.querySelectorAll(s + ' tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))", sel)


def test_leave_tab_sits_after_burndown_and_the_page_has_no_sprint_in_it(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    assert [t.strip() for t in pg.locator("#tabs .tab:not(#tabmore)").all_inner_texts()] == ["Map", "Scrum", "Backlog", "Capacity", "Burndown", "Time logging", "Leave", "Technical documents", "Story points", "Retrospectives", "Pull log", "How it works"]
    assert pg.locator("#v-leave h2.pgtitle").inner_text() == "Leave" and not pg.locator("#fsprint").is_visible(), "leave is for the calendar, so there is no sprint choice"
    assert pg.locator("#lvedit").count() == 1 and pg.locator("#lvlist").count() == 1 and pg.locator("#lvcap, #lvtable").count() == 0


def test_the_list_groups_consecutive_days_into_periods_and_follows_month_and_person(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)        # Sprint 24 leave in the fixture: Aditi 11, 12, 13 Nov (8 h each), Sumit 12 Nov (4 h) and 13 Nov (6 h)
    assert "Leave in November 2026" in pg.locator("#lvlist h3").inner_text()
    r = rows(pg, "#lvlist")
    assert r == [["Aditi", "Wed 11 Nov – Fri 13 Nov", "3", "24 h Full days"], ["Sumit", "Thu 12 Nov", "1", "4 h 4 h a day"], ["Sumit", "Fri 13 Nov", "1", "6 h 6 h a day"]], r
    assert pg.locator("#lvlist .stat b").all_inner_texts() == ["5", "2", "34 h"], "5 leave days, 2 people, 34 hours"
    pg.select_option("#lvwho", "Sumit"); assert {x[0] for x in rows(pg, "#lvlist")} == {"Sumit"} and pg.locator("#lvlist .stat b").all_inner_texts()[:2] == ["2", "1"]
    pg.select_option("#lvwho", "Nikita"); assert "No leave in November 2026" in pg.locator("#lvlist").inner_text()
    pg.select_option("#lvwho", "Team"); pg.click('#lvteam [data-lvm="1"]'); assert "No leave in December 2026" in pg.locator("#lvlist").inner_text()
    assert pg.locator("#lvlist .stat b").all_inner_texts() == ["0", "0", "0 h"]


def test_a_period_runs_across_a_weekend_but_stops_at_a_change_of_hours_or_a_gap(ctx_factory, mock):
    pg = ctx_factory(); import json as _j
    leave = [{"name": "Sumit", "date": d, "hours": h} for d, h in [("2026-12-17", 8), ("2026-12-18", 8), ("2026-12-21", 8), ("2026-12-22", 8), ("2026-12-23", 3), ("2026-12-28", 8), ("2026-12-30", 8)]]
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=_j.dumps({"_all": leave}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvlist"); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    assert rows(pg, "#lvlist") == [["Sumit", "Thu 17 Dec – Tue 22 Dec", "4", "32 h Full days"], ["Sumit", "Wed 23 Dec", "1", "3 h 3 h a day"], ["Sumit", "Mon 28 Dec", "1", "8 h Full days"], ["Sumit", "Wed 30 Dec", "1", "8 h Full days"]]


def test_fifty_leave_days_stay_a_short_list_and_a_grid_that_fits(ctx_factory, mock):
    import json as _j, datetime as _d, random
    random.seed(3); allx = []
    for i, n in enumerate(["Abhishek", "Aditi", "Nikita", "Rushikesh", "Sumit"]):
        d, c = _d.date(2026, 12, 1) + _d.timedelta(days=i), 0
        while c < 10 and d.month == 12:
            if d.weekday() < 5 and random.random() < .75: allx.append({"name": n, "date": d.isoformat(), "hours": 8 if random.random() > .2 else 3}); c += 1
            d += _d.timedelta(days=1)
    assert len(allx) == 50
    pg = ctx_factory(); pg.route("**/data/leave.json*", lambda r: r.fulfill(body=_j.dumps({"_all": allx}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvlist"); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    assert pg.locator("#lvlist .stat b").all_inner_texts()[0] == "50" and len(rows(pg, "#lvlist")) < 50
    assert pg.evaluate("(() => { const s = document.querySelector('.lvscroll'); return getComputedStyle(s).overflowY === 'auto' && s.getBoundingClientRect().height <= 381; })()"), "the list scrolls inside its own box"
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def test_team_calendar_shows_each_person_on_each_day(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    t = pg.locator("#lvteam"); assert t.locator("h3").inner_text() == "Team calendar" and t.locator(".lvmonth b").inner_text() == "November 2026"
    cell = lambda d: t.locator(f'.tmcell[data-d="2026-11-{d:02d}"]')
    chips = lambda d: [x for x in ("Aditi", "Sumit") if x in (cell(d).get_attribute("aria-label") or "")]      # 28 Dec 2026: a cell holds dots only, the names are in its label and popover
    dots = lambda d: [cell(d).locator(".tmdot").count(), cell(d).locator(".tmdot.part").count()]
    assert chips(11) == ["Aditi"] and chips(12) == ["Aditi", "Sumit"] and chips(13) == ["Aditi", "Sumit"] and chips(10) == [], "Aditi 11 to 13 Nov, Sumit part days 12 and 13 Nov"
    assert dots(11) == [1, 0] and dots(12) == [2, 1] and dots(13) == [2, 1] and dots(10) == [0, 0] and "Aditi" not in cell(12).inner_text()
    assert "we" in cell(14).get_attribute("class").split() and "we" in cell(15).get_attribute("class").split()
    assert "Sumit 4 h" in cell(12).get_attribute("aria-label") and cell(12).get_attribute("title") is None
    cell(12).scroll_into_view_if_needed(); pg.wait_for_timeout(150); cell(12).hover(); assert "Sumit" in pg.locator("#lvtip").inner_text() and "4 h" in pg.locator("#lvtip").inner_text()
    pg.select_option("#lvwho", "Sumit"); assert chips(11) == [] and chips(12) == ["Sumit"] and dots(12) == [1, 1]


def test_team_calendar_cells_are_all_the_same_size_including_today(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    w = pg.evaluate("[...document.querySelectorAll('#lvteam .tmcell')].map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.width * 10) / 10, Math.round(b.height * 10) / 10]; })")
    assert len(w) == 42 and max(x[0] for x in w) - min(x[0] for x in w) <= .2 and max(x[1] for x in w) - min(x[1] for x in w) <= .2, w


def test_team_calendar_on_a_phone_is_a_month_of_44px_cells_with_no_sideways_scroll(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert pg.locator("#lvteam").is_visible() and pg.locator("#lvlist").is_visible() and not pg.locator("#lvfs").is_visible()
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth") and pg.locator("#lvteam .tmcell").first.bounding_box()["height"] >= 44


def test_the_burndown_page_still_applies_leave_to_the_sprint(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Sumit"); pg.wait_for_selector("#tlog")
    assert num(cells(pg, "#tlog")[0][5]) == 10
    pg.evaluate("goTab('cap')"); pg.wait_for_selector("#v-cap table.capx"); r = pg.evaluate("[...document.querySelectorAll('#v-cap table.capx tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim())).find(r => r[0] === 'Sumit')")
    assert r[2] == "10" and r[3] == "54", r      # the Capacity table shows the same leave and capacity


def test_burndown_leave_card_is_two_formatted_tables_and_a_button(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "leave"); pg.evaluate("goTab('cap')"); pg.wait_for_selector("#leavep")
    b = pg.locator("#leavep .cardhead button[data-gotab='leave']"); assert b.count() == 1 and b.inner_text() == "Open Leave page" and pg.locator("#leavep a").count() == 0, "a button, never a link"
    assert pg.locator("#leavecap").count() == 0, "27 Dec: no copy of the Capacity table inside the leave card"
    b.click(); pg.wait_for_selector("#lvwho"); assert pg.locator('[data-tab="leave"]').get_attribute("aria-selected") == "true"


def test_leave_page_on_a_phone_is_cards_without_sideways_scroll(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert pg.evaluate("[...document.querySelectorAll('#lvlist tbody td')].every(td => td.getBoundingClientRect().right <= innerWidth + 1)") and pg.locator("#lvlist tbody tr").count() == 3


# ---------------- team calendar: roomier, with a full screen ----------------
def test_team_calendar_has_its_own_month_buttons_and_full_screen_button(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); t = pg.locator("#lvteam")
    assert t.locator(".tmcell").first.bounding_box()["height"] >= 70
    assert t.locator("#lvfs").inner_text().strip() == "Full screen" and t.locator("#lvfs svg").count() == 1 and t.locator("[data-lvm]").count() == 2 and not t.locator("#lvwho2").is_visible(), "the person filter inside the panel only shows in full screen"
    pg.click('#lvteam [data-lvm="1"]'); assert t.locator(".lvmonth b").inner_text() == "December 2026", "the month moves"


def test_full_screen_fills_the_window_has_bigger_cells_and_a_working_filter_and_month_buttons(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); small = pg.locator("#lvteam .tmcell").first.bounding_box()["height"]
    pg.click("#lvfs"); pg.wait_for_timeout(150); t = pg.locator("#lvteam"); b = t.bounding_box()
    assert "lvfull" in t.get_attribute("class") and b["x"] == 0 and b["y"] == 0 and b["width"] >= 1439 and b["height"] >= 899, b
    assert pg.locator("#lvfs").inner_text().strip() == "Exit full screen" and pg.locator("#lvfs").get_attribute("aria-pressed") == "true" and pg.evaluate("document.body.classList.contains('lvs') && getComputedStyle(document.body).overflow === 'hidden'")
    big = pg.locator("#lvteam .tmcell").first.bounding_box()["height"]; assert big >= small + 5 and big >= 90, (small, big)
    assert t.locator("#lvwho2").is_visible()
    pg.select_option("#lvwho2", "Sumit"); assert "lvfull" in pg.locator("#lvteam").get_attribute("class") and pg.locator("#lvteam .tmcell[aria-label*=Aditi]").count() == 0 and pg.locator("#lvteam .tmcell[aria-label*=Sumit]").count() >= 2, "the filter works and stays in full screen"
    pg.click('#lvteam [data-lvm="1"]'); assert pg.locator("#lvteam .lvmonth b").inner_text() == "December 2026" and "lvfull" in pg.locator("#lvteam").get_attribute("class")
    pg.click("#lvfs"); assert "lvfull" not in pg.locator("#lvteam").get_attribute("class") and pg.evaluate("!document.body.classList.contains('lvs')") and pg.locator("#lvfs").inner_text().strip() == "Full screen"


def test_escape_closes_the_full_screen_and_leaving_the_page_releases_the_scroll_lock(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); pg.click("#lvfs"); pg.wait_for_timeout(100); pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    assert "lvfull" not in pg.locator("#lvteam").get_attribute("class") and pg.evaluate("!document.body.classList.contains('lvs')")
    pg.click("#lvfs"); pg.evaluate("tab = 'cap'; show()"); assert pg.evaluate("!document.body.classList.contains('lvs')") and pg.evaluate("getComputedStyle(document.body).overflow") != "hidden", "the other pages scroll again"
    pg.evaluate("tab = 'leave'; show()"); assert "lvfull" in pg.locator("#lvteam").get_attribute("class"), "coming back it is still open until it is closed"; pg.keyboard.press("Escape")


def test_full_screen_shows_the_leave_and_the_weekend_cells_and_no_legend(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); pg.click("#lvfs"); t = pg.locator("#lvteam")
    assert t.locator(".tmcell.has").count() == 3 and t.locator(".tmcell.we").count() >= 8
    assert t.locator(".lvleg").count() == 0 and "Scroll sideways" not in t.inner_text()
    pg.keyboard.press("Escape")


def test_full_screen_does_not_exist_on_a_phone(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert not pg.locator("#lvfs").is_visible() and pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    pg.evaluate("lvFull = true; renderLeave()"); assert not pg.locator("#lvteam").is_visible() and pg.evaluate("getComputedStyle(document.body).overflow") != "hidden", "never trapped without a way out"


def test_team_calendar_buttons_share_one_height_and_line(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    r = pg.evaluate("[...document.querySelectorAll('#lvteam .lvmonth button, #lvfs')].map(e => { const b = e.getBoundingClientRect(); return [b.height, b.top, getComputedStyle(e).borderRadius] })")
    assert len(r) == 3 and len({round(x[0]) for x in r}) == 1 and len({round(x[1]) for x in r}) == 1 and len({x[2] for x in r}) == 1, r
