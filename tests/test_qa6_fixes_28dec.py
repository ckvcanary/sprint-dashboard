"""28 Dec 2026, QA6 visual sweep fixes: epics wrap at spaces, the Excel button sits in the title row, a dash for zero leave, one sign for spare time,
no repeated copy on Pull log and Burndown, one sprint default on Retrospectives, no page subtitle sentences, Backlog numbers right aligned."""
import re
import pytest
from test_qa1_visual_26dec import site, go           # noqa: F401

pytestmark = pytest.mark.guard


def test_the_backlog_epic_is_key_plus_title_and_never_breaks_inside_a_word(site):
    pg = site(1440, "light"); go(pg, "backlog")
    r = pg.evaluate("""() => { const e = [...document.querySelectorAll('#v-backlog table.bkt2 tr.bkrow .bkep')];
      return { n: e.length, paren: e.filter(x => /[()]/.test(x.innerText)).length, key: e.filter(x => !x.querySelector('.bkek') || !x.querySelector('.bket')).length,
        wrap: [...new Set(e.map(x => getComputedStyle(x).overflowWrap))], brk: [...new Set(e.map(x => getComputedStyle(x).wordBreak))] }; }""")
    assert r["paren"] == 0 and r["key"] == 0 and "anywhere" not in r["wrap"] and r["brk"] in ([], ["normal"]), r


@pytest.mark.parametrize("width", [1440, 1280, 1200])
def test_no_backlog_word_is_cut_by_letter(site, width):
    pg = site(width, "light"); go(pg, "backlog")
    r = pg.evaluate("""() => { const bad = []; for (const c of document.querySelectorAll('#v-backlog table.bkt2:not(.bkout) tr.bkrow td:nth-child(2), #v-backlog table.bkt2:not(.bkout) tr.bkrow .bkep')) {
      const w = c.getBoundingClientRect().width; if (c.scrollWidth > c.clientWidth + 1) bad.push(['wide', c.innerText.slice(0, 20)]);
      const longest = Math.max(0, ...c.innerText.split(/\\s+/).map(s => s.length)); if (w < 40 && longest > 4) bad.push(['narrow', Math.round(w), c.innerText.slice(0, 20)]); } return bad; }""")
    assert not r, r[:5]


@pytest.mark.parametrize("tab", ["cap", "log"])
def test_download_excel_sits_in_the_title_row_and_leaves_no_empty_band(site, tab):
    pg = site(1440, "light"); go(pg, tab); pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(300)
    r = pg.evaluate("""t => { const s = document.querySelector('#v-' + t), h = s.querySelector('h2.pgtitle').getBoundingClientRect(), b = s.querySelector('.xlbtn').getBoundingClientRect(), n = s.querySelector('h2.pgtitle').nextElementSibling;
      return { mid: Math.abs((b.top + b.bottom) / 2 - (h.top + h.bottom) / 2), right: s.getBoundingClientRect().right - b.right, h: Math.round(b.height), after: n ? n.getBoundingClientRect().top - h.bottom : 0, fl: getComputedStyle(n || s).position }; }""", tab)
    assert r["mid"] <= 1.5 and r["right"] <= 1.5 and r["h"] == 40 and r["after"] < 30, r


def test_on_a_phone_the_excel_button_is_an_icon_in_the_title_row(site):
    pg = site(390, "light"); go(pg, "cap"); pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(300)
    r = pg.evaluate("""() => { const h = document.querySelector('#v-cap h2.pgtitle').getBoundingClientRect(), b = document.querySelector('#v-cap .xlbtn').getBoundingClientRect(); return { w: Math.round(b.width), hh: Math.round(b.height), mid: Math.abs((b.top + b.bottom) / 2 - (h.top + h.bottom) / 2), name: document.querySelector('#v-cap .xlbtn').getAttribute('aria-label') }; }""")
    assert r["w"] == 44 and r["hh"] >= 44 and r["mid"] <= 1.5 and r["name"] == "Download Excel", r


def test_zero_leave_is_a_dash_and_spare_time_has_one_wording_in_row_and_panel(site):
    pg = site(1440, "light"); go(pg, "cap"); pg.wait_for_selector("#v-cap tbody tr")
    cells = pg.evaluate("[...document.querySelectorAll('#v-cap table.fit tbody tr:not(.mrow-x) td[data-l=\"Leave (h)\"]')].map(c => c.innerText.trim())")
    assert cells and all(c == "–" or re.fullmatch(r"\d+(\.\d)?", c) for c in cells) and "0" not in cells, cells
    row = pg.evaluate("document.querySelector('#v-cap table.fit tbody td[data-l=\"Estimate against capacity (h)\"]').innerText.replace(/\\s+/g, ' ').trim()")
    pg.evaluate("document.querySelector('#v-cap table.fit tbody tr').click()"); pg.wait_for_selector("#v-cap .mtiles", timeout=5000)
    tiles = pg.evaluate("[...document.querySelectorAll('#v-cap .mtiles .mtl')].map(t => t.innerText.replace(/\\s+/g, ' ').trim())")
    word = "to spare" if "to spare" in row else "over capacity" if "over capacity" in row else "at capacity"
    last = tiles[-1].lower()
    assert not re.search(r"[−-]\d", tiles[-1]) and ({"to spare": "time to spare", "over capacity": "over capacity", "at capacity": "at capacity"}[word] in last), (row, tiles)


