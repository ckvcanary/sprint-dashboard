"""27 Dec 2026, package C (Chetan's wave 2): Burndown, Capacity, Scrum.
Sticky heading cut-out, funnel geometry, 'How this is worked out' on one line, the fixed verdict format, Logged in green,
and one subsection on one page (the leave table moved from Burndown to Capacity, Logged left the Capacity chart)."""
import re
import pytest


def open_bd(ctx_factory, mock, w=1440, scheme="light", person=False):
    pg = ctx_factory(width=w, height=900, scheme=scheme, touch=w < 700); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    pg.evaluate("goTab('bd')"); pg.wait_for_selector("#capov")
    if person: pg.evaluate("document.querySelector('[data-bdview=person]').click()"); pg.wait_for_selector("#tplan")
    return pg


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_open_scrum_headings_are_square_so_nothing_shows_through_their_corners(ctx_factory, mock, scheme):
    pg = ctx_factory(width=1440, height=900, scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    pg.evaluate("goTab('people')"); pg.wait_for_selector("#v-people .pe")
    pg.evaluate("document.querySelectorAll('#v-people .pe, #v-people .ps').forEach(e => e.open = true)")
    r = pg.evaluate("[...document.querySelectorAll('#v-people .pe[open]>summary, #v-people .ps[open]>summary')].map(s => [getComputedStyle(s).borderTopLeftRadius, getComputedStyle(s).borderTopRightRadius, getComputedStyle(s).backgroundColor, getComputedStyle(s).position])")
    assert r and all(x[0] == "0px" and x[1] == "0px" and x[3] == "sticky" for x in r), r
    assert all(x[2] not in ("rgba(0, 0, 0, 0)", "transparent") for x in r), "an opaque heading hides the rows that scroll under it"


@pytest.mark.parametrize("w,scheme", [(1440, "light"), (1440, "dark"), (1024, "dark")])
def test_funnel_bracket_ends_outside_the_panel_and_discs_keep_apart(ctx_factory, mock, w, scheme):
    pg = open_bd(ctx_factory, mock, w, scheme)
    for i in range(3):
        pg.locator(f"#sfun .fd{i}").hover(); pg.wait_for_timeout(700)
        g = pg.evaluate("""() => { const c = document.querySelector('#sfun .fbr circle').getBoundingClientRect(), p = document.querySelector('#sfun .fninfo').getBoundingClientRect(),
            ln = document.querySelector('#sfun .fbr path').getBoundingClientRect(), leg = document.querySelector('#sfun .fnleg').getBoundingClientRect();
            return {cr: c.right, cl: c.left, pl: p.left, pr: p.right, lnb: ln.bottom, lnt: ln.top, legl: leg.left, legr: leg.right, legt: leg.top, legb: leg.bottom}; }""")
        if g["cl"] >= g["pr"]: assert g["cl"] >= g["pr"] + 2, ("stacked layout (761 to 1100 px since 28 Dec): the dot runs down the gutter right of the panel, outside its border", g)
        else: assert g["cr"] <= g["pl"] - 2, ("the dot must sit outside the panel's border", g)
        assert not (g["lnt"] < g["legb"] and g["lnb"] > g["legt"] and g["cl"] < g["legr"] and g["cr"] > g["legl"]) or g["cr"] <= g["legl"], ("the line must not cross the legend", g)
    b = pg.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(g => { const b = g.getBBox(); return {t: b.y, b: b.y + b.height, fi: +g.dataset.fi}; }).sort((a, c) => a.fi - c.fi)")
    for up, lo in zip(b, b[1:]): assert lo["t"] - up["b"] >= 10, (up, lo)      # the 4 px lift and the 2 px edge never reach the next disc
    assert b[0]["t"] >= 6, "room above the first disc for its lift"


def test_funnel_phone_dot_is_outside_the_panel_and_not_clipped(ctx_factory, mock):
    pg = open_bd(ctx_factory, mock, 390, "dark")
    pg.evaluate("document.querySelector('#sfun').scrollIntoView({block:'center'})")
    pg.evaluate("document.querySelector('#sfun .fd1').dispatchEvent(new MouseEvent('click', {bubbles: true}))"); pg.wait_for_timeout(700)
    g = pg.evaluate("() => { const c = document.querySelector('#sfun .fbr circle').getBoundingClientRect(), p = document.querySelector('#sfun .fninfo').getBoundingClientRect(), f = document.querySelector('#sfun').getBoundingClientRect(); return {cl: c.left, cr: c.right, pr: p.right, fr: f.right, w: innerWidth}; }")
    assert g["cl"] >= g["pr"] + 1 and g["cr"] <= g["fr"] + .5 and g["cr"] <= g["w"], g


@pytest.mark.parametrize("w", [1440, 1280, 1101, 1024, 768])
@pytest.mark.parametrize("person", [False, True])
def test_how_this_is_worked_out_never_wraps(ctx_factory, mock, w, person):
    pg = open_bd(ctx_factory, mock, w, "light", person)
    r = pg.evaluate("""() => [...document.querySelectorAll('.calc li span')].map(s => { const cs = getComputedStyle(s), lh = parseFloat(cs.lineHeight) || 18; return {t: s.innerText.trim(), h: s.getBoundingClientRect().height, lh, over: s.scrollWidth > s.clientWidth + 1}; })""")
    assert r, "the box exists"
    for x in r: assert x["h"] < x["lh"] * 1.6 and not x["over"], ("one sentence, one line", x)


def test_how_this_is_worked_out_phone_has_no_horizontal_overflow(ctx_factory, mock):
    pg = open_bd(ctx_factory, mock, 390, "light")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_every_verdict_has_the_same_two_line_slot(ctx_factory, mock):
    pg = open_bd(ctx_factory, mock, 1440, "light", True)
    cells = pg.evaluate("[...document.querySelectorAll('#tplan td.vd')].map(td => [...td.querySelectorAll('.vsm > span')].map(s => s.className + '|' + s.innerText.trim()))")
    assert cells
    hrs = re.compile(r"^vs1\|(No estimate|All hours logged|No work left|No capacity left|[\d.]+ h not finished|Short by [\d.]+ h|[\d.]+ h to spare)$")
    for c in cells:
        assert len(c) == 2 and hrs.match(c[0]) and re.match(r"^vs2\|\d+ open · \d+ closed$", c[1]), c
        assert "logged" not in c[1] and "task" not in c[1]


def test_everyone_row_adds_up_the_people(ctx_factory, mock):
    pg = open_bd(ctx_factory, mock, 1440, "light", True)
    rows = pg.evaluate("[...document.querySelectorAll('#tplan tbody tr')].map(tr => { const m = (tr.querySelector('.vs2') || {}).innerText; return [tr.cells[0].innerText.trim(), m ? m.match(/\\d+/g).map(Number) : null]; }).filter(r => r[1])")
    people = [r for r in rows if r[0] != "Everyone"]; ev = [r for r in rows if r[0] == "Everyone"]
    assert ev, rows
    assert ev[0][1] == [sum(p[1][0] for p in people), sum(p[1][1] for p in people)], rows


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_logged_is_green_in_hours_by_person_chart_and_legend(ctx_factory, mock, scheme):
    pg = open_bd(ctx_factory, mock, 1440, scheme)
    r = pg.evaluate("""() => { const probe = v => { const e = document.createElement('i'); e.style.color = v; document.body.appendChild(e); const c = getComputedStyle(e).color; e.remove(); return c; };
        const keys = [...document.querySelectorAll('#v-bd .key span')].filter(s => /^Logged/.test(s.innerText.trim())).map(s => getComputedStyle(s.querySelector('i')).backgroundColor);
        const bars = [...document.querySelectorAll('#v-bd .gb svg rect')].map(x => getComputedStyle(x).fill);
        return {green: probe('var(--green)'), logged: probe('var(--logged)'), keys, bars}; }""")
    assert r["logged"] == r["green"] and r["keys"] == [r["green"]], r
    assert r["bars"].count(r["green"]) >= 1, r


def test_one_subsection_one_page(ctx_factory, mock):
    pg = open_bd(ctx_factory, mock, 1440, "light", True)
    assert pg.locator("#leavep").count() == 0, "Burndown no longer repeats the leave table (it sits on Capacity)"
    assert pg.locator("#tplan").count() == 1 and pg.locator("#tlog").count() == 1, "the owner's exception: both tables stay on Burndown"
    pg.evaluate("goTab('cap')"); pg.wait_for_selector("#v-cap .capl svg")
    assert pg.locator("#v-cap #leavep").count() == 1 and pg.locator("#leavecap").count() == 0, "leave days on Capacity, without a copy of the capacity table"
    n = pg.evaluate("document.querySelectorAll('#v-cap .capl svg rect[fill]').length"), pg.evaluate("MATH.cap.rows.length")
    assert n[0] == 2 * n[1], "capacity and original estimate only; Logged lives on Burndown"
    assert "logged" not in pg.inner_text("#v-cap .capl .key").lower()
