"""Scans every page in the light theme for text that fails WCAG contrast (4.5:1, 3:1 for large text), compositing the real background behind each piece of text.
Usage: python3 tests/contrast_scan.py [url]   (exit code 1 when anything fails)"""
import sys, collections
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8797/index.html"
JS = """() => {
  const parse = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) { return null; } const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const over = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c.r) + .7152 * f(c.g) + .0722 * f(c.b); };
  const bgOf = el => { let stack = [], e = el; while (e && e.nodeType === 1) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) stack.push(c); if (c && c.a >= 1) break; e = e.parentElement; } let base = { r: 255, g: 255, b: 255, a: 1 }; for (let i = stack.length - 1; i >= 0; i--) base = over(stack[i], base); return base; };
  const out = [];
  document.querySelectorAll('section:not([hidden]) *, #tabs *, aside *').forEach(el => {
    const t = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim()).map(n => n.textContent.trim()).join(' '); if (!t) return;
    if (el.closest('button:disabled, [disabled], select:disabled')) return; const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return; const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return;
    if (parseFloat(cs.fontSize) < 1) return;
    let fg = parse(cs.color); if (!fg) return; let o = 1, e = el; while (e && e.nodeType === 1) { o *= +getComputedStyle(e).opacity; e = e.parentElement; }
    const bg = bgOf(el); fg = over({ ...fg, a: fg.a * o }, bg);
    const L1 = lum(fg), L2 = lum(bg), ratio = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05), fs = parseFloat(cs.fontSize), bold = +cs.fontWeight >= 700, large = fs >= 24 || (fs >= 18.66 && bold);
    if (ratio < (large ? 3 : 4.5)) out.push({ sel: el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.') : ''), text: t.slice(0, 30), ratio: Math.round(ratio * 100) / 100, fg: cs.color, bg: `rgb(${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)})` });
  });
  return out;
}"""
TABS = ["map", "people", "backlog", "retro", "cap", "bd", "leave", "log", "how"]


def scan_page(pg, tab):
    """failing texts on one page, after its open panels have finished fading in"""
    pg.evaluate(f"() => {{ tab = '{tab}'; show(); }}"); pg.wait_for_timeout(200)
    if tab == "bd": pg.evaluate("() => { bdView = 'person'; const n = Object.keys(BD[selOne].people)[0]; MATH.open.add(mkey('bd', n)); MATH.open.add(mkey('bd', 'Everyone')); renderBd(); }")
    if tab == "backlog": pg.evaluate("() => { document.querySelectorAll('[data-bko]').forEach((b, i) => { if (i < 3) b.click(); }); }")
    pg.wait_for_timeout(450); return pg.evaluate(JS)


if __name__ == "__main__":
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch(); c = b.new_context(viewport={"width": 1440, "height": 1000}, color_scheme="light"); c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','light')")
        pg = c.new_page(); pg.goto(URL); pg.wait_for_function("D.stories.length>0")
        for tab in TABS:
            res = scan_page(pg, tab); grp = collections.Counter((r["sel"], r["fg"], r["bg"], r["ratio"]) for r in res)
            print(f"== {tab}: {len(res)} failing texts")
            for (sel, fg, bg, ratio), n in grp.most_common(8): print(f"   {n:>3}  {ratio}  {sel}  {fg} on {bg}")
            bad += len(res)
        b.close()
    sys.exit(1 if bad else 0)
