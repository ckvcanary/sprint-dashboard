"""27 Dec 2026 package B (Chetan: Backlog 'fixed bone structure'): one meta line (epic, moved out) on every story row, no status chip after any title,
task status in its own column, reason only in the opened properties with one action column, the Show filter wording, search capped at 420 px, errors as toasts."""
import pathlib, shutil, sys, tempfile
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver
from conftest import ROOT
from test_qa6_r_27dec import FAKE, HTML

pytestmark = pytest.mark.guard


@pytest.fixture(scope="module")
def pg(browser):
    s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pr)
    (s / "index.html").write_text(HTML); m = mockserver.Mock(s, pr); m.reset()
    c = browser.new_context(viewport={"width": 1440, "height": 900})
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d')")
    p = c.new_page(); p.set_default_timeout(12000)
    p.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); p.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    p.goto(m.url + "/index.html"); p.wait_for_function("D.stories.length > 0")
    p.click("[data-tab=backlog]"); p.evaluate(FAKE)
    yield p
    c.close(); m.srv.shutdown()


def test_b1_every_story_row_has_the_same_two_slots_and_no_reason_or_status(pg):
    n = pg.evaluate("document.querySelectorAll('#v-backlog tr.bkrow').length"); assert n >= 3
    bad = pg.evaluate("""[...document.querySelectorAll('#v-backlog tr.bkrow')].filter(r => { const m = r.querySelector('.bkm1'); return !m || m.children.length !== 2 || !m.children[0].classList.contains('bkep') || !m.children[1].classList.contains('bkmo') || r.querySelector('.bkt .bst') || r.querySelector('.bkwhy'); }).map(r => r.dataset.bkr)""")
    assert not bad, bad
    assert pg.evaluate("[...document.querySelectorAll('#v-backlog .bkm1 .bkep.none')].every(e => e.textContent === 'No epic')")


def test_b2_task_rows_carry_status_in_their_own_column_not_after_the_title(pg):
    pg.evaluate("document.querySelectorAll('#v-backlog .bkopen')[0].click()"); pg.wait_for_selector("#v-backlog tr.bktask")
    r = pg.evaluate("""[...document.querySelectorAll('#v-backlog tr.bktask')].map(t => [!!t.querySelector('td.bkt .bst'), !!t.querySelector('td[data-l=Status] .bst')])""")
    assert r and all(not a and b for a, b in r)


def test_b3_properties_have_one_action_column_and_no_why_it_left(pg):
    t = pg.inner_text("tr.bkmeta")
    assert "Why it left" not in t and "Taken out on" not in t and "Epic" in t and "Moved out" in t and "Open details" in t
    xs = pg.evaluate("""[...document.querySelectorAll('tr.bkmeta .bkact .btn')].map(b => Math.round(b.getBoundingClientRect().right))""")
    assert len(xs) == 2 and len(set(xs)) == 1, xs      # Open details and Add reason share one right edge


def test_b4_filter_wording_and_search_width(pg):
    assert pg.evaluate("document.querySelector('label[for=bkwhat], #bkwhat').closest('label').innerText.startsWith('Show')") or "Show" in pg.inner_text("#bkpop")
    assert "What moved" not in pg.inner_text("#bkpop") + pg.inner_text("#bkchips")
    assert pg.evaluate("document.querySelector('#v-backlog .bksearch').getBoundingClientRect().width") <= 421


def test_b5_reason_errors_are_toasts_only(pg):
    pg.evaluate("document.querySelector('[data-bkedit]').click()")
    pg.click("[data-bkedsave]"); assert "Choose your name" in pg.locator("#toasts").inner_text() and pg.locator("#bkednote").count() == 0
    assert "Why it left" not in pg.inner_text("#v-backlog")
