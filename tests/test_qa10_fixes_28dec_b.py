"""28 Dec 2026, QA10 functional fixes (second batch): the Refresh card never changes width, the sprint choice keeps keyboard focus, the Filter
popovers return and release focus alike, Leave hours are checked before Save, the calendar keys cross months, no zero filler in the Burndown working,
one Burndown Excel layout, typed Retrospectives Excel cells, a leave name outside the India team never shows, a tap outside closes a phone (i)."""
import pathlib, re, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_ui_roles_25dec import go
from conftest import ROOT
from test_coverage_views import cov   # noqa: F401  (fixture)

SRC = (ROOT / "template.html").read_text()


def card(pg):
    return pg.evaluate("() => ({card: document.querySelector('.rfcard').getBoundingClientRect().width, btn: document.querySelector('#rfbtn').getBoundingClientRect().width, guide: Math.round(document.querySelector('#guidebtn').getBoundingClientRect().left)})")


def test_refresh_card_and_guide_button_do_not_move_while_refreshing(page):
    idle = card(page)
    page.evaluate("document.querySelector('#rfbtxt').textContent = 'Refreshing'"); busy = card(page)
    page.evaluate("document.querySelector('#rfbtxt').textContent = 'Refresh'"); back = card(page)
    assert idle == busy == back, (idle, busy, back)


def test_refresh_label_ghost_reserves_the_widest_word(page):
    assert page.evaluate("getComputedStyle(document.querySelector('#rfbtxt'), '::after').content") == '"Refreshing"'


def test_sprint_choice_by_enter_keeps_focus_and_selected_state(page):
    go(page, "bd"); page.focus("#ddbtn"); page.keyboard.press("Enter"); page.wait_for_selector("#ddpop:not([hidden])")
    opts = page.evaluate("[...document.querySelectorAll('#ddlist .ddopt')].map(o => o.id)")
    assert len(opts) > 1
    page.keyboard.press("ArrowDown"); page.keyboard.press("Enter"); page.wait_for_timeout(250)
    assert page.evaluate("document.activeElement.id") == "ddbtn"
    page.keyboard.press("Enter"); page.wait_for_selector("#ddpop:not([hidden])")
    sel = page.evaluate("[...document.querySelectorAll('#ddlist .ddopt[aria-selected=true]')].map(o => o.id)"); assert len(sel) == 1


def test_enter_in_the_sprint_search_with_one_match_selects_it(page):
    go(page, "bd"); page.focus("#ddbtn"); page.keyboard.press("Enter"); page.wait_for_selector("#ddpop:not([hidden])")
    name = page.evaluate("[...document.querySelectorAll('#ddlist .ddopt')].map(o => o.textContent.trim()).pop()")
    page.fill("#ddsearch", name); assert page.evaluate("document.querySelectorAll('#ddlist .ddopt').length") == 1
    page.keyboard.press("Enter"); page.wait_for_timeout(250)
    assert page.evaluate("document.querySelector('#ddlab').textContent") == name and page.evaluate("document.querySelector('#ddpop').hidden")
    assert page.evaluate("document.activeElement.id") == "ddbtn"


def test_backlog_filter_popover(page):
    filter_check(page, "backlog", "#bkfb")


@pytest.mark.parametrize("tab", ["docs", "pts", "tlog"])
def test_coverage_filter_popover(cov, tab):
    filter_check(cov, tab, "#cvfb")


def filter_check(page, tab, btn):
    go(page, tab); pop = "#bkpop" if tab == "backlog" else "#cvpop"
    page.focus(btn); page.keyboard.press("Enter"); page.wait_for_selector(pop + ":not([hidden])")
    page.keyboard.press("Escape"); page.wait_for_timeout(150)
    assert page.evaluate("(b) => document.activeElement === document.querySelector(b)", btn), "Esc: focus is not on the Filter button"
    assert page.evaluate("(p) => document.querySelector(p).hidden", pop)
    page.focus(btn); page.keyboard.press("Enter"); page.wait_for_selector(pop + ":not([hidden])"); page.focus(btn)
    page.keyboard.press("Shift+Tab"); page.wait_for_timeout(150)
    assert page.evaluate("(p) => document.querySelector(p).hidden", pop), "Shift+Tab left the popover open"


