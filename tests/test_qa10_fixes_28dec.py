"""28 Dec 2026, QA10 visual findings. Backlog titles never break inside a word and the table starts at 1280 px (cards below, title column
at least 235 px at 1280 and up), Download Excel sits in one slot on every page from 721 px, Technical documents tiles stay level, the
Capacity (i) popover fits at 390 px and shows its Example block only when no data exists. Real-data sweeps need DASH_REAL=1."""
import os, re, pathlib, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_qa8_fixes_28dec import rsite, real, TABS      # noqa: F401  (rsite is a fixture)
from test_ui_roles_25dec import go, ropen
from conftest import ROOT

pytestmark = pytest.mark.guard
SRC = (ROOT / "template.html").read_text()

# a word is a run of letters and digits between spaces or hyphens: a hyphen is a normal place to break, the middle of a word never is
JS_WORDS = """() => { const t = document.querySelector('#v-backlog table.bkt2:not(.bkout)'); if (!t) return null; const bad = [];
  t.querySelectorAll('tr.bkrow .bkopen>span, tr.bkrow .bkep, tr.bktask td.bkt, tr.bkmeta dd').forEach(e => { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode, re = /[^\\s\\-]+/g; let m; while ((m = re.exec(n.textContent))) { const rg = document.createRange(); rg.setStart(n, m.index); rg.setEnd(n, m.index + m[0].length);
      const rs = [...rg.getClientRects()].filter(r => r.width > 1); if (rs.length > 1 && Math.abs(rs[0].top - rs[rs.length - 1].top) > 4) bad.push(m[0]); } } });
  const tr = t.querySelector('tr.bkrow'), td = tr && tr.querySelector('td.bkt'), rows = [...t.querySelectorAll('tr.bkrow')].map(r => r.getBoundingClientRect().height);
  return { bad: [...new Set(bad)], titleW: td ? Math.round(td.getBoundingClientRect().width) : 0, display: tr ? getComputedStyle(tr).display : '', maxH: Math.round(Math.max(0, ...rows)) }; }"""


@real
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_real_data_backlog_never_breaks_a_word_and_switches_to_cards_below_1280(browser, rsite, scheme):
    c, pg = ropen(browser, rsite, 1440, scheme); go(pg, "backlog"); problems = []
    for w in range(1100, 1441, 20):
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(200)
        r = pg.evaluate(JS_WORDS); assert r, f"no backlog table at {w}"
        if r["bad"]: problems.append(f"{w}: word broken inside: {r['bad'][:3]}")
        if w < 1280 and r["display"] != "grid": problems.append(f"{w}: expected the card layout, got {r['display']}")
        if w >= 1280 and r["display"] != "table-row": problems.append(f"{w}: expected the table, got {r['display']}")
        if w >= 1280 and r["titleW"] < 235: problems.append(f"{w}: title column is only {r['titleW']} px")
        if r["maxH"] > 175 and w >= 1280: problems.append(f"{w}: a row is {r['maxH']} px tall")
    c.close(); assert not problems, "\n".join(problems)


@real
def test_real_data_open_story_and_task_cards_do_not_break_words_below_1280(browser, rsite):
    c, pg = ropen(browser, rsite, 1180, "light"); go(pg, "backlog"); bad = []
    for w in (1279, 1180, 1024, 768):
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(200)
        pg.evaluate("document.querySelectorAll('#v-backlog tr.bkrow:not(.open) .bkopen').forEach(b => b.click())"); pg.wait_for_timeout(250)
        r = pg.evaluate(JS_WORDS); bad += [f"{w}: {x}" for x in r["bad"]]
        # the ticket key starts on the same edge as the labels under it
        off = pg.evaluate("() => { const r = document.querySelector('#v-backlog tr.bkrow'), a = r.querySelector('td:first-child .bkid').getBoundingClientRect().left, b = r.querySelector('td:nth-child(3)').getBoundingClientRect().left; return [a, b]; }")
        if abs(off[0] - off[1]) > 1.5: bad.append(f"{w}: key left {off[0]} vs field label left {off[1]}")
    c.close(); assert not bad, "\n".join(bad)


def test_backlog_table_starts_at_1280_in_the_stylesheet():
    assert "@media (min-width:721px) and (max-width:1279px){\n.fit.bkt2 tr{display:grid" in SRC
    assert "@media (min-width:1280px){#v-backlog table.bkt2{table-layout:fixed!important" in SRC
    assert not re.search(r"@media \(min-width:1121px\)\s*\{\s*#v-backlog table\.bkt2", SRC)
    assert "tr.bkrow .bket{display:none}" in SRC and "tr.bkrow .bkek{white-space:nowrap}" in SRC      # key only in the row; the full epic is in the details and the title attribute


