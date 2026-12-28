"""28 Dec 2026, QA9 visual findings (owner rule: NO truncation with '...' anywhere). Titles wrap in full at spaces, Download Excel has one place on every page and
width, the first block of every page sits 14 px under the page head, the Excel toast stays in its own lane, counts follow one rule.
The real-data sweeps need DASH_REAL=1; the single fixes run on the fixture data."""
import os, re, pathlib, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_qa8_fixes_28dec import rsite, real, tab_at, TABS      # noqa: F401  (rsite is a fixture)
from test_ui_roles_25dec import go, ropen
from conftest import ROOT

pytestmark = pytest.mark.guard
SRC = (ROOT / "template.html").read_text()

JS_TRUNC = """() => { const out = []; const sec = document.querySelector('section[id^=v-]:not([hidden])'); if (!sec) return out;
  sec.querySelectorAll('*').forEach(e => { const r = e.getBoundingClientRect(); if (!r.width || e.closest('svg,[hidden],.sr,input,select,option')) return; const cs = getComputedStyle(e);
    const t = (e.className && e.className.toString().slice(0, 24)) || e.tagName;
    if (cs.textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 1) out.push('ellipsis ' + t + ' "' + e.textContent.trim().slice(0, 30) + '"');
    const lc = cs.webkitLineClamp; if (lc && lc !== 'none' && e.scrollHeight > e.clientHeight + 1) out.push('line-clamp ' + t + ' "' + e.textContent.trim().slice(0, 30) + '"');
    if ([...e.childNodes].some(n => n.nodeType === 3 && /\\.\\.\\.|\\u2026/.test(n.textContent))) out.push('dots ' + t + ' "' + e.textContent.trim().slice(0, 30) + '"'); });
  return [...new Set(out)].slice(0, 10); }"""

JS_XL = """() => { const sec = document.querySelector('section[id^=v-]:not([hidden])'), b = document.querySelector('.xlbtn'), h = sec.querySelector('h2.pgtitle');
  if (!b || !b.offsetParent) return null; const br = b.getBoundingClientRect(), hr = h.getBoundingClientRect(), sr = sec.getBoundingClientRect();
  return { right: Math.round(sr.right - br.right), top: Math.round(br.top), dTop: Math.round(br.top - hr.top), w: Math.round(br.width), h: Math.round(br.height), icon: getComputedStyle(b.querySelector('span')).display === 'none' }; }"""

JS_GAP = """() => { const sec = document.querySelector('section[id^=v-]:not([hidden])'), x = document.querySelector('.xlbtn'), s = document.querySelector('#fsprint:not([hidden])');
  const hb = Math.max(...[sec.querySelector('h2.pgtitle'), s, x && x.offsetParent ? x : null].filter(Boolean).map(e => e.getBoundingClientRect().bottom));
  const k = [...sec.children].filter(e => e.getBoundingClientRect().height > 0 && !e.matches('.xlbar,.legend')).find(e => e.getBoundingClientRect().top >= hb - 1);
  return k ? Math.round(k.getBoundingClientRect().top - hb) : null; }"""


@real
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1180, 768, 390])
def test_real_data_no_ellipsis_no_clamp_no_dots_in_content(browser, rsite, width, scheme):
    c, pg = ropen(browser, rsite, width, scheme); bad = []
    for t in TABS:
        go(pg, t); bad += [f"{t}: {x}" for x in pg.evaluate(JS_TRUNC) if not (t == "retro" and "INPUT" in x)]
    c.close(); assert not bad, "\n".join(bad[:20])


@real
@pytest.mark.parametrize("width", [1440, 1180, 768, 390])
def test_real_data_download_excel_is_in_the_same_place_on_every_page(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); seen = {}
    for t in [x for x in TABS if x not in ("how", "retro")]:
        go(pg, t); pg.wait_for_timeout(200); r = pg.evaluate(JS_XL); assert r, f"{t}: no Download Excel button"; seen[t] = r
    c.close()
    first = next(iter(seen.values()))
    for t, r in seen.items():
        assert r["right"] == first["right"] and r["h"] == first["h"], (width, t, r, first)
        assert (r["top"] == first["top"]) if width < 1180 else (r["dTop"] == first["dTop"]), (width, t, r, first)      # QA10: below 1180 px the same y on every page
        if width < 721: assert r["w"] == 44 and r["h"] == 44 and r["icon"], (t, r)


@real
@pytest.mark.parametrize("width", [1440, 1180, 768, 390])
def test_real_data_first_block_sits_14px_under_the_page_head(browser, rsite, width):
    c, pg = ropen(browser, rsite, width, "light"); bad = []
    for t in [x for x in TABS if x not in ("how", "log")]:
        go(pg, t); pg.wait_for_timeout(200); g = pg.evaluate(JS_GAP)
        if g is not None and g != 14: bad.append((t, g))
    c.close(); assert not bad, bad


