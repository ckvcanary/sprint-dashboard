"""QA round 4, fixer O (27 Dec 2026): N4-01 Leave selection survives focus and the anchor is neutral, N4-02/03 Guide highlight is the whole target and the card never covers it,
N4-04 one row rhythm in stacked cards, Q4-01 viewer Close (Esc), Q4-02 a story without tasks, Q4-03 one number format on the Capacity axis, P3 chart and legend details."""
import json
from pathlib import Path
import pytest

pytestmark = pytest.mark.guard
SRC = (Path(__file__).resolve().parent.parent / "template.html").read_text()
RPDF = (Path(__file__).resolve().parent.parent / "scripts" / "retro_pdf.py").read_text()


def leave_page(ctx_factory, mock, width=1440, scheme="light"):
    pg = ctx_factory(width=width, scheme=scheme)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": []}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("tab = 'leave'; show()"); pg.wait_for_selector("#lvcal"); pg.select_option("#lvme", "Aditi"); return pg


EDGE = "(el) => { const b = getComputedStyle(el, '::before'); return [b.borderTopWidth, b.borderTopStyle, b.borderTopColor, getComputedStyle(el).outlineStyle]; }"
ANCH = "(el) => { const b = getComputedStyle(el, '::after'); return [b.borderTopWidth, b.borderTopStyle, b.borderTopColor]; }"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_n4_01_a_clicked_day_keeps_its_selection_edge_after_focus(ctx_factory, mock, width, scheme):
    pg = leave_page(ctx_factory, mock, width, scheme)
    cells = pg.locator('#lvcal .lvd[data-d]:not([disabled])'); a, b = cells.nth(0), cells.nth(3)
    a.click()      # single click: focused and selected
    assert "sel" in a.get_attribute("class").split()
    w, st, col, out = a.evaluate(EDGE); assert (w, st) == ("2px", "solid"), (w, st, col, out)
    b.click()      # range click: the last clicked (focused) day must show its edge too
    for i in range(4):
        c = cells.nth(i); assert "sel" in c.get_attribute("class").split(), i
        w, st, _, _ = c.evaluate(EDGE); assert (w, st) == ("2px", "solid"), (i, w, st)
    # no blue anywhere on the marks
    for i in range(4):
        for js in (EDGE, ANCH):
            r = cells.nth(i).evaluate(js)
            assert "0, 0, 255" not in r[2] and "34, 81, 255" not in r[2], r


def test_n4_01_modifier_click_and_keyboard_selection_keep_the_edge(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); cells = pg.locator('#lvcal .lvd[data-d]:not([disabled])')
    cells.nth(0).click(); cells.nth(5).click(modifiers=["Meta"]); cells.nth(5).focus()
    for i in (0, 5):
        assert "sel" in cells.nth(i).get_attribute("class").split(), i
        assert cells.nth(i).evaluate(EDGE)[:2] == ["2px", "solid"], i
    pg.keyboard.press("Tab")      # moves focus off; selection stays drawn
    assert cells.nth(5).evaluate(EDGE)[:2] == ["2px", "solid"]


def test_n4_01_the_first_clicked_day_is_marked_neutral_not_blue(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); cells = pg.locator('#lvcal .lvd[data-d]:not([disabled])'); cells.nth(2).click(); pg.keyboard.press("Tab")
    anchor = pg.locator("#lvcal .lvd.anchor")
    if anchor.count():
        w, st, col = anchor.first.evaluate(ANCH); assert (w, st) == ("1px", "dashed") and "34, 81, 255" not in col, (w, st, col)
    assert ".lvd.anchor{outline" not in SRC and "var(--blue);outline-offset:-4px" not in SRC


def test_n4_01_source_selection_is_not_an_outline():
    assert ".lvd.sel::before{" in SRC and ".lvd.sel{outline" not in SRC


