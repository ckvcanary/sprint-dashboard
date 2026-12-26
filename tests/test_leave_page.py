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
    pg.select_option("#lvwho", "Team"); pg.click('#lvedit [data-lvm="1"]'); assert "No leave in December 2026" in pg.locator("#lvlist").inner_text()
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
    t = pg.locator("#lvteam"); assert "Team calendar · November 2026" in t.locator("h3").inner_text()
    assert [x.strip() for x in t.locator(".tmr:not(.tmh) .tmn").all_inner_texts()] == ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]
    cell = lambda n, d: t.locator(f".tmr:has(.tmn:text-is('{n}')) .tmc").nth(d - 1)
    cls = lambda n, d: cell(n, d).get_attribute("class").split()
    assert all("on" in cls("Aditi", d) for d in (11, 12, 13)) and "on" not in cls("Aditi", 10)
    assert "part" in cls("Sumit", 12) and "part" in cls("Sumit", 13) and "on" not in cls("Sumit", 12)
    assert "we" in cls("Aditi", 14) and "we" in cls("Aditi", 15) and "aria-label" in cell("Aditi", 11).evaluate("e => Object.fromEntries([...e.attributes].map(a => [a.name, 1]))") and cell("Aditi", 11).get_attribute("title") is None
    assert "Sumit, Thu 12 Nov: 4 h" in cell("Sumit", 12).get_attribute("aria-label")
    cell("Sumit", 12).scroll_into_view_if_needed(); pg.wait_for_timeout(150); cell("Sumit", 12).hover(); assert "Sumit" in pg.locator("#lvtip").inner_text() and "4 h" in pg.locator("#lvtip").inner_text()
    pg.select_option("#lvwho", "Sumit"); assert [x.strip() for x in t.locator(".tmr:not(.tmh) .tmn").all_inner_texts()] == ["Sumit"]
    on = lambda: pg.evaluate("[...document.querySelectorAll('#lvteam .tmc.on, #lvteam .tmc.part')].map(e => getComputedStyle(e).backgroundImage + getComputedStyle(e).backgroundColor)")
    assert all("rgb" in x for x in on())


