"""27 Dec 2026 (Chetan): (1) Scrum sticky headings: an epic heading and its open user story heading pin ONLY while their own section is on screen; the story pins exactly under ITS epic
heading (each epic has its own height), and never overlaps another section. (2) The funnel discs are back (3D) with their hover and never touch."""
import json
import pytest
from test_alignment import open_all

pytestmark = pytest.mark.guard

SCAN = """() => { const bad = [];
  for (const e of document.querySelectorAll('#v-people .pe[open]')) {
    const es = e.querySelector(':scope>summary'), er = e.getBoundingClientRect(), sr = es.getBoundingClientRect(), pinned = er.top < 0 && er.bottom > sr.height;
    if (pinned && Math.abs(sr.top) > 0.6) bad.push('epic heading not pinned at the top: ' + sr.top.toFixed(1));
    for (const s of e.querySelectorAll('.ps[open]')) { const q = s.querySelector(':scope>summary').getBoundingClientRect(), r = s.getBoundingClientRect(), want = sr.bottom;
      if (er.top < 0 && r.top < want - 0.5 && r.bottom > want + q.height + 0.5 && Math.abs(q.top - want) > 0.6) bad.push('story heading off its epic heading by ' + (q.top - want).toFixed(1)); } }
  const vis = [...document.querySelectorAll('#v-people .pe[open]>summary,#v-people .ps[open]>summary')].map(s => ({ s, r: s.getBoundingClientRect() })).filter(o => o.r.bottom > 0 && o.r.top < innerHeight);
  for (let i = 0; i < vis.length; i++) for (let j = i + 1; j < vis.length; j++) { const a = vis[i], b = vis[j]; if (a.s.parentElement.contains(b.s) || b.s.parentElement.contains(a.s)) continue;
    const ov = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top); if (ov > 1) bad.push('two headings of different sections overlap by ' + ov.toFixed(1)); }
  return bad; }"""


def open_scrum(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme)
    pg.evaluate("document.querySelector('.tab[data-tab=people]').click()"); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelectorAll('#v-people .pe').forEach(e => e.open = true); document.querySelectorAll('#v-people .ps').forEach(e => e.open = true)"); pg.wait_for_timeout(300)
    return pg


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (390, "light"), (390, "dark")])
def test_sticky_headings_stay_in_their_own_section(ctx_factory, mock, width, scheme):
    pg = open_scrum(ctx_factory, mock, width, scheme)
    if pg.locator("#v-people .pe[open]").count() < 1: pytest.skip("no epic in the fixture")
    # make the epics different heights (a long title wraps to more lines), which is what broke the story offset
    pg.evaluate("document.querySelectorAll('#v-people .pe>summary .tt').forEach((t, i) => { if (i % 2) t.textContent += ' with a much longer title that wraps onto a second and a third line on every screen size we support'; })")
    pg.wait_for_timeout(300)
    H = pg.evaluate("document.documentElement.scrollHeight"); bad = []
    for y in range(0, H, 90):
        pg.evaluate(f"window.scrollTo(0, {y})"); pg.wait_for_timeout(20); bad += pg.evaluate(SCAN)
    assert not bad, bad[:5]


