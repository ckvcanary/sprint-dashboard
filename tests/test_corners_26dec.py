"""26 Dec 2026 night: no square background pokes out of a rounded corner. Two checks:
 - the corner_clip audit (geometry: a painting child inside a parent's corner must be rounded as much as the parent, or the parent clips)
 - pixels: just outside the arc of every rounded, bordered box the screenshot must show what is behind the box, never a child's fill
And edges: a card, its heading bar, its rows and its footer share the same left and right x within 0.5 px."""
import io, sys, pathlib
import pytest
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A
from test_table_shell_26dec import rich_page, visit

pytestmark = pytest.mark.guard

BOXES = """() => { const out = [];
  document.querySelectorAll('section[id^=v-]:not([hidden]) *').forEach(e => { if (e.closest('svg,[hidden],#gtip')) return; const c = getComputedStyle(e); const r = e.getBoundingClientRect();
    const rad = parseFloat(c.borderTopLeftRadius) || 0; if (rad < 8 || r.width < 40 || r.height < 30 || !(parseFloat(c.borderTopWidth) >= 1) || c.visibility === 'hidden') return;
    if (['TR', 'TD', 'TH'].includes(e.tagName) || c.position === 'sticky') return;
    const hit = (x, y) => { const q = document.elementFromPoint(x, y); return !!q && e.contains(q); }, d = Math.max(1, rad * 0.15 | 0), eff = Math.min(rad, r.width / 2, r.height / 2) * 0.146;
    const ok = [hit(r.left + eff + 4, r.top + eff + 4), hit(r.right - eff - 4, r.top + eff + 4), hit(r.right - eff - 4, r.bottom - eff - 4), hit(r.left + eff + 4, r.bottom - eff - 4)];      /* another box (a fixed bar, a popover) on top of the corner: not a test */
    out.push({ ok, n: (e.id ? '#' + e.id : '') + '.' + String(e.className).split(' ')[0], x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, r: rad,
      rs: [c.borderTopLeftRadius, c.borderTopRightRadius, c.borderBottomRightRadius, c.borderBottomLeftRadius].map(v => parseFloat(v) || 0), shadow: c.boxShadow !== 'none' }); });
  return out.slice(0, 160); }"""


def corner_pixels(im, b):
    bad = []; W, H = im.size
    for k, (cx, cy, sx, sy) in enumerate([(b["x"], b["y"], 1, 1), (b["x"] + b["w"], b["y"], -1, 1), (b["x"] + b["w"], b["y"] + b["h"], -1, -1), (b["x"], b["y"] + b["h"], 1, -1)]):
        r = min(b["rs"][k], b["w"] / 2, b["h"] / 2)
        if not b["ok"][k]: continue
        if r < 8: continue
        d = max(1, int(r * (1 - 0.7071) * 0.5)); ox, oy = int(round(cx - sx * 3)), int(round(cy - sy * 3)); px, py = int(round(cx + sx * d)) - (1 if sx < 0 else 0), int(round(cy + sy * d)) - (1 if sy < 0 else 0)
        if not (0 <= ox < W and 0 <= oy < H and 0 <= px < W and 0 <= py < H): continue
        out, inn = im.getpixel((ox, oy)), im.getpixel((px, py)); dx, dy = int(round(cx + sx * (r + 8))) - (1 if sx < 0 else 0), int(round(cy + sy * (r + 8))) - (1 if sy < 0 else 0)
        if not (0 <= dx < W and 0 <= dy < H): continue
        deep = im.getpixel((dx, dy))      # a fill that leaks out of the corner has the colour of the box's inside; a shadow does not
        if max(abs(a - c) for a, c in zip(inn, out)) > 16 and max(abs(a - c) for a, c in zip(inn, deep)) <= 6: bad.append((b["n"], k, inn, out, deep))
    return bad


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_no_square_fill_shows_outside_a_rounded_corner(ctx_factory, mock, width, scheme):
    pg = rich_page(ctx_factory, mock, width, scheme); tested = 0; bad = []; geo = []
    for t in visit(pg):
        geo += [(t, x) for x in A.run_page(pg, only=["corner_clip"])["corner_clip"][1]]
        H = pg.evaluate("document.documentElement.scrollHeight"); pg.set_viewport_size({"width": width, "height": min(max(H, 600), 9000)}); pg.wait_for_timeout(200)
        boxes = pg.evaluate(BOXES)
        if not boxes: continue
        im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        for b in boxes:
            tested += 1; bad += [(t,) + x for x in corner_pixels(im, b)]
    assert not geo, geo[:6]
    assert tested > 40 and not bad, (tested, bad[:6])


