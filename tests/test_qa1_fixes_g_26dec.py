"""QA round 1, fixer G (26 Dec 2026): guards for F1 (epic-less Map story cards click), F2 (Backlog task rows open a panel), F4 (reason editor shows the chosen name),
F5/F6 (Escape and an outside tap close the Filter popover and the pinned day tip, on a laptop and a phone)."""
import pytest
from test_backlog import open_backlog
from test_coverage_views import cov_for, go

pytestmark = pytest.mark.guard


def test_f1_a_map_story_card_without_an_epic_opens_the_panel(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    card = pg.locator('#map .card[data-s="PROD-9103"]'); assert card.count() == 1, "the fixture holds one story with no epic"
    card.click(); pg.locator("#drawer.on").wait_for(); assert "PROD-9103" in pg.locator("#drawer").inner_text()


@pytest.mark.parametrize("width,touch", [(1440, False), (390, True)])
def test_f2_backlog_task_rows_open_their_own_panel(ctx_factory, mock, width, touch):
    pg = open_backlog(ctx_factory, mock, width=width)
    pg.click('[data-bko="PROD-8001"]'); row = pg.locator('tr.bktask[data-bkt="PROD-8001-1"]'); assert row.count() == 1
    assert row.evaluate("e => getComputedStyle(e).cursor") == "pointer" and row.get_attribute("tabindex") == "0"
    row.locator("td").nth(1).click(); pg.locator("#drawer.on").wait_for()
    t = pg.locator("#drawer").inner_text(); assert "PROD-8001-1" in t and "Task 1" in t and "PROD-8001" in t
    pg.keyboard.press("Escape"); pg.wait_for_function("!document.querySelector('#drawer.on')")
    if width == 1440:      # the keyboard opens it too
        pg.click('[data-bko="PROD-8001"]') if pg.locator('tr.bktask').count() == 0 else None
        pg.locator('tr.bktask[data-bkt="PROD-8001-2"]').focus(); pg.keyboard.press("Enter"); pg.locator("#drawer.on").wait_for(); assert "PROD-8001-2" in pg.locator("#drawer").inner_text()


def test_f4_the_reason_editor_shows_the_chosen_name(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    pg.click('[data-bko="PROD-8001"]'); pg.click('[data-bkedit="PROD-8001"]'); pg.wait_for_selector("#bkedwho")
    pg.select_option("#bkedwho", ""); assert pg.locator("#bkas").inner_text() == "No name chosen yet"
    pg.select_option("#bkedwho", "Sumit"); assert pg.locator("#bkas").inner_text() == "Saved as Sumit"


@pytest.mark.parametrize("width,touch", [(1440, False), (390, True)])
@pytest.mark.parametrize("page", ["docs", "pts", "tlog"])
def test_f5_escape_and_an_outside_tap_close_the_filter(ctx_factory, mock, width, touch, page):
    pg = ctx_factory(width=width, touch=touch); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_function("D.stories.length > 0")      # on a phone the Map is a list, so there are no visible #map cards
    c, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", c); go(pg, page)
    opened = lambda: pg.evaluate("!document.getElementById('cvpop').hidden")
    pg.click("#cvfb"); assert opened(); pg.keyboard.press("Escape"); assert not opened(), "Escape closes it with the focus anywhere"
    pg.click("#cvfb"); assert opened(); pg.evaluate("document.activeElement && document.activeElement.blur()"); pg.keyboard.press("Escape"); assert not opened()
    pg.click("#cvfb"); assert opened()
    w = pg.evaluate("innerWidth"); pg.mouse.click(w - 3, 160) if not touch else pg.touchscreen.tap(w - 3, 160); pg.wait_for_timeout(150); assert not opened(), "a tap at the right edge, outside the sheet"


def test_f6_escape_lets_go_of_a_pinned_day(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#dayd", state="attached"); pg.wait_for_timeout(600)      # the day tip belongs to the Per person chart
    pg.evaluate("pinK(1)"); assert pg.evaluate("bdDay") == 1
    pg.keyboard.press("Escape"); assert pg.evaluate("bdDay") is None
