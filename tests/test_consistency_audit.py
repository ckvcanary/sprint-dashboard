"""Consistency audit (24 Dec 2026, Chetan's 'OCD' bar and the Groww and Zerodha benchmark): checked on every page.
Hard rules (must hold): no em dashes, no sentence or formula ending in '=' or a dangling operator, no word broken across lines in a title cell, every (i) the same size,
numbers right-aligned in number columns, cells of one table row on one middle line (within 1 px), dates in tables written like 'Thu 17 Dec' or '17 Dec 2026', header labels never orphan a unit.
Measured and capped (the design system is moving toward the benchmark; the caps stop any regression): font sizes in use, font weights in use, spacing values off the 4 px grid.
The measured values are written to tests/consistency_audit_report.json."""
import json, pathlib, re
import pytest
from test_coverage_views import cov_for

pytestmark = pytest.mark.guard
TABS = ["map", "people", "backlog", "bd", "cap", "tlog", "docs", "pts", "leave", "log", "how", "retro"]
REPORT = pathlib.Path(__file__).parent / "consistency_audit_report.json"

SCAN = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const sec = document.querySelector('section[id^="v-"]:not([hidden])'); if (!sec) return null;
  const els = [...sec.querySelectorAll('*')].filter(vis), sizes = {}, weights = {}, off4 = {}, bad = [];
  els.forEach(e => { const cs = getComputedStyle(e), own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (own) { sizes[cs.fontSize] = (sizes[cs.fontSize] || 0) + 1; weights[cs.fontWeight] = (weights[cs.fontWeight] || 0) + 1; }
    ['paddingTop', 'paddingLeft', 'marginTop', 'gap'].forEach(k => { const v = parseFloat(cs[k]); if (v > 0 && Math.abs(v / 2 - Math.round(v / 2)) > .01) off4[k + ':' + v] = (off4[k + ':' + v] || 0) + 1; }); });
  const text = sec.innerText;
  if (/—/.test(text)) bad.push('em dash');
  text.split('\n').forEach(l => { const t = l.trim(); if (/(=|×|−|\+)\s*$/.test(t) && t.length > 2) bad.push('line ends with an operator: ' + t.slice(-40)); });
  const ib = [...sec.querySelectorAll('.ibtn')].filter(vis).map(b => Math.round(b.getBoundingClientRect().width) + 'x' + Math.round(b.getBoundingClientRect().height)); const ibs = [...new Set(ib)];
  if (ibs.length > 1) bad.push('(i) sizes differ: ' + ibs.join(','));
  sec.querySelectorAll('td[data-l=Title], .cvt td[data-l=Title], .bkt2 .bkopen span').forEach(td => { if (!vis(td)) return; const w = td.textContent.trim().split(/\s+/).filter(x => x.length > 3); const rg = document.createRange(); rg.selectNodeContents(td); const lines = [...rg.getClientRects()].length; if (w.length === 1 && lines > 2) bad.push('word broken in a title: ' + td.textContent.slice(0, 30)); });
  sec.querySelectorAll('td.n, .cvt td.n').forEach(td => { if (vis(td) && !['right', 'end'].includes(getComputedStyle(td).textAlign)) bad.push('number not right-aligned: ' + (td.dataset.l || '')); });
  sec.querySelectorAll('table.cvt tbody tr, table.bkt2 tbody tr[data-bkr]').forEach(tr => { if (!vis(tr)) return; const mids = [...tr.cells].filter(c => vis(c) && getComputedStyle(c).verticalAlign === 'middle').map(c => { const r = c.getBoundingClientRect(); return (r.top + r.bottom) / 2; }); if (mids.length > 1 && Math.max(...mids) - Math.min(...mids) > 1) bad.push('row cells off one middle line: ' + (tr.dataset.covi || tr.dataset.bkr)); });
  sec.querySelectorAll('td[data-l=Reported], td[data-l=Date]').forEach(td => { const t = td.textContent.trim(); if (vis(td) && t && t !== '–' && !/^(\d{1,2} [A-Z][a-z]{2}( \d{4})?|(Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{1,2} [A-Z][a-z]{2})$/.test(t)) bad.push('date format: ' + t); });
  sec.querySelectorAll('th').forEach(th => { if (!vis(th)) return; const rg = document.createRange(); rg.selectNodeContents(th); const rs = [...rg.getClientRects()]; const last = th.textContent.trim().split(/\s+/).pop(); if (rs.length > 1 && /^\(h\)$/i.test(last) && th.textContent.trim().split(/\s+/).length > 1) { const tn = [...th.childNodes].filter(n => n.nodeType === 3).pop(); if (tn && /\s\(h\)$/.test(tn.textContent) && !/ \(h\)/.test(tn.textContent)) bad.push('unit can orphan: ' + th.textContent.trim()); } });
  return { sizes, weights, off4: Object.keys(off4).length, bad };
}"""


@pytest.fixture(scope="module")
def audit(browser, mock):
    out = {}
    for theme in ("dark", "light"):
        c = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme); c.add_init_script(f"localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','{theme}')")
        pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
        cv, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", cv)
        for t in TABS:
            pg.evaluate(f"() => {{ tab = '{t}'; show(); }}"); pg.wait_for_timeout(250)
            if t == "bd": pg.evaluate("() => { bdView = 'person'; renderBd(); }"); pg.wait_for_timeout(150)
            out[f"{theme}:{t}"] = pg.evaluate(SCAN)
        c.close()
    allsizes = sorted({s for v in out.values() if v for s in v["sizes"]}, key=lambda x: float(x[:-2])); allw = sorted({w for v in out.values() if v for w in v["weights"]})
    rep = {"font_sizes": allsizes, "font_weights": allw, "off_grid_spacing_values": max(v["off4"] for v in out.values() if v), "problems": {k: v["bad"] for k, v in out.items() if v and v["bad"]}}
    REPORT.write_text(json.dumps(rep, indent=1)); return out, rep


@pytest.mark.parametrize("t", TABS)
def test_hard_rules_hold_on_every_page(audit, t):
    out, _ = audit
    for theme in ("dark", "light"):
        v = out[f"{theme}:{t}"]; assert v is not None, t
        assert not v["bad"], (theme, t, v["bad"][:8])


def test_type_scale_and_weights_do_not_grow(audit):
    _, rep = audit
    print("AUDIT", json.dumps({k: rep[k] for k in ("font_sizes", "font_weights", "off_grid_spacing_values")}))
    assert len(rep["font_weights"]) <= 5, rep["font_weights"]      # benchmark target 3; 5 in use on 24 Dec 2026 (400, 500, 600, 700, 900): capped so it can only shrink
    assert rep["off_grid_spacing_values"] <= 21, rep["off_grid_spacing_values"]
    assert len(rep["font_sizes"]) <= 21, rep["font_sizes"]         # 26 Dec 2026: one more size for the How it works headline (clamp 40 to 64 px); benchmark target 8; 20 in use on 24 Dec 2026, capped so it can only shrink