def test_the_scrum_epic_and_story_cards_follow_each_others_corners(ctx_factory, mock):
    pg = rich_page(ctx_factory, mock, 1440, "light"); list(visit(pg))
    m = pg.evaluate("""() => [...document.querySelectorAll('#v-people .pe, #v-people .ps')].filter(e => e.open).map(e => { const c = getComputedStyle(e), body = e.querySelector(':scope > .pbody, :scope > .ptasks'); const b = body && getComputedStyle(body);
      return { cls: e.className, clip: c.overflowX, outer: parseFloat(c.borderBottomRightRadius), inner: b ? parseFloat(b.borderBottomRightRadius) : null }; })""")
    assert m and all(x["clip"] != "visible" and (x["inner"] is None or x["inner"] >= x["outer"] - 1.5) for x in m), m


@pytest.mark.parametrize("width", [1440, 1024])
def test_card_bar_rows_and_footer_share_one_left_and_right_edge(ctx_factory, mock, width):
    pg = rich_page(ctx_factory, mock, width, "light"); bad = []
    for t in visit(pg):
        bad += [(t, x) for x in pg.evaluate("""() => { const out = [];
          document.querySelectorAll('table').forEach(tb => { if (!tb.tHead || tb.closest('[hidden],#gtip') || tb.getBoundingClientRect().width === 0 || getComputedStyle(tb.tHead).display === 'none') return;
            const h = tb.tHead.getBoundingClientRect(), tr = tb.tBodies[0] ? [...tb.tBodies[0].rows].filter(r => r.getBoundingClientRect().width > 0) : [];
            const wrap = tb.parentElement, cs = getComputedStyle(wrap), bw = parseFloat(cs.borderLeftWidth) || 0, w = wrap.getBoundingClientRect();
            tr.slice(0, 8).forEach(r => { const q = r.getBoundingClientRect(); if (Math.abs(q.left - h.left) > .5 || Math.abs(q.right - h.right) > .5) out.push(String(tb.className) + ' row ' + q.left.toFixed(1) + '..' + q.right.toFixed(1) + ' vs bar ' + h.left.toFixed(1) + '..' + h.right.toFixed(1)); });
            if (bw > 0 && cs.overflowX !== 'visible' && parseFloat(cs.borderTopLeftRadius) > 0 && tb.scrollWidth <= wrap.clientWidth + 1 && (Math.abs(h.left - (w.left + bw)) > .5 || Math.abs(h.right - (w.right - bw)) > .5)) out.push(String(tb.className) + ' bar ' + h.left.toFixed(1) + '..' + h.right.toFixed(1) + ' vs shell inside ' + (w.left + bw).toFixed(1) + '..' + (w.right - bw).toFixed(1)); });
          return out; }""")]
    assert not bad, bad[:6]


def test_both_checks_catch_a_planted_square_patch_in_a_corner(ctx_factory, mock):
    """vacuity: plant the owner's white patch (a square fill in the bottom right corner of a rounded card) and both checks must go red"""
    pg = rich_page(ctx_factory, mock, 1440, "light"); list(visit(pg)); pg.evaluate("tab = 'cap'; show();"); pg.wait_for_timeout(200)
    pg.evaluate("() => { const p = document.querySelector('#v-cap .panel'); p.style.position = 'relative'; p.style.overflow = 'visible'; const d = document.createElement('div'); d.style.cssText = 'position:absolute;right:0;bottom:0;width:40px;height:40px;background:#f0f'; d.id = 'planted'; p.appendChild(d); }")
    geo = A.run_page(pg, only=["corner_clip"])["corner_clip"]
    assert geo[1] and any("planted" in x for x in geo[1]), geo
    H = pg.evaluate("document.documentElement.scrollHeight"); pg.set_viewport_size({"width": 1440, "height": min(max(H, 600), 9000)}); pg.wait_for_timeout(200)
    im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
    hits = [x for b in pg.evaluate(BOXES) if b["n"].endswith("panel") for x in corner_pixels(im, b)]
    assert hits, "the pixel check missed a planted magenta patch"