# ---- fixture-data checks (run everywhere) ----
from test_qa8_fixes_28dec import tab_at      # noqa: E402

JS_XL_POS = """() => { const b = document.querySelector('.xlbtn'); if (!b || !b.offsetParent) return null; const r = b.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.right)]; }"""


@pytest.mark.parametrize("width", [1179, 1150, 1100, 1024, 768, 721])
def test_download_excel_has_one_slot_on_every_page_from_721_px(ctx_factory, mock, width):
    pg = tab_at(ctx_factory, mock, "backlog", width); seen = {}
    for t in [x for x in TABS if x not in ("how", "retro")]:
        go(pg, t); pg.wait_for_timeout(250); r = pg.evaluate(JS_XL_POS); assert r, f"{t}: no Download Excel"; seen[t] = r
    assert len({tuple(v) for v in seen.values()}) == 1, seen


@pytest.mark.parametrize("width", [768, 721])
def test_download_excel_never_covers_the_sprint_choice(ctx_factory, mock, width):
    pg = tab_at(ctx_factory, mock, "bd", width)
    r = pg.evaluate("() => { const x = document.querySelector('.xlbtn').getBoundingClientRect(), s = document.querySelector('#fsprint').getBoundingClientRect(); return [x.left - s.right, x.top < s.bottom]; }")
    assert r[0] >= 0 or not r[1], r


@real
@pytest.mark.parametrize("width", [1300, 1150, 1024, 768])
def test_technical_documents_tiles_share_one_baseline_and_the_chip_stays_on_one_line(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); go(pg, "docs"); pg.wait_for_timeout(300)
    r = pg.evaluate("""() => ({ tops: [...document.querySelectorAll('#covtiles .stat')].map(e => Math.round(e.querySelector('b').getBoundingClientRect().top - e.getBoundingClientRect().top)),
      chips: [...document.querySelectorAll('#v-docs td .cvc')].map(e => Math.round(e.getBoundingClientRect().height)) })""")
    c.close(); assert len(r["tops"]) == 4 and len(set(r["tops"])) == 1, r
    assert not r["chips"] or max(r["chips"]) <= min(r["chips"]) + 1, r


def test_capacity_info_popover_fits_at_390_and_shows_a_calculation_not_an_example(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "cap", 390)
    pg.evaluate("document.querySelector('#v-cap .key .ibtn').scrollIntoView({block:'center'})"); pg.click("#v-cap .key .ibtn"); pg.wait_for_timeout(400)
    r = pg.evaluate("() => { const g = document.getElementById('gtip'); return [g.scrollHeight - g.clientHeight, g.textContent.includes('Calculation'), g.textContent.includes('Example'), g.getBoundingClientRect().height / innerHeight]; }")
    assert r[0] <= 1 and r[1] and not r[2] and r[3] <= .47, r


@real
def test_time_logging_tiles_sit_16px_under_the_daily_grid(browser, rsite):
    c, pg = ropen(browser, rsite, 1440, "light"); go(pg, "tlog"); pg.wait_for_timeout(300)
    g = pg.evaluate("() => Math.round(document.querySelector('#covtiles').getBoundingClientRect().top - document.querySelector('#tlg').getBoundingClientRect().bottom)")
    c.close(); assert g == 16, g


@pytest.mark.parametrize("width", [1440, 1150, 768, 390])
def test_backlog_tiles_are_equal_and_the_third_fills_the_row_when_it_is_alone(ctx_factory, mock, width):
    pg = tab_at(ctx_factory, mock, "backlog", width)
    r = pg.evaluate("() => [...document.querySelectorAll('#v-backlog .pplstats .stat')].map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width)]; })")
    if len(r) < 3: pytest.skip("fewer than three tiles")
    if width >= 1101: assert r[0][2] == r[1][2] == r[2][2] and r[0][1] == r[2][1], r
    else: assert r[2][2] >= r[0][2] + r[1][2], r      # the third tile spans the whole row


def test_leave_helper_text_is_aa_in_dark(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "leave", 1440, "dark")
    c = pg.evaluate("""() => { const e = document.querySelector('#v-leave .lvsum'), f = s => (s.match(/[\\d.]+/g) || []).slice(0, 3).map(Number), L = a => { const q = a.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * q[0] + .7152 * q[1] + .0722 * q[2]; };
      let p = e, bg = null; while (p) { const b = getComputedStyle(p).backgroundColor; if (b && b !== 'rgba(0, 0, 0, 0)') { bg = b; break; } p = p.parentElement; }
      const a = L(f(getComputedStyle(e).color)), b = L(f(bg)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }""")
    assert c >= 4.5, c