def test_team_calendar_columns_are_all_the_same_width_including_today(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    w = pg.evaluate("[...document.querySelectorAll('#lvteam .tmr.tmh .tmd')].map(e => Math.round(e.getBoundingClientRect().width * 10) / 10)")
    assert len(w) == 30 and max(w) - min(w) <= .2, w


def test_team_calendar_is_hidden_on_a_phone_where_the_list_becomes_cards(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert not pg.locator("#lvteam").is_visible() and pg.locator("#lvlist").is_visible()


def test_the_burndown_page_still_applies_leave_to_the_sprint(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Sumit"); pg.wait_for_selector("#tlog")
    assert num(cells(pg, "#tlog")[0][5]) == 10
    assert rows(pg, "#leavecap")[0] == ["Sumit", "64", "2", "10", "54"]


def test_burndown_leave_card_is_two_formatted_tables_and_a_button(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "leave"); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#leavep")
    b = pg.locator("#leavep .cardhead button[data-gotab='leave']"); assert b.count() == 1 and b.inner_text() == "Open Leave page" and pg.locator("#leavep a").count() == 0, "a button, never a link"
    assert [x.upper() for x in pg.locator("#leavecap thead th").all_inner_texts()] == ["PERSON", "CAPACITY (H)", "DAYS WITH LEAVE", "LEAVE (H)", "CAPACITY AFTER LEAVE (H)"]
    assert sorted(rows(pg, "#leavecap")) == [["Aditi", "64", "3", "24", "40"], ["Sumit", "64", "2", "10", "54"]]
    b.click(); pg.wait_for_selector("#lvwho"); assert pg.locator('[data-tab="leave"]').get_attribute("aria-selected") == "true"


def test_leave_page_on_a_phone_is_cards_without_sideways_scroll(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert pg.evaluate("[...document.querySelectorAll('#lvlist tbody td')].every(td => td.getBoundingClientRect().right <= innerWidth + 1)") and pg.locator("#lvlist tbody tr").count() == 3


# ---------------- team calendar: roomier, with a full screen ----------------
def test_team_calendar_is_roomier_than_before_and_has_its_own_month_buttons_and_full_screen_button(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); t = pg.locator("#lvteam")
    assert t.locator(".tmc").first.bounding_box()["height"] >= 33 and pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#lvteam .tmn')).fontSize)") >= 14
    assert t.locator("#lvfs").inner_text().strip() == "Full screen" and t.locator("#lvfs svg").count() == 1 and t.locator("[data-lvm]").count() == 2 and not t.locator("#lvwho2").is_visible(), "the person filter inside the panel only shows in full screen"
    pg.click('#lvteam [data-lvm="1"]'); assert "December 2026" in t.locator("h3").inner_text() and pg.locator("#lvmt").inner_text() == "December 2026", "both calendars move together"


def test_full_screen_fills_the_window_has_bigger_cells_and_a_working_filter_and_month_buttons(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); small = pg.locator("#lvteam .tmc").first.bounding_box()["height"]
    pg.click("#lvfs"); pg.wait_for_timeout(150); t = pg.locator("#lvteam"); b = t.bounding_box()
    assert "lvfull" in t.get_attribute("class") and b["x"] == 0 and b["y"] == 0 and b["width"] >= 1439 and b["height"] >= 899, b
    assert pg.locator("#lvfs").inner_text().strip() == "Exit full screen" and pg.locator("#lvfs").get_attribute("aria-pressed") == "true" and pg.evaluate("document.body.classList.contains('lvs') && getComputedStyle(document.body).overflow === 'hidden'")
    big = pg.locator("#lvteam .tmc").first.bounding_box()["height"]; assert big >= small + 5 and big >= 40, (small, big)
    assert t.locator("#lvwho2").is_visible() and pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#lvteam .tmn')).fontSize)") >= 16
    widths = pg.evaluate("[...document.querySelectorAll('#lvteam .tmr.tmh .tmd')].map(e => Math.round(e.getBoundingClientRect().width * 10) / 10)"); assert max(widths) - min(widths) <= .2 and sum(widths) > 950, "the grid uses the whole width"
    pg.select_option("#lvwho2", "Sumit"); assert "lvfull" in pg.locator("#lvteam").get_attribute("class") and [x.strip() for x in pg.locator("#lvteam .tmr:not(.tmh) .tmn").all_inner_texts()] == ["Sumit"], "the filter works and stays in full screen"
    pg.click('#lvteam [data-lvm="1"]'); assert "December 2026" in pg.locator("#lvteam h3").inner_text() and "lvfull" in pg.locator("#lvteam").get_attribute("class")
    pg.click("#lvfs"); assert "lvfull" not in pg.locator("#lvteam").get_attribute("class") and pg.evaluate("!document.body.classList.contains('lvs')") and pg.locator("#lvfs").inner_text().strip() == "Full screen"


def test_escape_closes_the_full_screen_and_leaving_the_page_releases_the_scroll_lock(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); pg.click("#lvfs"); pg.wait_for_timeout(100); pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    assert "lvfull" not in pg.locator("#lvteam").get_attribute("class") and pg.evaluate("!document.body.classList.contains('lvs')")
    pg.click("#lvfs"); pg.evaluate("tab = 'cap'; show()"); assert pg.evaluate("!document.body.classList.contains('lvs')") and pg.evaluate("getComputedStyle(document.body).overflow") != "hidden", "the other pages scroll again"
    pg.evaluate("tab = 'leave'; show()"); assert "lvfull" in pg.locator("#lvteam").get_attribute("class"), "coming back it is still open until it is closed"; pg.keyboard.press("Escape")


def test_full_screen_shows_the_leave_and_the_weekend_and_today_colours(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock); pg.click("#lvfs"); t = pg.locator("#lvteam")
    assert t.locator(".tmc.on").count() >= 3 and t.locator(".tmc.part").count() >= 2 and t.locator(".tmc.we").count() >= 8
    assert [x.strip() for x in t.locator(".lvleg span:has(i)").all_inner_texts()] == ["Full day", "Part day", "Weekend", "Today"] and "Scroll sideways for every day" in t.locator(".lvleg").inner_text() and t.locator(".lvleg").is_visible()
    pg.keyboard.press("Escape")


def test_full_screen_does_not_exist_on_a_phone(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock, width=390)
    assert not pg.locator("#lvteam").is_visible() and pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    pg.evaluate("lvFull = true; renderLeave()"); assert not pg.locator("#lvteam").is_visible() and pg.evaluate("getComputedStyle(document.body).overflow") != "hidden", "never trapped without a way out"


def test_team_calendar_buttons_share_one_height_and_line(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    r = pg.evaluate("[...document.querySelectorAll('#lvteam .lvmonth button, #lvfs')].map(e => { const b = e.getBoundingClientRect(); return [b.height, b.top, getComputedStyle(e).borderRadius] })")
    assert len(r) == 3 and len({round(x[0]) for x in r}) == 1 and len({round(x[1]) for x in r}) == 1 and len({x[2] for x in r}) == 1, r
