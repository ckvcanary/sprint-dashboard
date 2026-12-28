"""28 Dec 2026 (Chetan, wave 3 items 4 and 9): one calm label system (state/label-system-28dec.md) and a pixel sweep.
Guards: caps labels are 11 px / weight 500 / uppercase, section titles 13 px / 600, nothing heavier than 600 in a label, AA contrast in light and dark,
the sidebar logo shares its left edge with the nav icons and group labels, tile captions in one row share a baseline.
Set LABEL_SHOTS=<folder> to also save a screenshot of every page."""
import os, pathlib, pytest
from test_alignment import open_all, views

pytestmark = pytest.mark.guard
CAPS = ".fl,.lb,.tk,.fact span,.tpt,.sdc .w,.mtl span,.side .tabgrp,.lvgrid .dn,.tmgrid .tmw"
JS = """(caps) => {
  const lum = c => { const m = c.match(/[\\d.]+/g).map(Number); if (/^color\\(/.test(c)) for (let i = 0; i < 3; i++) m[i] *= 255; const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
  const bgOf = e => { for (let a = e; a; a = a.parentElement) { const c = getComputedStyle(a).backgroundColor; const m = c.match(/[\\d.]+/g); if (m && (m.length < 4 || +m[3] > .95)) return c; } return 'rgb(255,255,255)'; };
  const bad = [], seen = [];
  document.querySelectorAll(caps).forEach(e => {
    if (!e.offsetParent || e.closest('[hidden]') || e.closest('svg')) return; const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return;
    const cs = getComputedStyle(e); if (cs.fontSize === '0px') return; seen.push(1);
    const a = lum(cs.color), b = lum(bgOf(e)), cr = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    const o = { el: (e.className || e.tagName) + ' ' + (e.textContent || '').trim().slice(0, 16), size: cs.fontSize, w: cs.fontWeight, tt: cs.textTransform, cr: +cr.toFixed(2) };
    if (!['500', '600'].includes(cs.fontWeight) || parseFloat(cs.fontSize) > 12 || parseFloat(cs.fontSize) < 10 || cr < 4.5) bad.push(o);
    if (!e.closest('.tabs') || e.classList.contains('tabgrp')) { if (cs.textTransform !== 'uppercase' && !e.classList.contains('fl') && !e.classList.contains('lb')) bad.push(Object.assign({ why: 'case' }, o)); }
  });
  return { n: seen.length, bad: bad.slice(0, 8) };
}"""
JS_TH = """() => [...document.querySelectorAll('th')].filter(t => t.offsetParent && !t.closest('[hidden]') && !t.closest('.mt') && !t.closest('#gtip') && !t.closest('.tip')).map(t => { const c = getComputedStyle(t); return [c.fontSize, c.fontWeight, c.textTransform]; })"""


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (1024, "light"), (768, "dark"), (390, "light"), (390, "dark")])
def test_labels_follow_one_system_on_every_page(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme); seen = 0; shots = os.environ.get("LABEL_SHOTS")
    for name in views(pg):
        r = pg.evaluate(JS, CAPS); seen += r["n"]; assert not r["bad"], (name, width, scheme, r["bad"])
        for fs, fw, tt in pg.evaluate(JS_TH):
            assert float(fs[:-2]) <= 12 and fw in ("400", "500", "600"), (name, fs, fw)
        if shots: pathlib.Path(shots).mkdir(parents=True, exist_ok=True); pg.screenshot(path=f"{shots}/{name}-{scheme}-{width}.png", full_page=False)
    assert seen > 20, "the check looked at almost nothing"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_sidebar_brand_icons_and_group_labels_share_one_left_edge(ctx_factory, mock, scheme):
    pg = open_all(ctx_factory, mock, 1440, scheme)
    x = pg.evaluate("""() => { const l = document.querySelector('.sidelogo .clogo').getBoundingClientRect().left, g = document.querySelector('.side .tabgrp'), t = document.querySelector('.side .tab .ti').getBoundingClientRect().left;
      const rg = document.createRange(); rg.selectNodeContents(g); return [l, rg.getBoundingClientRect().left, t]; }""")
    assert max(x) - min(x) <= 1, x