def test_pull_log_has_no_blurb_and_the_budget_has_no_dead_gap(site):
    pg = site(1440, "light"); go(pg, "log"); pg.wait_for_selector("#budget")
    assert pg.locator("#v-log .pllegend").count() == 0
    r = pg.evaluate("() => { const h = document.querySelector('#budget .cardhead').getBoundingClientRect(), b = document.querySelector('#budget .bhead b').getBoundingClientRect(); return b.top - h.bottom; }")
    assert r < 16, r


@pytest.mark.parametrize("width", [900, 768, 390])
def test_pull_log_schedule_never_clips_or_scrolls_sideways(site, width):
    pg = site(width, "light"); go(pg, "log"); pg.wait_for_selector(".plt")
    r = pg.evaluate("""() => { const t = document.querySelector('#v-log .plt'), c = t.closest('.panel').getBoundingClientRect(), bad = []; if (t.scrollWidth > t.clientWidth + 1) bad.push('scroll');
      for (const e of t.querySelectorAll('.chipg, td')) { const b = e.getBoundingClientRect(); if (b.width && (b.right > c.right + 1 || b.left < c.left - 1)) bad.push(e.className || e.tagName); } return bad; }""")
    assert not r, r[:5]


def test_burndown_strip_and_legend_are_short_and_the_range_appears_once(site):
    pg = site(1440, "light"); go(pg, "bd"); pg.wait_for_selector(".strip")
    r = pg.evaluate("""() => { const h = document.querySelector('#v-bd .sph').innerText.trim(), k = [...document.querySelectorAll('#v-bd .stripkey span')].map(s => s.innerText.trim()), sw = getComputedStyle(document.querySelector('#v-bd .stripkey .sk.past')).backgroundColor;
      return { h, k, sw, bg: getComputedStyle(document.querySelector('#v-bd .panel.term')).backgroundColor }; }""")
    assert r["h"] == "Working days" and r["k"][0] == "Planning" and "Past" in r["k"] and r["k"][-1] == "Upcoming" and r["sw"] != r["bg"], r


@pytest.mark.parametrize("width", [768, 320])
def test_funnel_labels_are_never_ellipsised(site, width):
    pg = site(width, "light"); go(pg, "bd"); pg.wait_for_selector(".fnt")
    assert pg.evaluate("[...document.querySelectorAll('#v-bd .fnt')].filter(e => e.scrollWidth > e.clientWidth + 1).length") == 0


def test_the_burndown_timeline_value_stays_on_one_line_at_320(site):
    pg = site(320, "light"); go(pg, "bd"); pg.wait_for_selector(".dwc.tl b")
    assert pg.evaluate("(() => { const b = document.querySelector('#v-bd .dwc.tl b'); return b.getBoundingClientRect().height < parseFloat(getComputedStyle(b).fontSize) * 1.6; })()")


def test_retrospectives_default_both_cards_to_one_sprint_and_have_no_dead_space(site):
    pg = site(1440, "light"); go(pg, "retro"); pg.wait_for_selector("#rtgsp")
    a, b = pg.evaluate("[document.querySelector('#rtgsp').value, document.querySelector('#rtsp').value]")
    assert a and a == b, (a, b)
    assert pg.locator("#rtgen .rtfoot").count() == 0


@pytest.mark.parametrize("tab", ["tlog", "docs", "pts"])
def test_no_page_has_a_subtitle_sentence_under_its_title(site, tab):
    pg = site(1440, "light"); go(pg, tab); pg.wait_for_selector("#v-" + tab + " h2.pgtitle")
    assert pg.locator("#v-" + tab + " .cvsub").count() == 0


def test_the_scrum_tiles_have_no_odd_subline(site):
    pg = site(1440, "light"); go(pg, "people"); pg.wait_for_selector("#v-people .pplstats .stat")
    assert pg.locator("#v-people .scnow").count() == 0


def test_backlog_numbers_are_right_aligned_with_tabular_figures(site):
    pg = site(1440, "light"); go(pg, "backlog")
    r = pg.evaluate("""() => [...document.querySelectorAll('#v-backlog table.bkt2:not(.bkout) tr.bkrow td.n, #v-backlog table.bkt2:not(.bkout) thead th.n')].map(e => [getComputedStyle(e).textAlign, getComputedStyle(e).fontVariantNumeric])""")
    assert r and all(a == "right" for a, _ in r) and all("tabular" in f for _, f in r[:3]), r[:4]


def test_the_capacity_chart_fills_its_card_at_1440(site):
    pg = site(1440, "light"); go(pg, "cap"); pg.wait_for_selector("#v-cap svg.chart")
    r = pg.evaluate("() => { const s = document.querySelector('#v-cap .capl svg.chart').getBoundingClientRect(), p = document.querySelector('#v-cap .capl').getBoundingClientRect(); return p.right - s.right; }")
    assert r < 60, r
