"""26 Dec 2026 (Chetan): the Sprint funnel on Burndown Overall. Committed tasks, Started, Delivered tasks, Delivered of committed.
Same numbers as the Sprint success widget; disc width follows the count; info line on hover, below the funnel on a phone."""
import json
import pytest
from test_alignment import open_all

pytestmark = pytest.mark.guard


def overall(pg):
    pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_selector("#sfun", timeout=8000)


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (390, "light")])
def test_funnel_numbers_widths_and_hover(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme); overall(pg)
    items = json.loads(pg.get_attribute("#sfun", "data-items")); assert items[0]["t"] == "Tasks committed" and len(items) == 4
    c, st, cl = (int(items[i]["v"]) for i in range(3)); assert c >= st >= cl >= 0
    assert items[3]["t"] == "Tasks still open" and items[3]["v"] == c - cl, "the last disc is what stayed open: committed minus delivered"
    w = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc .ft')].reverse().map(e => e.getBoundingClientRect().width)")
    assert w[0] >= w[1] >= w[2] >= w[3] - 0.5, w
    for i in range(4):
        pg.locator(f"#sfun .fd{i}").hover(); pg.wait_for_timeout(120)
        assert items[i]["t"] in pg.inner_text("#sfun .fninfo") and str(items[i]["v"]) in pg.inner_text("#sfun .fninfo")
    box = pg.locator("#sfun").bounding_box(); info = pg.locator("#sfun .fninfo").bounding_box(); svg = pg.locator("#sfun .fnsvg").bounding_box()
    assert box["x"] <= svg["x"] and svg["x"] + svg["width"] <= box["x"] + box["width"] + 1
    if width < 640: assert info["y"] >= svg["y"] + svg["height"] - 4, "on a phone the details sit under the funnel"
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    pg.mouse.move(2, 2); pg.wait_for_timeout(150); assert pg.inner_text("#sfun .fninfo").strip() == ""