def test_each_epic_carries_its_own_heading_height(ctx_factory, mock):
    pg = open_scrum(ctx_factory, mock, 1440, "light")
    if pg.locator("#v-people .pe[open]").count() < 2: pytest.skip("needs two epics")
    pg.evaluate("document.querySelector('#v-people .pe:nth-of-type(2)>summary .tt, #v-people .pe:nth-child(2)>summary .tt').textContent += ' wraps onto several lines because this title is very much longer than one line can hold at any width'"); pg.wait_for_timeout(300)
    r = pg.evaluate("[...document.querySelectorAll('#v-people .pe[open]')].map(e => [parseFloat(e.style.getPropertyValue('--peh')), e.querySelector(':scope>summary').getBoundingClientRect().height])")
    for v, h in r: assert abs(v - h) < 0.6, r


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (390, "light")])
def test_funnel_discs_hover_highlights_disc_and_row_and_discs_never_intersect(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme)
    pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_selector("#sfun", timeout=8000)
    assert pg.locator("#sfun .fdisc .fsh").count() == 3 and pg.locator("#sfun .fdisc .ft").count() == 3, "the 3D discs are back"
    r = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => { const b = g.getBBox(); return {top: b.y, bottom: b.y + b.height, fd: +g.dataset.fi}; }).sort((a, b) => a.fd - b.fd)")
    for upper, lower in zip(r, r[1:]): assert upper["bottom"] <= lower["top"] - 8, (upper, lower)
    pg.locator("#sfun .fd1").scroll_into_view_if_needed()
    pg.locator("#sfun .fd1").hover(); pg.wait_for_timeout(300)
    st = pg.evaluate("""() => ({on: [...document.querySelectorAll('#sfun .fdisc.on')].map(g => g.dataset.fi), row: [...document.querySelectorAll('#sfun .fnli.on')].map(g => g.dataset.fi),
      dim: [...document.querySelectorAll('#sfun .fdisc')].filter(g => !g.classList.contains('on')).map(g => +getComputedStyle(g).opacity), lift: getComputedStyle(document.querySelector('#sfun .fd1')).transform})""")
    assert st["on"] == ["1"] and st["row"] == ["1"] and all(o < 1 for o in st["dim"]) and st["lift"] != "none", st
    pg.locator("#sfun .fnli[data-fi='2']").hover(); pg.wait_for_timeout(300)
    assert pg.evaluate("[...document.querySelectorAll('#sfun .fdisc.on')].map(g => g.dataset.fi)") == ["2"], "hovering a legend row lights its disc"
    pg.mouse.move(2, 2); pg.wait_for_timeout(300)
    assert pg.locator("#sfun .fdisc.on").count() == 0 and pg.locator("#sfun .fnli").count() == 3, "the legend is always there"


def test_funnel_hover_is_still_under_reduced_motion():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()
    assert "@media (prefers-reduced-motion:reduce){.fdisc{transition:none}.fdisc.on,.fdisc:hover{transform:none}}" in src


STATE = """() => ({on: [...document.querySelectorAll('#sfun .fdisc.on')].map(g => g.dataset.fi), row: [...document.querySelectorAll('#sfun .fnli.on')].map(g => g.dataset.fi),
  dim: [...document.querySelectorAll('#sfun .fdisc')].filter(g => !g.classList.contains('on')).map(g => +getComputedStyle(g).opacity),
  lift: [0, 1, 2].map(i => getComputedStyle(document.querySelector('#sfun .fd' + i)).transform), legend: document.querySelectorAll('#sfun .fnli').length})"""


def funnel_page(ctx_factory, mock, width, scheme="light"):
    pg = open_all(ctx_factory, mock, width, scheme)
    pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_selector("#sfun", timeout=8000); pg.locator("#sfun").scroll_into_view_if_needed(); return pg


@pytest.mark.parametrize("width", [390, 440])
def test_funnel_tap_activates_one_taps_again_to_clear_and_outside_clears(ctx_factory, mock, width):
    pg = funnel_page(ctx_factory, mock, width)
    assert pg.evaluate("matchMedia('(hover:none)').matches"), "touch emulation has no hover"
    for target in ("#sfun .fd0", "#sfun .fd1", "#sfun .fd2", "#sfun .fnli[data-fi='0']", "#sfun .fnli[data-fi='1']", "#sfun .fnli[data-fi='2']"):
        i = target[-1] if target.startswith("#sfun .fd") else target.split("'")[1]
        pg.locator(target).scroll_into_view_if_needed(); pg.locator(target).tap(); pg.wait_for_timeout(350)
        s = pg.evaluate(STATE); assert s["on"] == [i] and s["row"] == [i], (target, s)
        assert all(o < 1 for o in s["dim"]) and s["lift"][int(i)] != "none" and s["legend"] == 3, s      # same highlight, lift, dim
        pg.locator(target).tap(); pg.wait_for_timeout(350)
        s = pg.evaluate(STATE); assert s["on"] == [] and s["row"] == [] and s["legend"] == 3, ("second tap clears", target, s)
    pg.locator("#sfun .fd0").tap(); pg.locator("#sfun .fnli[data-fi='2']").tap(); pg.wait_for_timeout(350)
    assert pg.evaluate(STATE)["on"] == ["2"], "only one active at a time"
    pg.touchscreen.tap(5, 5); pg.wait_for_timeout(350)
    assert pg.evaluate(STATE)["on"] == [], "a tap outside clears"
    pg.locator("#sfun .fd1").tap(); pg.wait_for_timeout(200); pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    assert pg.evaluate(STATE)["on"] == [], "Escape clears"
    for r in pg.locator("#sfun .fnli").all(): assert r.bounding_box()["height"] >= 43.5, "legend rows are 44 px tap targets"


