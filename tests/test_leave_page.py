"""Leave page: a calendar to update your own leave and a list of who is away. It has no sprint in it. Sprint capacity is checked on the Capacity and Burndown pages."""
import pytest
from test_burndown_math import load, cells, num

pytestmark = pytest.mark.math


def open_leave(ctx_factory, mock, name="leave", width=1440):
    pg, M, info = load(ctx_factory, mock, name, width=width); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvwho"); return pg, M, info


def rows(pg, sel): return pg.evaluate("s => [...document.querySelectorAll(s + ' tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))", sel)


def test_leave_tab_sits_after_burndown_and_the_page_has_no_sprint_in_it(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    assert [t.strip() for t in pg.locator("#tabs .tab").all_inner_texts()] == ["Map", "People", "Capacity", "Burndown", "Leave", "Pull log", "How it works"]
    assert pg.locator("h2.pgtitle").inner_text() == "Leave" and not pg.locator("#fsprint").is_visible(), "leave is for the calendar, so there is no sprint choice"
    assert pg.locator("#lvedit").count() == 1 and pg.locator("#lvlist").count() == 1 and pg.locator("#lvcap, #lvtable").count() == 0


def test_the_list_follows_the_calendar_month_and_the_person_filter(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)        # Sprint 24 leave: Aditi, Sumit in November 2026
    assert "Leave in November 2026" in pg.locator("#lvlist h3").inner_text()
    all_rows = rows(pg, "#lvlist"); assert len(all_rows) == 5 and {r[0] for r in all_rows} == {"Aditi", "Sumit"}
    assert [r[1] for r in all_rows] == sorted([r[1] for r in all_rows], key=lambda d: int(d.split()[1])), "listed by date"
    pg.select_option("#lvwho", "Sumit"); assert {r[0] for r in rows(pg, "#lvlist")} == {"Sumit"} and len(rows(pg, "#lvlist")) == 2
    assert pg.locator("#lvlist .stat b").all_inner_texts()[:2] == ["2", "1"]
    pg.select_option("#lvwho", "Nikita"); assert "No leave in November 2026" in pg.locator("#lvlist").inner_text()
    pg.select_option("#lvwho", "Team"); pg.click('[data-lvm="1"]'); assert "No leave in December 2026" in pg.locator("#lvlist").inner_text()
    assert pg.locator("#lvlist .stat b").all_inner_texts() == ["0", "0", "0 h"]


def test_list_columns_and_lengths(ctx_factory, mock):
    pg, M, info = open_leave(ctx_factory, mock)
    assert [x.upper() for x in pg.locator("#lvlist thead th").all_inner_texts()] == ["PERSON", "DATE", "LENGTH", "HOURS"]
    assert {r[2] for r in rows(pg, "#lvlist")} <= {"Full day", "Part day"} and ["Sumit", "Thu 12 Nov", "Part day", "4 h"] in rows(pg, "#lvlist")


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
    assert pg.evaluate("[...document.querySelectorAll('#lvlist tbody td')].every(td => td.getBoundingClientRect().right <= innerWidth + 1)")