def test_the_sources_have_no_content_clamp_or_ellipsis_rule_left_in_the_backlog_and_scrum_css():
    assert "line-clamp:2;line-clamp:2" not in SRC and "-webkit-line-clamp:2" not in SRC.replace(".tst p{margin:1px 0 0;font-size:12px;color:var(--muted);line-height:1.35;display:-webkit-box;-webkit-line-clamp:2", "")


@pytest.mark.parametrize("width", [1440, 1180, 1150])
def test_backlog_and_scrum_titles_are_not_cut(ctx_factory, mock, width):
    for tab in ("backlog", "people"):
        pg = tab_at(ctx_factory, mock, tab, width)
        bad = pg.evaluate(JS_TRUNC)
        assert not bad, (tab, width, bad)


def test_story_sub_task_tag_and_task_titles_wrap_in_scrum(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "people", 1180)
    r = pg.evaluate("() => { const o = []; document.querySelectorAll('#v-people .ptr .t, #v-people .ptr .t small').forEach(e => { const cs = getComputedStyle(e); if (cs.whiteSpace === 'nowrap' || cs.textOverflow === 'ellipsis') o.push(e.className); }); return o; }")
    assert not r, r


def test_map_page_head_follows_the_one_pattern(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "map", 1440)
    r = pg.evaluate("""() => { const x = document.querySelector('.xlbtn').getBoundingClientRect(), h = document.querySelector('#v-map h2.pgtitle').getBoundingClientRect(), l = document.querySelector('#legend').getBoundingClientRect(), sc = document.querySelector('#scopebar').getBoundingClientRect();
      return { dTop: Math.round(x.top - h.top), legBelow: l.top >= sc.bottom - 1, legInBar: !!document.querySelector('#bar #legend') }; }""")
    assert r["dTop"] == 0 and r["legBelow"] and not r["legInBar"], r


def test_phone_map_hides_the_legend_and_keeps_the_icon_button(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "map", 390)
    assert pg.evaluate("getComputedStyle(document.querySelector('#legend')).display") == "none"
    assert pg.evaluate("() => { const b = document.querySelector('.xlbtn'); return [b.offsetWidth, b.offsetHeight, b.getAttribute('aria-label')]; }") == [44, 44, "Download Excel"]


def test_the_excel_toast_stays_in_its_lane_and_the_file_name_wraps_at_underscores(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "docs", 1440)
    pg.evaluate("notify({ kind: 'success', title: 'Excel downloaded', text: 'Canary_Sprint_26_Technical_documents_2026-12-28.xlsx', meta: '25 rows as the page shows them' })"); pg.wait_for_timeout(450)
    r = pg.evaluate("""() => { const t = document.querySelector('#toasts .tst').getBoundingClientRect(), s = document.querySelector('#fsprint .fl').getBoundingClientRect(), p = document.querySelector('#toasts .tst p');
      return { bottom: Math.round(t.bottom), labelTop: Math.round(s.top), wbr: p.querySelectorAll('wbr').length, clamp: getComputedStyle(p).webkitLineClamp, h: Math.round(p.getBoundingClientRect().height) }; }""")
    assert r["bottom"] <= r["labelTop"], r
    assert r["wbr"] >= 4 and r["clamp"] in ("none", ""), r


def test_backlog_already_in_a_sprint_tile_is_not_drawn_when_it_would_be_a_dash(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "backlog", 1440)
    n = pg.evaluate("() => [document.querySelectorAll('#v-backlog .pplstats .stat').length, !!document.querySelector('#v-backlog .bkdash'), document.querySelector('#v-backlog .pplstats').className]")
    assert not n[1], n


def test_scrum_counts_only_epics_owned_by_the_india_team(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "people", 1440)
    r = pg.evaluate("() => { const g = pplModel(selOne, 'Everyone').filter(x => x.key && x.epic); const m = g.filter(x => isMember(x.epic.a)).length; const t = document.querySelector('#v-people [data-tt=scEpic], #v-people .pplstats .stat'); return { m, all: g.length, tile: document.querySelector('#v-people .pplstats').innerText }; }")
    n = re.search(r"EPICS CLOSED\D*\d+ OF (\d+)", r["tile"].upper().replace("\n", " "))
    assert n and int(n.group(1)) == r["m"], r


def test_pull_log_status_chips_stay_inside_their_cells_at_320(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "log", 320)
    bad = pg.evaluate("""() => { const o = []; document.querySelectorAll('#v-log .chipg').forEach(c => { const p = c.closest('td,div'), r = c.getBoundingClientRect(), q = p.getBoundingClientRect(); if (r.right > q.right + 0.5) o.push(Math.round(r.right - q.right)); }); return o; }""")
    assert not bad, bad


@real
def test_real_data_scrum_and_documents_count_the_same_epics(browser, rsite):
    c, pg = ropen(browser, rsite, 1440, "light"); go(pg, "people")
    sc = pg.evaluate("() => +document.querySelector('#v-people .pplstats .stat b').textContent.match(/of (\\d+)/)[1]")
    go(pg, "docs"); pg.wait_for_timeout(250)
    dc = pg.evaluate("() => +(document.querySelector('#v-docs .cvsec h3 span') || {}).textContent")
    c.close(); assert sc == dc, (sc, dc)