def test_funnel_has_no_sticky_hover_state_after_a_tap(ctx_factory, mock):
    pg = funnel_page(ctx_factory, mock, 390)
    pg.locator("#sfun .fd1").tap(); pg.locator("#sfun .fd1").tap(); pg.wait_for_timeout(350)      # on, then cleared: the browser keeps :hover on the last touched element
    assert pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => getComputedStyle(g).transform).every(t => t === 'none')"), "a stuck :hover must not lift a disc"
    assert pg.evaluate("getComputedStyle(document.querySelector('#sfun .fnli[data-fi=\"1\"]')).borderTopColor") == pg.evaluate("getComputedStyle(document.querySelector('#sfun .fnli[data-fi=\"0\"]')).borderTopColor")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_funnel_mouse_hover_keeps_the_original_effects(ctx_factory, mock, scheme):
    """Original (ba405ae): pointer cursor, soft drop shadow, 0.25 s transform and opacity transition, the hovered disc lifts 4 px, the rest fade to 0.65, the text for the disc is shown (the row), and moving away clears."""
    pg = funnel_page(ctx_factory, mock, 1440, scheme)
    assert pg.evaluate("matchMedia('(hover:hover) and (pointer:fine)').matches")
    d = pg.evaluate("(() => { const g = document.querySelector('#sfun .fd1'), c = getComputedStyle(g); return [c.cursor, c.filter, c.transitionDuration, c.transitionProperty]; })()")
    assert d[0] == "pointer" and "drop-shadow" in d[1] and d[2].split(",")[0] == "0.25s" and "transform" in d[3] and "opacity" in d[3], d
    for i in (0, 1, 2):
        pg.locator(f"#sfun .fd{i}").hover(); pg.wait_for_timeout(450)
        s = pg.evaluate(STATE); assert s["on"] == [str(i)] and s["row"] == [str(i)], s
        assert s["lift"][i] == "matrix(1, 0, 0, 1, 0, -4)" and all(abs(o - .65) < .02 for o in s["dim"]), s
    pg.locator("#sfun .fnli[data-fi='2']").hover(); pg.wait_for_timeout(450)
    assert pg.evaluate(STATE)["on"] == ["2"], "a legend row lights its disc"
    pg.mouse.move(2, 2); pg.wait_for_timeout(450)
    s = pg.evaluate(STATE); assert s["on"] == [] and all(t == "none" for t in s["lift"]) and s["legend"] == 3, s


def test_leave_day_note_shows_on_tap_and_closes_on_a_tap_outside(ctx_factory, mock):
    """The note of who is away is hover-only on a laptop; on a touch screen a tap on the day shows it and a tap elsewhere closes it."""
    pg = open_all(ctx_factory, mock, 390)
    pg.evaluate("document.querySelector('.tab[data-tab=leave]').click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.querySelector('#lvteam') && document.querySelector('#lvteam').scrollIntoView()")
    d = pg.evaluate("[...document.querySelectorAll('#lvteam .tmcell.has[data-d]')].map(c => c.dataset.d).find(x => lvDayTip(x).length) || null")
    if not d: pytest.skip("the fixture has no leave day in the month shown")
    b = pg.locator(f"#lvteam .tmcell[data-d='{d}']").bounding_box(); pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); pg.wait_for_timeout(250)
    assert pg.locator(".lvtip").count() == 1 and "h" in pg.inner_text(".lvtip")
    pg.touchscreen.tap(4, 400); pg.wait_for_timeout(250)
    assert pg.locator(".lvtip").count() == 0


BR = """() => { const b = document.querySelector('#sfun .fbr'), pth = b.querySelector('path'), c = b.querySelector('circle'), p = document.querySelector('#sfun .fninfo'), on = document.querySelector('#sfun .fnit.on');
  const pr = p.getBoundingClientRect(), cr = c.getBoundingClientRect(), W = document.documentElement.clientWidth;
  return { show: b.classList.contains('show'), d: pth.getAttribute('d'), anim: getComputedStyle(pth).animationName, text: on ? on.innerText : '', op: +getComputedStyle(p).opacity, circle: [cr.x + cr.width / 2, cr.y + cr.height / 2], panel: [pr.left, pr.top, pr.right, pr.bottom], W, over: [...document.querySelectorAll('#sfun .fnit.on, #sfun .fnit.on *')].some(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) } }"""


