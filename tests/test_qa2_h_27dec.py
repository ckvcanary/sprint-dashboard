"""QA round 2, fix wave H (27 Dec 2026): guards for QA2-01 (Capacity labels never touch), QA2-02 (Last refreshed date never wraps), QA2-03 (card title left),
QA2-04 (Team calendar day columns on a tablet), QA2-05 (44 px segments and Pull log link on a phone), the full "SPRINT END" band label and the Scrum tag alignment.
Runs on the page built over a copy of the real data/ files (test_ui_roles_25dec.rsite)."""
import pathlib, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
from test_ui_roles_25dec import rsite, ropen      # noqa: F401
from test_qa1_visual_26dec import go

pytestmark = pytest.mark.guard
TEMPLATE = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 360])
def test_qa2_01_capacity_value_labels_never_touch(browser, rsite, width, scheme):
    c, pg = ropen(browser, rsite, width, scheme); go(pg, "cap"); pg.wait_for_timeout(400)
    boxes = pg.evaluate("""() => [...document.querySelectorAll('#v-cap svg.chart text')].filter(t => /^[0-9.]+$/.test(t.textContent) && t.getAttribute('font-weight') === '600' && t.getAttribute('text-anchor') === 'middle').map(t => { const r = t.getBoundingClientRect(); return [t.textContent, r.left, r.top, r.right, r.bottom]; })""")
    c.close(); assert len(boxes) >= 6; bad = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if not (a[3] <= b[1] + .5 or b[3] <= a[1] + .5 or a[4] <= b[2] + .5 or b[4] <= a[2] + .5): bad.append((a[0], b[0]))
    assert not bad, bad


@pytest.mark.parametrize("width", [1024, 768])
def test_qa2_02_the_last_refreshed_date_stays_on_one_line(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); pg.wait_for_selector("#rfval"); pg.wait_for_timeout(300)
    r = pg.evaluate("""() => { const e = document.getElementById('rfval'), h = parseFloat(getComputedStyle(e).lineHeight); return [e.getBoundingClientRect().height, h, e.scrollWidth, e.clientWidth, getComputedStyle(e).whiteSpace]; }""")
    c.close(); assert r[4] == "nowrap" and r[0] <= r[1] + 1 and r[2] <= r[3] + 1, r      # one line and none of it clipped


@pytest.mark.parametrize("width", [768])
@pytest.mark.parametrize("page", ["docs", "pts"])
def test_qa2_03_card_titles_are_left_like_the_labels(browser, rsite, width, page):
    c, pg = ropen(browser, rsite, width, "light"); go(pg, page); pg.wait_for_timeout(400)
    r = pg.evaluate("""() => [...document.querySelectorAll('.cvt tbody tr td[data-l=Title]')].slice(0, 12).map(td => { const v = td.querySelector('.v') || td; const cs = getComputedStyle(v); return [cs.textAlign, Math.round(v.getBoundingClientRect().left - td.getBoundingClientRect().left)]; })""")
    c.close(); assert r and all(a in ("left", "start") and l <= 2 for a, l in r), r


@pytest.mark.parametrize("width", [1024, 768])
def test_qa2_04_team_calendar_days_keep_room_and_scroll(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); go(pg, "leave"); pg.wait_for_timeout(400)
    r = pg.evaluate("""() => { const d = [...document.querySelectorAll('.tmh .tmd')], w = document.querySelector('.tmwrap'); const a = d[0].getBoundingClientRect(), b = d[1].getBoundingClientRect(); const nums = d.map(x => x.querySelector('b').getBoundingClientRect()); let gap = 99; for (let i = 1; i < nums.length; i++) gap = Math.min(gap, nums[i].left - nums[i - 1].right); return [a.width, gap, w.scrollWidth, w.clientWidth, getComputedStyle(w).overflowX, d.length]; }""")
    c.close(); assert r[0] >= 25.5 and r[1] >= 2, r      # a 26 px column: two digits never touch the next day
    assert r[2] > r[3] and r[4] in ("auto", "scroll"), "the frame scrolls sideways when 31 days do not fit"


def test_qa2_05_leave_segments_are_44_px_on_a_phone(browser, rsite):
    c, pg = ropen(browser, rsite, 390, "light"); go(pg, "leave"); pg.wait_for_timeout(300)
    pg.select_option("#lvme", index=1) if pg.locator("#lvme").count() else None
    h = pg.evaluate("() => [...document.querySelectorAll('.lvctl .seg button')].map(b => Math.round(b.getBoundingClientRect().height * 10) / 10)")
    c.close(); assert h and min(h) >= 44, h


def test_qa2_05_pull_log_run_link_is_44_px_tall_on_a_phone(browser, rsite):
    c, pg = ropen(browser, rsite, 390, "light"); go(pg, "log"); pg.wait_for_timeout(500)
    r = pg.evaluate("() => [...document.querySelectorAll('.chipg .runl')].map(a => { const b = a.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })")
    c.close()
    if not r: pytest.skip("the real data holds no pulled slot with a run link")
    assert all(w >= 44 and h >= 44 for w, h in r), r


def test_qa2_24_the_sprint_end_band_name_is_written_in_full():
    i = TEMPLATE.find("rot = (rotAll || !fit(long))"); assert i > 0 and "rotate(90)" in TEMPLATE[i:i + 1200], "a band too narrow for its name writes the full name sideways"
    assert "['SPRINT END']" in TEMPLATE


@pytest.mark.parametrize("width", [1440])
def test_qa2_13_epic_and_user_story_tags_share_one_left_edge(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); go(pg, "people"); pg.wait_for_timeout(400)
    pg.evaluate("() => { const b = [...document.querySelectorAll('#v-people .seg button')].find(x => /All levels/.test(x.textContent)); b && b.click(); }"); pg.wait_for_timeout(300)
    pg.evaluate("() => document.querySelectorAll('#v-people details.pe').forEach(d => d.open = true)"); pg.wait_for_timeout(200)
    r = pg.evaluate("() => { const e = document.querySelector('#v-people .pe>summary .kb'), s = document.querySelector('#v-people .ps>summary .kb'); return e && s ? [e.getBoundingClientRect().left, s.getBoundingClientRect().left] : null; }")
    c.close(); assert r and abs(r[0] - r[1]) <= 1, r
