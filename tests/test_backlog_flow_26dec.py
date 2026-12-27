"""The Backlog (i) and the How it works map say what the Backlog lists in three plain sentences, nothing more (Chetan, 26 Dec 2026: zero cognitive load)."""
from test_backlog import open_backlog


def test_the_backlog_info_box_is_three_plain_sentences(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); pg.hover("#v-backlog .pgtitle .ibtn"); pg.wait_for_selector("#gtip .bkp")
    t = pg.inner_text("#gtip")
    for w in ("user story", "taken out of a sprint", "sub-task", "even if that story is in no sprint", "Finished work is never listed"): assert w in t, (w, t)
    assert pg.locator("#gtip .bkp li").count() == 3 and len(t.split()) < 90, "three rows, very little text"


def test_the_info_box_fits_the_popover_and_is_readable(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); pg.hover("#v-backlog .pgtitle .ibtn"); pg.wait_for_selector("#gtip .bkp")
    r = pg.evaluate("(() => { const t = document.getElementById('gtip'), f = t.querySelector('.bkp'); return { over: t.scrollWidth - t.clientWidth, fits: f.getBoundingClientRect().right <= t.getBoundingClientRect().right + 1, small: [...f.querySelectorAll('*')].filter(e => e.children.length === 0 && parseFloat(getComputedStyle(e).fontSize) < 11 && e.textContent.trim()).length }; })()")
    assert r["over"] <= 1 and r["fits"] and r["small"] == 0, r


def test_the_same_three_rows_sit_on_how_it_works_once(page):
    page.evaluate("goTab('how')"); page.wait_for_selector("#hwbacklog"); assert page.locator("#hwbacklog .bkp li").count() == 3 and "Finished work is never listed" in page.inner_text("#hwbacklog")


def test_on_a_phone_the_info_box_opens_inside_the_screen(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock, width=390); pg.evaluate("showTip(document.querySelector('#v-backlog .pgtitle .ibtn'))"); pg.wait_for_selector("#gtip .bkp"); pg.wait_for_timeout(250)
    b = pg.evaluate("(() => { const r = document.getElementById('gtip').getBoundingClientRect(); return [r.left, r.right, innerWidth]; })()"); assert b[0] >= 0 and b[1] <= b[2], b


def test_the_backlog_page_says_what_it_lists_in_one_plain_line(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); t = pg.text_content("#bchk")
    assert "left a sprint unfinished" in t and "change log" not in t and "Board check" not in t, t