@pytest.mark.parametrize("tab,x,y", [("people", 5, 300), ("people", 385, 300), ("bd", 5, 500), ("bd", 2, 420)])
def test_phone_info_tip_closes_on_a_tap_anywhere_outside(ctx_factory, mock, tab, x, y):
    pg = ctx_factory(width=390, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    go(pg, tab); pg.wait_for_timeout(300)
    b = pg.locator(f"#v-{tab} .ibtn[data-tip]").first; b.scroll_into_view_if_needed(); b.tap(); pg.wait_for_timeout(250)
    assert pg.evaluate("!document.getElementById('gtip').hidden"), "the tip did not open"
    pg.touchscreen.tap(x, y); pg.wait_for_timeout(300)
    assert pg.evaluate("document.getElementById('gtip').hidden"), f"a tap at {x},{y} left the tip open"


def test_funnel_disc_has_a_44_px_tap_area_on_a_phone(ctx_factory, mock):
    pg = ctx_factory(width=390, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    go(pg, "bd"); pg.wait_for_selector("#sfun .fdisc", state="attached")
    r = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => { const b = g.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })")
    assert r and all(w >= 44 and h >= 44 for w, h in r), r
    ys = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => { const b = g.getBoundingClientRect(); return [b.top, b.bottom]; })")
    ys.sort(); assert all(ys[i][1] <= ys[i + 1][0] + 0.5 for i in range(len(ys) - 1)), ys     # the tap areas of two discs never overlap


def test_leave_custom_hours_that_cannot_be_saved_disable_save_with_a_reason(page):
    go(page, "leave"); page.select_option("#lvme", "Sumit")
    page.evaluate("() => { const d = [...document.querySelectorAll('#lvteam .tmcell[role=button]')].find(c => c.dataset.d > '2026-12-30') || document.querySelector('#lvteam .tmcell[role=button]'); d.click(); }")
    page.select_option("#lvmode", "custom")
    for v in ["0", "100", "-3", "2.3", ""]:
        page.fill("#lvh", v); page.wait_for_timeout(80)
        assert page.evaluate("document.querySelector('#lvsave').disabled"), v
        assert "0.5 to 8" in page.inner_text("#lvsum"), (v, page.inner_text("#lvsum"))
    page.fill("#lvh", "4"); page.wait_for_timeout(80)
    assert not page.evaluate("document.querySelector('#lvsave').disabled")
    assert re.search(r"1 working day, 4 h", page.inner_text("#lvsum")), page.inner_text("#lvsum")


def test_leave_calendar_arrow_keys_cross_a_month_boundary(page):
    go(page, "leave"); page.wait_for_selector("#lvteam .tmcell[role=button]")
    m0 = page.inner_text(".lvmonth b")
    first = page.evaluate("[...document.querySelectorAll('#lvteam .tmcell[role=button]')][0].dataset.d")
    page.focus(f'#lvteam .tmcell[data-d="{first}"]'); page.keyboard.press("ArrowLeft"); page.wait_for_timeout(200)
    m1 = page.inner_text(".lvmonth b"); assert m1 != m0
    d = page.evaluate("document.activeElement.dataset.d"); assert d and d < first and d[:7] != first[:7], (d, first)
    page.keyboard.press("ArrowRight"); page.wait_for_timeout(200); assert page.inner_text(".lvmonth b") == m0 and page.evaluate("document.activeElement.dataset.d") == first


def test_leave_name_outside_the_team_never_shows(ctx_factory, mock):
    import json
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("setLeave({_all: [{name: 'Zed', date: '2026-12-30', hours: 8}, {name: 'Sumit', date: '2026-12-30', hours: 4}]})")
    go(pg, "leave"); pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.evaluate("document.querySelector('#lvteam .tmcell[data-d=\"2026-12-30\"]').click()"); pg.wait_for_timeout(200)
    txt = pg.inner_text("#v-leave") + pg.evaluate("(document.querySelector('.lvtip') || {innerText: ''}).innerText"); assert "Zed" not in txt and "Sumit" in txt, txt[-400:]
    assert pg.evaluate("document.querySelectorAll('#v-leave .tmcell.has').length") == 1


def test_burndown_working_prints_no_zero_leave_term():
    assert "r.leaveH > .05 ? [(() => { const s = mdSub(CAP, r.leaveH)" in SRC


def test_burndown_excel_always_keeps_the_note_columns_and_retro_excel_is_typed():
    assert "xlMerge([xlTable(lp)], null, /^Logged note$/)" in SRC
    assert "'Size (KB)'" in SRC and "rtXlDate(xlTxt(r.cells[2]))" in SRC
