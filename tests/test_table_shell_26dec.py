"""26 Dec 2026 night: one table system and one focus ring, on every page, both themes, desktop and phone.
 - every heading bar has the same left and right edge as its rows, a square bottom, one rule, no side border, no see-through cell
 - the label and its (i) share one centre (within 1.5 px) and the (i) is 16 px
 - no computed blue border or ring on a select or text box after a mouse click; a keyboard focus shows one 2 px neutral ring
 - the bar is one surface: no seam pixel between two headings (checked on a screenshot)"""
import io, sys, pathlib
import pytest
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A
from test_alignment import open_all
from test_ui_roles_25dec import go
from test_coverage_views import cov_for

pytestmark = pytest.mark.guard
TABS = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]
RT_FILES = "RT.files = [{id:'a1', name:'Sprint25_Retrospective_20261226_2127', sprint:'S25', by:'Chetan', at:'2026-12-26T15:57:00Z', size:180000, src:'gen'},{id:'a2', name:'Sprint24_Retro', sprint:'S24', by:'Rushikesh', at:'2026-12-20T15:57:00Z', size:90000, src:'up'}]; RT.loaded = true;"


def rich_page(ctx_factory, mock, width, scheme):
    """the app with coverage rows and retrospective files loaded, so every table has data"""
    pg = open_all(ctx_factory, mock, width, scheme)
    pg.evaluate(RT_FILES); c, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", c)
    return pg


def visit(pg):
    for t in TABS:
        go(pg, t)
        if t == "people": pg.evaluate("document.querySelectorAll('#v-people details').forEach(d => d.open = true)")
        yield t


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_every_table_shell_and_focus_ring_passes_the_audits(ctx_factory, mock, width, scheme):
    pg = rich_page(ctx_factory, mock, width, scheme); bad = []; seen = {"table_shell": 0, "focus_blue": 0}
    for t in visit(pg):
        for aid, (n, b) in A.run_page(pg, only=["table_shell", "focus_blue"]).items():
            seen[aid] += max(n, 0); bad += [(t, aid, x) for x in b]
    assert not bad, bad[:8]
    if width > 720: assert seen["table_shell"] >= (12 if width >= 1280 else 3), seen      # the audit really looked at the tables
    assert seen["focus_blue"] >= 8, seen


def seam_report(pg):
    """for each table with a heading bar: the screen x of every boundary between two headings and the bar's top and bottom"""
    return pg.evaluate("""() => [...document.querySelectorAll('table')].filter(t => t.tHead && t.getBoundingClientRect().width > 0 && !t.closest('[hidden]') && getComputedStyle(t.tHead).display !== 'none').map(t => {
      const ths = [...t.tHead.querySelectorAll('th')], r = t.tHead.getBoundingClientRect(), y = Math.round(r.top + scrollY);
      return { cls: String(t.className).slice(0, 20), top: y + 3, bottom: Math.round(r.bottom + scrollY) - 4, xs: ths.slice(1).map(th => Math.round(th.getBoundingClientRect().left + scrollX)), left: Math.round(r.left + scrollX) + 14, right: Math.round(r.right + scrollX) - 14 }; })"""
    )


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_heading_bar_is_one_surface_with_no_seam_pixel(ctx_factory, mock, scheme):
    pg = rich_page(ctx_factory, mock, 1440, scheme); checked = 0; bad = []
    for t in visit(pg):
        reps = seam_report(pg)
        if not reps: continue
        im = Image.open(io.BytesIO(pg.screenshot(full_page=True))).convert("RGB")
        for r in reps:
            for yy in (r["top"], r["bottom"]):
                ref = im.getpixel((r["left"], yy))
                for x in r["xs"]:
                    for dx in (-1, 0, 1):
                        px = im.getpixel((x + dx, yy)); checked += 1
                        if max(abs(a - b) for a, b in zip(px, ref)) > 3: bad.append((t, r["cls"], x + dx, yy, px, ref))
    assert checked > 60 and not bad, (checked, bad[:6])


def test_the_mouse_never_leaves_a_blue_border_on_the_filter_dropdowns(ctx_factory, mock):
    pg = rich_page(ctx_factory, mock, 1440, "light"); go(pg, "docs"); pg.click("#cvfb"); pg.wait_for_selector("#cvpop:not([hidden])")
    # 28 Dec 2026: the real <select> is hidden behind an inline list button (.lbb); the mouse opens the button, and the button must keep no blue border or ring
    sel = pg.locator("#cvpop .lbb").first; sel.click(); pg.keyboard.press("Escape"); pg.wait_for_timeout(80)
    st = pg.evaluate("() => { const s = document.querySelector('#cvpop .lbb'), c = getComputedStyle(s); return { os: c.outlineStyle, ow: c.outlineWidth, bc: c.borderTopColor, mouse: document.documentElement.dataset.input }; }")
    assert st["mouse"] == "mouse" and (st["os"] == "none" or st["ow"] == "0px"), st
    m = [int(v) for v in st["bc"].replace("rgb(", "").replace(")", "").replace("rgba(", "").split(",")[:3]]
    assert not (m[2] >= m[0] + 50 and m[2] >= m[1] + 20), st
    pg.keyboard.press("Tab"); pg.keyboard.press("Shift+Tab"); pg.wait_for_timeout(80)
    k = pg.evaluate("() => { const e = document.activeElement, c = getComputedStyle(e); return { tag: e.tagName, os: c.outlineStyle, ow: c.outlineWidth, oc: c.outlineColor }; }")
    assert k["os"] == "solid" and k["ow"] == "2px", k


def test_the_retrospective_file_row_never_breaks_a_name_or_a_word(ctx_factory, mock):
    for width in (1440, 1024):
        pg = rich_page(ctx_factory, mock, width, "light"); go(pg, "retro")
        m = pg.evaluate("""() => { const t = document.querySelector('.rtt'), b = t.querySelector('.bkopen'), by = t.querySelector('td:nth-child(2)'), add = t.querySelector('td:nth-child(3)'), sz = t.querySelector('td:nth-child(4)');
          const lines = e => { const r = document.createRange(); r.selectNodeContents(e); const ts = [...r.getClientRects()].map(x => x.top).sort((a, b) => a - b); let n = 0, last = -99; ts.forEach(v => { if (v - last > 4) n++; last = v; }); return n; };
          return { title: b.title, oneline: [lines(by), lines(sz)], nameLines: lines(b), addLines: lines(add), clipped: b.scrollWidth > b.clientWidth, ell: getComputedStyle(b).textOverflow, text: b.textContent }; }""")
        assert m["title"].endswith(".pdf") and m["oneline"] == [1, 1] and m["ell"] != "ellipsis", (width, m)      # QA9 (28 Dec 2026, owner rule): the file name is never cut with '...', it wraps at an underscore
        if width >= 1180: assert m["addLines"] == 1 and not m["clipped"], (width, m)