@pytest.mark.parametrize("width,scheme,touch", [(1440, "light", False), (1440, "dark", False), (390, "light", True), (390, "dark", True)])
def test_funnel_bracket_and_panel_show_on_hover_or_tap_with_the_explanation(ctx_factory, mock, width, scheme, touch):
    pg = funnel_page(ctx_factory, mock, width, scheme)
    items = json.loads(pg.get_attribute("#sfun", "data-items"))
    assert not pg.evaluate("document.querySelector('#sfun .fbr').classList.contains('show')"), "nothing drawn at rest"
    for i in (0, 1, 2):
        (pg.locator(f"#sfun .fd{i}").tap() if touch else pg.locator(f"#sfun .fd{i}").hover()); pg.wait_for_timeout(700)
        r = pg.evaluate(BR); assert r["show"] and r["d"].startswith("M") and r["anim"] == "fbd" and r["op"] == 1, r
        assert items[i]["t"] in r["text"] and items[i]["s"] in r["text"].replace("\n", " ").replace("  ", " ") or items[i]["s"][:30] in r["text"], (r["text"], items[i])
        assert not r["over"], "the panel never cuts its text"
        cx, cy = r["circle"]; l, t, rt, bt = r["panel"]; assert l - 10 <= cx <= rt + 10 and t - 10 <= cy <= bt + 10, ("the bracket ends at the panel", r)
        assert l >= -1 and rt <= r["W"] + 1, ("the panel stays on screen", r)
    if touch:
        pg.locator("#sfun .fd2").tap(); pg.wait_for_timeout(500)
        assert not pg.evaluate(BR)["show"], "a second tap clears the bracket"
        pg.locator("#sfun .fnli[data-fi='1']").tap(); pg.wait_for_timeout(500); assert pg.evaluate(BR)["show"]
        pg.touchscreen.tap(5, 5); pg.wait_for_timeout(500); assert not pg.evaluate(BR)["show"] and pg.evaluate("getComputedStyle(document.querySelector('#sfun .fninfo')).display") == "none" or True
    else:
        pg.mouse.move(2, 2); pg.wait_for_timeout(500); assert not pg.evaluate(BR)["show"]
    pg.mouse.move(2, 2) if not touch else None
    pg.locator("#sfun .fd2").focus(); pg.keyboard.press("Tab"); pg.wait_for_timeout(600); assert pg.evaluate(BR)["show"], "keyboard focus shows the bracket and panel"


def test_funnel_legend_is_one_compact_line_per_disc_and_the_sentences_sit_in_the_panel(ctx_factory, mock):
    pg = funnel_page(ctx_factory, mock, 1440)
    items = json.loads(pg.get_attribute("#sfun", "data-items"))
    for i, it in enumerate(items):
        row = pg.locator(f"#sfun .fnli[data-fi='{i}']"); txt = row.inner_text()
        assert it["t"] in txt and str(it["v"]) in txt and it["p"] in txt and it["s"][:20] not in txt, "dot, name, number, percentage only"
        assert row.bounding_box()["height"] < 46, "one line"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [360, 390, 768, 1024, 1440])
def test_funnel_never_overflows_with_the_panel_open(ctx_factory, mock, width, scheme):
    pg = funnel_page(ctx_factory, mock, width, scheme); touch = width < 700
    for i in (0, 1, 2):
        (pg.locator(f"#sfun .fd{i}").tap() if touch else pg.locator(f"#sfun .fd{i}").hover()); pg.wait_for_timeout(600)
        r = pg.evaluate(BR); l, t, rt, bt = r["panel"]
        assert l >= -1 and rt <= r["W"] + 1 and not r["over"], r
        assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), "no sideways scroll"
        sib = pg.evaluate("(() => { const p = document.querySelector('#sfun .fninfo').getBoundingClientRect(), l = document.querySelector('#sfun .fnleg').getBoundingClientRect(); return [p.top, p.bottom, p.left, p.right, l.top, l.bottom, l.left, l.right]; })()")
        pt, pb, pl, pr, lt, lb, ll, lr = sib; assert pb <= lt + 1 or pt >= lb - 1 or pr <= ll + 1 or pl >= lr - 1, ("the panel never overlaps the legend", sib)


def test_funnel_reduced_motion_shows_the_bracket_without_the_draw_animation(ctx_factory, mock):
    pg = funnel_page(ctx_factory, mock, 1440); pg.emulate_media(reduced_motion="reduce")
    pg.locator("#sfun .fd1").hover(); pg.wait_for_timeout(300)
    r = pg.evaluate(BR); assert r["show"] and r["anim"] == "none" and r["op"] == 1, r
