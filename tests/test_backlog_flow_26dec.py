"""The Backlog (i) and the How it works map are a picture, not a list of rules (Chetan, 26 Dec 2026)."""
from test_backlog import open_backlog


def test_the_backlog_info_box_is_a_flowchart_with_two_lanes_and_arrows(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); pg.hover("#v-backlog .pgtitle .ibtn"); pg.wait_for_selector("#gtip .bkfl")
    t = pg.inner_text("#gtip").replace("A USER STORY", "A user story").replace("A SUB-TASK", "A sub-task")
    for w in ("A user story", "A sub-task", "Taken out of it, unfinished", "Still has open work?", "Listed here, with the sprint it left", "Moved under a story that has no sprint", "Read at every pull", "Never compared with an earlier pull", "Already in a sprint"): assert w in t, w
    assert pg.locator("#gtip .bkar svg").count() >= 5, "every step is joined by an arrow with a head"
    assert len(t.split()) < 130, "pictures first: very little text"


def test_the_flowchart_fits_the_popover_with_no_sideways_scroll_and_is_readable(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); pg.hover("#v-backlog .pgtitle .ibtn"); pg.wait_for_selector("#gtip .bkfl")
    r = pg.evaluate("(() => { const t = document.getElementById('gtip'), f = t.querySelector('.bkfl'); return { over: t.scrollWidth - t.clientWidth, fits: f.getBoundingClientRect().right <= t.getBoundingClientRect().right + 1, small: [...f.querySelectorAll('.bknd, .bkchips span')].filter(e => parseFloat(getComputedStyle(e).fontSize) < 12).length }; })()")
    assert r["over"] <= 1 and r["fits"] and r["small"] == 0, r


def test_the_same_map_sits_on_how_it_works_once(page):
    page.evaluate("goTab('how')"); page.wait_for_selector("#hwbacklog"); assert page.locator("#hwbacklog .bkfl").count() == 1 and "Taken out of it, unfinished" in page.inner_text("#hwbacklog")


def test_on_a_phone_the_flowchart_opens_inside_the_screen(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock, width=390); pg.evaluate("showTip(document.querySelector('#v-backlog .pgtitle .ibtn'))"); pg.wait_for_selector("#gtip .bkfl"); pg.wait_for_timeout(250)
    b = pg.evaluate("(() => { const r = document.getElementById('gtip').getBoundingClientRect(); return [r.left, r.right, innerWidth]; })()"); assert b[0] >= 0 and b[1] <= b[2], b
