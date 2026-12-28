"""QA round 5, fixer Q (27 Dec 2026): the epic (i) on User stories and Story points shows a Calculation from the epic's real stories (never an invented example),
a Backlog row with no `left` never prints 'undefined', and the Filter popover's Clear all is a neutral button with 8 px clearance from the window edge."""
import json, re
import pytest
from test_backlog import open_backlog
from test_coverage_views import cov_for, go
from test_info_tips import hover

pytestmark = pytest.mark.guard


def epic_with_points(pg, pts=(3, 5)):
    return pg.evaluate("""pts => { const k = Object.keys(E).find(e => D.stories.filter(s => s.epic === e && isShown(s.sprint)).length >= 2); if (!k) return null;
      D.stories.filter(s => s.epic === k && isShown(s.sprint)).forEach((s, i) => { s.sp = i < pts.length ? pts[i] : 0; }); openItem('e', k); return k; }""", list(pts))


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (390, "light"), (390, "dark")])
def test_q5_01_epic_info_shows_a_calculation_from_real_stories(ctx_factory, mock, width, scheme):
    pg = ctx_factory(width=width, scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    k = epic_with_points(pg); assert k, "the fixture holds an epic with two stories"; pg.wait_for_selector(".drawer.on")
    for lbl, want in (("User stories", "User stories"), ("Story points", "Epic total")):
        shown = {"Story points": "Total story points"}.get(lbl, lbl)      # 28 Dec: the epic's fact reads "Total story points" (earlier checkpoint)
        b = pg.locator(f".drawer.on .fact:has(span:text-is('{shown}')) .ibtn"); assert b.count() == 1
        t = hover(pg, b) if width == 1440 else None
        if t is None:
            b.click(); t = pg.locator("#gtip, .tip.on, .tippop").first
        x = t.inner_text(); assert "calculation" in x.lower() and "example" not in x.lower() and "Story A" not in x and "Story B" not in x, x
        assert k in x and want in x
        if lbl == "Story points": assert ("(3) + (5) = 8" in x or "(5) + (3) = 8" in x), x
        if lbl == "Story points": pg.wait_for_timeout(300); pg.screenshot(path=f"/private/tmp/claude-501/-Users-chetankumarverma-Desktop-Jira-Agent/21dd7634-2352-4deb-a34b-4ea8490899fe/scratchpad/q5-epic-{width}-{scheme}.png")
        pg.mouse.move(2, 2); pg.wait_for_timeout(150)


def test_q5_02_calculation_sum_is_exact_for_many_and_one_story(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    k = epic_with_points(pg, (1, 2)); rows = pg.evaluate("DRC = { key: '%s', ss: D.stories.filter(s => s.epic === '%s' && isShown(s.sprint)) }; calcFor('drsp').rows" % (k, k))
    tot = rows[-1][1]; nums = [int(n) for n in re.findall(r"\((\d+)\)", tot)]; assert sum(nums) == int(tot.split("=")[-1]) and nums == [1, 2], rows
    one = pg.evaluate("DRC.ss.forEach((s, i) => { s.sp = i === 0 ? 4 : 0; }); calcFor('drsp').rows"); assert one[-1] == ["Epic total", "4"], one
    none = pg.evaluate("DRC.ss.forEach(s => { s.sp = 0; }); calcFor('drsp')"); assert none is None      # no points: the box falls back to the labelled Example


@pytest.mark.parametrize("width", [1440, 390])
def test_q5_03_backlog_row_without_left_never_prints_undefined(ctx_factory, mock, width):
    pg = open_backlog(ctx_factory, mock, width=width)
    pg.evaluate("""() => { BK.items.forEach(i => { delete i.left; delete i.leftOn; }); (BK.outTasks || []).forEach(t => { delete t.left; delete t.leftOn; });
      renderBacklog(); }""")
    pg.wait_for_timeout(200); assert "undefined" not in pg.locator("#v-backlog").inner_text().lower()
    k = pg.evaluate("BK.items[0].k"); pg.evaluate("openBk('%s')" % k); pg.wait_for_selector(".drawer.on")
    t = pg.locator(".drawer.on").inner_text(); assert "undefined" not in t.lower() and "NaN" not in t
    pg.evaluate("closeD()"); pg.evaluate("renderBacklog()")
    pg.evaluate("BK.items[0].now = undefined; BK.items[0].tasks = BK.items[0].tasks || []; renderBacklog()")
    assert "undefined" not in pg.locator("#v-backlog").inner_text().lower()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width,touch", [(1440, False), (1024, False), (768, False), (390, True)])
def test_q5_04_clear_all_is_a_neutral_button_and_the_popover_clears_the_edge(ctx_factory, mock, width, touch, scheme):
    pg = ctx_factory(width=width, touch=touch, scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_function("D.stories.length > 0")
    c, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", c); go(pg, "docs"); pg.click("#cvfb"); pg.wait_for_selector("#cvpop:not([hidden])")
    a = pg.locator("#cvpop [data-cvclear]"); assert a.count() == 1 and "cvlink" not in (a.get_attribute("class") or "") and "btn" in a.get_attribute("class")
    d = pg.locator("#cvdone"); same = "(e) => { const s = getComputedStyle(e); return [s.borderTopStyle, s.borderTopWidth, s.minHeight, s.fontWeight, s.borderTopLeftRadius, s.color]; }"
    assert a.evaluate(same) == d.evaluate(same), (a.evaluate(same), d.evaluate(same))
    assert a.evaluate("e => getComputedStyle(e).textDecorationLine") == "none"
    r = pg.evaluate("(() => { const b = document.getElementById('cvpop').getBoundingClientRect(); return [b.left, innerWidth - b.right]; })()")
    assert r[0] >= 8 - .5 and r[1] >= 8 - .5, r
    pg.wait_for_timeout(500); pg.screenshot(path=f"/private/tmp/claude-501/-Users-chetankumarverma-Desktop-Jira-Agent/21dd7634-2352-4deb-a34b-4ea8490899fe/scratchpad/q5-filter-{width}-{scheme}.png")