@pytest.mark.parametrize("width,height", [(1440, 900), (768, 1024)])
def test_n4_02_03_every_guide_step_highlights_its_whole_target_and_the_card_does_not_cover_it(ctx_factory, mock, width, height):
    pg = ctx_factory(width=width, height=height); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.click("#guidebtn"); pg.wait_for_selector("#gdp .gdsecs"); pg.click("[data-gd=all]"); bad = []
    n = pg.evaluate("GD.list.length")
    for i in range(n + 2):
        pg.wait_for_timeout(450)
        if pg.evaluate("!GD || GD.menu"): break
        r = pg.evaluate("""() => { const h = document.getElementById('gdh').getBoundingClientRect(), p = document.getElementById('gdp').getBoundingClientRect(), st = GUIDE[GD.list[GD.i]];
          const el = st.sel ? document.querySelector(st.sel) : null, e = el ? el.getBoundingClientRect() : null;
          const ov = !(p.bottom <= h.top || p.top >= h.bottom || p.right <= h.left || p.left >= h.right);
          return { t: st.t, hl: [h.left, h.top, h.width, h.height], ov, tw: e ? e.width : 0, hw: h.width, card: [p.left, p.top, p.width, p.height], vh: innerHeight, th: e ? e.height : 0, hh: h.height } }""")
        if r["tw"] and r["tw"] > 200 and r["hw"] < min(r["tw"], width - 12) - 40: bad.append(("narrow", r))
        if r["ov"] and r["hw"] > 0: bad.append(("covers", r))
        pg.keyboard.press("ArrowRight")
    assert not bad, bad[:3]


def test_n4_04_stacked_cards_have_one_row_rhythm(ctx_factory, mock):
    for w in (768, 390):
        pg = ctx_factory(width=w, height=900, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_timeout(500)
        for t in ("cap", "bd"):
            pg.evaluate(f"tab = '{t}'; show()"); pg.wait_for_timeout(500)
            gaps = pg.evaluate("""() => [...document.querySelectorAll('.fit tr.pcc')].filter(tr => tr.offsetParent && !tr.classList.contains('open')).map(tr => { const tds = [...tr.children].filter(t => t.offsetParent); return tds.slice(0, -1).map((t, i) => Math.round(tds[i + 1].getBoundingClientRect().top - t.getBoundingClientRect().top)); }).filter(g => g.length > 1)""")
            if len(gaps) > 1: assert all(g[1:] == gaps[0][1:] for g in gaps), (w, t, gaps)
    assert ".fit tbody tr:first-child:is(.pcc) td{padding-top:3px}" in SRC and "N4-04" in SRC


def test_q4_01_the_viewer_header_says_close_esc():
    assert 'id="rtvx" aria-label="Close the viewer">Close (Esc)</button>' in SRC


def test_q4_02_a_story_without_a_tasks_key_does_not_blank_the_pages(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("delete D.stories[0].tasks; D.stories[1].tasks = [null, ...D.stories[1].tasks]; teamOnly()")
    for t in ("cap", "bd", "people", "backlog", "map"):
        pg.evaluate(f"tab = '{t}'; show()"); pg.wait_for_timeout(250)
    assert not [e for e in pg.errors if "Cannot read" in e], pg.errors


def test_q4_03_capacity_axis_uses_the_same_format_as_the_bars(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("D.stories.forEach(s => { if (s.tasks.length) s.tasks[0].h = 1e9; }); tab = 'cap'; show()"); pg.wait_for_timeout(300)
    txt = pg.evaluate("[...document.querySelectorAll('#v-cap svg text')].map(t => t.textContent)")
    import re
    assert not [t for t in txt if re.fullmatch(r"\d{5,}", t)], txt
    assert any("," in t for t in txt)


def test_p3_chart_bands_share_one_orientation_and_legend_swatches_are_not_squares():
    assert "const rotAll = " in SRC and "rot = (rotAll || !fit(long))" in SRC
    assert "width:16px;height:8px;border-radius:4px" in SRC and "width:12px;height:12px}" not in SRC.split(".bdleg i{background:color-mix")[1][:260]
    assert ".rtmsg.why{color:var(--muted);font-style:normal}" in SRC
    assert "min-width:92px;text-align:center}" in SRC and ".stripkey{display:grid;grid-template-columns:1fr 1fr" in SRC


def test_p3_chart_bands_render_with_one_orientation(ctx_factory, mock):
    for w in (1440, 390):
        pg = ctx_factory(width=w, height=900); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
        pg.evaluate("tab = 'bd'; show()"); pg.evaluate("document.querySelector('[data-bdview=person]') && document.querySelector('[data-bdview=person]').click()"); pg.wait_for_timeout(500)
        o = pg.evaluate("[...document.querySelectorAll('g.bnd text')].map(t => /rotate/.test(t.getAttribute('transform') || '') ? 'rot' : 'flat')")
        assert len(set(o)) <= 1, (w, o)


def test_r4_pdf_verdict_panel_hugs_its_content_and_contents_has_a_number():
    assert "height:{BODY_H - 6}px;position:relative}}" not in RPDF and ".vnote{{margin-top:22px" in RPDF
    assert 'chrome("i", "CONTENTS", "Contents"' in RPDF
