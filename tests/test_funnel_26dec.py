"""26 Dec 2026 (Chetan): the Sprint funnel on Burndown Overall. Three discs (Committed, Started, Tasks closed) that never touch, with a legend that is always visible
(title, number, one plain line) and lights up together with its disc on hover or tap. Same numbers as Sprint success."""
import json
import pytest
from test_alignment import open_all

pytestmark = pytest.mark.guard


def overall(pg):
    pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_selector("#sfun", timeout=8000)


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (390, "light")])
def test_funnel_numbers_legend_and_hover(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme); overall(pg)
    items = json.loads(pg.get_attribute("#sfun", "data-items")); assert items[0]["t"] == "Committed" and len(items) == 3
    c, st, cl = (int(items[i]["v"]) for i in range(3)); assert c >= st >= cl >= 0
    assert pg.locator("#sfun .fnli").count() == 3 and pg.locator("#sfun .fdisc").count() == 3
    for i, it in enumerate(items):
        txt = pg.inner_text(f'#sfun .fnli[data-fi="{i}"]'); assert it["t"] in txt and str(it["v"]) in txt and it["s"][:12] in txt, txt      # always visible, no hover needed
    w = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc .ft')].reverse().map(e => e.getBoundingClientRect().width)")
    assert w[0] >= w[1] >= w[2], w
    for i in range(3):
        pg.locator(f"#sfun .fd{i}").hover(); pg.wait_for_timeout(120)
        assert pg.evaluate(f"document.querySelector('#sfun .fnli[data-fi=\"{i}\"]').classList.contains('on') && document.querySelector('#sfun .fd{i}').classList.contains('on')")
    pg.mouse.move(2, 2); pg.wait_for_timeout(150); assert pg.locator("#sfun .fnli.on").count() == 0
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    svg = pg.locator("#sfun .fnsvg").bounding_box(); leg = pg.locator("#sfun .fnleg").bounding_box(); box = pg.locator("#sfun").bounding_box()
    assert box["x"] <= svg["x"] and leg["x"] + leg["width"] <= box["x"] + box["width"] + 1
    if width < 760: assert leg["y"] >= svg["y"] + svg["height"] - 4, "on a phone the legend sits under the funnel"
    else: assert leg["x"] >= svg["x"] + svg["width"] - 4, "on a laptop the legend sits to the right of the funnel"


def test_discs_never_touch_each_other(ctx_factory, mock):
    """The cause of the overlap the owner saw: a wide disc's bottom curve ran into the top curve of the next one."""
    pg = open_all(ctx_factory, mock, 1440, "dark"); overall(pg)
    r = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => { const b = g.getBBox(), t = g.querySelector('.ft').getBBox(); return {top: b.y, bottom: b.y + b.height, fd: +g.dataset.fi, ty: t.y}; }).sort((a, b) => a.fd - b.fd)")
    for upper, lower in zip(r, r[1:]): assert upper["bottom"] <= lower["top"] - 4, (upper, lower)      # the upper disc ends at least 4 units above where the lower one begins
