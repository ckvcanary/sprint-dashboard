"""26 Dec 2026: in the light theme every column-heading bar must read as a bar (differ from the card under it) with AA ink;
the dark theme headings keep their values. Set SHOTS=<dir> to also save a screenshot of each page."""
import os
import pytest
from test_alignment import open_all
from test_ui_roles_25dec import go

pytestmark = pytest.mark.guard
TABS = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]

JS = """() => { const out = [];
  const rgb = s => { const m = s.match(/[\\d.]+/g).map(Number); return m.length > 3 && m[3] === 0 ? null : m.slice(0, 3); };
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const cr = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const surf = e => { for (let p = e.parentElement; p; p = p.parentElement) { const c = rgb(getComputedStyle(p).backgroundColor); if (c) return c; } return [255, 255, 255]; };
  document.querySelectorAll('thead th').forEach(th => {
    if (th.closest('[hidden],svg,#gtip,.tip,.mt,.gtip') || th.getBoundingClientRect().width === 0 || getComputedStyle(th.closest('thead')).display === 'none') return;
    if (!th.textContent.trim() && !th.querySelector('.sr')) return;
    const bg = rgb(getComputedStyle(th).backgroundColor), ink = rgb(getComputedStyle(th).color), sf = surf(th.closest('table'));
    out.push({ t: th.textContent.trim().slice(0, 24), bg, ink, bgs: bg ? cr(bg, sf) : 0, inkr: bg && ink ? cr(ink, bg) : 0, tbl: (th.closest('table').id || th.closest('table').className).slice(0, 24) }); });
  return out; }"""


@pytest.mark.parametrize("width", [1440, 390])
def test_light_headings_are_a_bar_with_readable_ink(ctx_factory, mock, width):
    pg = open_all(ctx_factory, mock, width, "light"); bad = []; n = 0
    for t in TABS:
        go(pg, t)
        if os.environ.get("SHOTS"): pg.screenshot(path=f"{os.environ['SHOTS']}/{t}-{width}.png", full_page=True)
        for h in pg.evaluate(JS):
            n += 1
            if h["bgs"] < 1.15 or h["inkr"] < 4.5: bad.append((t, h))
    assert n > 0 and not bad, bad[:6]


def test_dark_headings_are_unchanged(ctx_factory, mock):
    pg = open_all(ctx_factory, mock, 1440, "dark"); seen = set()
    for t in ["backlog", "cap", "bd", "docs"]:
        go(pg, t)
        for h in pg.evaluate(JS): seen.add(tuple(h["bg"] or ()))
    assert seen and all(max(c) < 90 for c in seen if c), seen    # neutral near-black family, no light slate bar