def test_label_tokens_exist_once_and_no_new_weight_or_size():
    css = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()
    assert css.count("Label system (28 Dec 2026") == 1 and "--lbSize:11px" in css and "--lbWeight:500" in css


JS_PIX = """() => { const bad = [];
  document.querySelectorAll('.fit tr.mrow').forEach(r => { const b = r.querySelector('.mbtn'), t = r.children[0]; if (!b || !b.offsetParent || !t || getComputedStyle(b).position !== 'absolute') return;
    const rg = document.createRange(); const tn = [...t.childNodes].find(n => (n.nodeType === 3 && n.textContent.trim()) || (n.nodeType === 1 && !n.classList.contains('mbtn'))); if (!tn) return; rg.selectNodeContents(tn);
    const q = rg.getBoundingClientRect(), s = b.querySelector('svg').getBoundingClientRect(); if (q.height && Math.abs((q.top + q.bottom) / 2 - (s.top + s.bottom) / 2) > 1.5) bad.push('chevron ' + t.textContent.trim().slice(0, 14)); });
  const rf = document.querySelector('.hdr .rfcard'), sp = document.querySelector('#fsprint'); if (rf && sp && sp.offsetParent && sp.getBoundingClientRect().width > 0 && rf.offsetParent && innerWidth > 720 && innerWidth < 1180 && Math.abs(rf.getBoundingClientRect().left - sp.getBoundingClientRect().left) > 1) bad.push('header left edge ' + rf.getBoundingClientRect().left + ' vs ' + sp.getBoundingClientRect().left);
  document.querySelectorAll('.pplstats,.stats,.sprintfacts,.dwrow').forEach(g => { const kids = [...g.children].filter(k => k.offsetParent); const tops = new Set(kids.map(k => Math.round(k.getBoundingClientRect().top))); if (kids.length > 1 && tops.size === 1) { const lt = kids.map(k => { const f = k.querySelector('.fl,span'); return f ? Math.round(f.getBoundingClientRect().top) : null; }).filter(v => v !== null); if (new Set(lt).size > 1) bad.push('tile captions not on one line ' + lt.join(',')); } });
  document.querySelectorAll('.fl .ibtn').forEach(b => { if (!b.offsetParent) return; const f = b.parentElement, r = b.getBoundingClientRect(), g = document.createRange();
    [...f.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim()).forEach(n => { g.selectNodeContents(n); for (const q of g.getClientRects()) { const w = Math.min(q.right, r.right) - Math.max(q.left, r.left), h = Math.min(q.bottom, r.bottom) - Math.max(q.top, r.top); if (w > 1 && h > 3) bad.push('(i) over its label: ' + f.textContent.trim().slice(0, 24)); } }); });
  return bad; }"""


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (1024, "light"), (768, "dark")])
def test_pixel_sweep_arrows_header_edge_and_tile_captions(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme)
    for name in views(pg):
        bad = pg.evaluate(JS_PIX); assert not bad, (name, width, scheme, bad)


# ---- the same checks on the REAL data in data/ (DASH_REAL=1): the fixture has no stories, so tables, Backlog and the document pages are empty there
from test_predeploy_realdata import site, open_page      # noqa: F401  (the real-data server fixture)
ALL = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]


@pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real data: set DASH_REAL=1")
@pytest.mark.parametrize("width,theme", [(1440, "light"), (1440, "dark"), (390, "light"), (390, "dark")])
def test_real_data_labels_and_pixels_on_every_page(browser, site, width, theme):
    c, pg, errs = open_page(browser, site, width=width, theme=theme, phone=width < 700); shots = os.environ.get("LABEL_SHOTS"); seen = 0
    for t in ALL:
        pg.evaluate("t => document.querySelector(`[data-tab=\"${t}\"]`).click()", t); pg.wait_for_timeout(500)
        r = pg.evaluate(JS, CAPS); seen += r["n"]; assert not r["bad"], (t, width, theme, r["bad"])
        bad = pg.evaluate(JS_PIX); assert not bad, (t, width, theme, bad)
        if shots: pathlib.Path(shots).mkdir(parents=True, exist_ok=True); pg.screenshot(path=f"{shots}/real-{t}-{theme}-{width}.png")
    assert seen > 40 and not errs, (seen, errs[:2]); c.close()
