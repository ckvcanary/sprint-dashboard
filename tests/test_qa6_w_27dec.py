"""QA6-W (27 Dec 2026, Chetan: "too many text statements", "same role, same size", "I have OCD with alignment").
Cleanup pass: the Guide is one short sentence per step on the final pages; the Guide menu buttons are one role; every overlay has equal, unclipped buttons;
a maximized ticket panel starts where the content starts; the Leave chip row keeps +N at its end."""
import pathlib, re, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A
from test_qa1_visual_26dec import site, go           # noqa: F401  (site is a fixture)
from test_qa6_u_27dec import cal, MEASURE

pytestmark = pytest.mark.guard
SRC = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()
STEPS = "GUIDE.map(s => ({ sel: s.sel || '', t: s.t, x: s.x, tab: s.tab || '', sec: s.sec }))"


def test_w1_every_guide_step_is_one_short_sentence(page):
    g = page.evaluate(STEPS); assert len(g) >= 30
    for s in g:
        assert len(re.findall(r"[.!?](?:\s|$)", s["x"])) == 1 and s["x"].endswith("."), s
        assert len(s["x"]) <= 95 and len(s["t"]) <= 48, s
    assert sum(len(s["x"]) for s in g) / len(g) <= 62, "short on average"


def test_w2_the_guide_describes_the_final_pages(page):
    g = page.evaluate(STEPS); by = {s["sel"]: s for s in g}; txt = " ".join(s["t"] + " " + s["x"] for s in g)
    for old in (".bkbar", "#bchk", "#lvlist", ".flow", "#fsbtn"): assert old not in by, "a step still points at a part that no longer exists: " + old
    assert "#bkfb" in by and "Filter" in by["#bkfb"]["t"]
    docs = by["#v-docs .pplstats, #v-docs .empty:not(.dgnote)"]["x"]
    for n in ("Story has a document", "Epic has a document", "Not required", "No document"): assert n in docs
    assert "asks your name" in by["#rtup"]["x"] and "name" not in by["#rtgen"]["x"].lower()
    assert "maximize" in by[".pdet"]["x"].lower() and "headings stay in view" in by[".pplbar2"]["x"]
    assert "Names" in by["#lvteam"]["x"] and "Seven short steps" in by[".cxhero"]["x"] and "#sfun" in by
    assert not re.search(r"\b(upload|board check|pause)\b", txt, re.I)


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width,height,touch", [(1440, 900, False), (768, 1024, False), (390, 844, True)])
def test_w3_every_step_has_a_visible_target_and_the_card_never_covers_it(ctx_factory, mock, width, height, touch, scheme):
    pg = ctx_factory(width=width, height=height, scheme=scheme, touch=touch); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("startGuide(); guideStart(GSEC.map(x => x[0]), true)"); bad = []; seen = 0
    for _ in range(60):
        pg.wait_for_timeout(300)
        if pg.evaluate("!GD || GD.menu"): break
        r = pg.evaluate("""() => { const h = document.getElementById('gdh').getBoundingClientRect(), p = document.getElementById('gdp').getBoundingClientRect(), st = GUIDE[GD.list[GD.i]], mid = /mid/.test(document.getElementById('gdp').className);
          const sel = (isNarrow() && st.sn) ? st.sn : st.sel, el = sel ? document.querySelector(sel) : null, e = el ? el.getBoundingClientRect() : null;
          return { t: st.t, opt: !!st.opt, mid, hw: h.width, hh: h.height, vis: !!e && e.width > 0 && e.height > 0, ov: !(p.bottom <= h.top || p.top >= h.bottom || p.right <= h.left || p.left >= h.right), inside: p.left >= 0 && p.top >= 0 && p.right <= innerWidth && p.bottom <= innerHeight }; }""")
        seen += 1
        if not r["inside"]: bad.append(("card off screen", r))
        if not r["mid"]:
            if not r["vis"] or r["hw"] < 20: bad.append(("no visible target", r))
            if r["ov"]: bad.append(("card covers the target", r))
        elif not r["opt"]: bad.append(("a required step lost its target", r))
        pg.keyboard.press("ArrowRight")
    assert seen >= 25 and not bad, (seen, bad[:3])


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width,height,touch", [(1440, 900, False), (768, 1024, False), (390, 844, True)])
def test_w4_guide_menu_buttons_are_one_role_same_height_and_width_and_flush_with_the_list(ctx_factory, mock, width, height, touch, scheme):
    pg = ctx_factory(width=width, height=height, scheme=scheme, touch=touch); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("startGuide()"); pg.wait_for_selector("#gdp .gdsecs"); pg.wait_for_timeout(150)
    r = pg.evaluate("""() => { const b = [...document.querySelectorAll('#gdp .gdb [data-gd]')].map(e => e.getBoundingClientRect()), l = document.querySelector('#gdp .gdsecs').getBoundingClientRect(), p = document.getElementById('gdp').getBoundingClientRect();
      return { n: b.length, h: b.map(x => Math.round(x.height * 10) / 10), w: b.map(x => Math.round(x.width * 10) / 10), left: b[0].left - l.left, right: l.right - b[b.length - 1].right, top: b.map(x => Math.round(x.top)), inside: b.every(x => x.left >= p.left && x.right <= p.right) }; }""")
    assert r["n"] == 2 and len(set(r["h"])) == 1 and r["h"][0] >= 36 and abs(r["w"][0] - r["w"][1]) <= 1, r
    assert abs(r["left"]) <= 1 and abs(r["right"]) <= 1 and r["inside"] and len(set(r["top"])) == 1, r
    if width <= 720: assert r["h"][0] >= 44, "a 44 px tap target on a phone"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 768, 390])
@pytest.mark.parametrize("tab", ["people", "backlog", "leave", "retro", "docs", "cap"])
def test_w5_overlay_buttons_audit_is_green_on_every_overlay(site, width, scheme, tab):
    pg = site(width, scheme); go(pg, tab); n, bad = A.overlay_buttons(pg)
    assert n >= 6 and not bad, (n, bad)      # the Guide menu and card alone hold more than six buttons


@pytest.mark.parametrize("width", [1440, 1280, 1024])
def test_w6_a_maximized_ticket_panel_starts_where_the_content_starts(site, width):
    pg = site(width); go(pg, "people"); pg.evaluate("sessionStorage.setItem('sd_drmax', '1'); drMax = true"); pg.wait_for_selector(".pdet", state="attached")
    pg.evaluate("document.querySelector('section:not([hidden]) .pdet').click()"); pg.wait_for_selector("#drawer.on.max"); pg.wait_for_timeout(450)
    r = pg.evaluate("() => { const d = document.getElementById('drawer').getBoundingClientRect(), s = document.querySelector('.side').getBoundingClientRect(); return { dl: d.left, sr: s.right, dr: d.right, vw: innerWidth }; }")
    assert abs(r["dl"] - r["sr"]) <= 1.5 or r["dl"] > r["sr"], r      # flush with the menu edge, never over any of the menu
    assert r["dl"] >= r["sr"] - 1.5 and r["dr"] <= r["vw"] + 1, r
    pg.click("#drawer [data-maxtoggle]"); pg.wait_for_timeout(300); assert pg.evaluate("document.getElementById('drawer').getBoundingClientRect().width") <= 521


@pytest.mark.parametrize("width", [1440, 1024])
def test_w7_the_plus_line_ends_the_name_list_and_never_sits_alone(ctx_factory, mock, width):
    pg = cal(ctx_factory, mock, width, "light")
    bad = pg.evaluate("""() => [...document.querySelectorAll('#lvteam .tmcell.has')].map(c => { const m = c.querySelector('.tmchip.more'); if (!m) return null; const p = m.previousElementSibling; if (!p) return c.dataset.d;
      const pr = p.getBoundingClientRect(), mr = m.getBoundingClientRect();      // 27 Dec: the names are a stacked list, so the +N line ends the list directly under the last name, never first, never apart
      return m === m.parentElement.lastElementChild && mr.top >= pr.bottom - 1 && mr.top - pr.bottom <= 6 ? null : c.dataset.d; }).filter(Boolean)""")
    assert bad == [], bad
    r = pg.evaluate(MEASURE); assert r["bad"] == [] and not r["over"]


def test_w8_dead_backlog_strip_css_is_gone_and_the_facts_note_stays():
    assert ".bchk" not in SRC and 'class="bkfacts" id="bchk"' in SRC
    assert ".drawer.max{width:min(1280px,calc(100vw - var(--drx,48px)))}" in SRC and "drEdge()" in SRC


def test_w9_the_new_audit_is_registered_everywhere_and_catches_planted_defects(browser):
    assert "overlay_buttons" in A.BY_ID and "overlay_buttons" in (pathlib.Path(A.__file__).parent / "app.yml").read_text() and "overlay_buttons" in (pathlib.Path(A.__file__).parent / "classes.yml").read_text()
    n, bad = A.synth_run(browser, "overlay_buttons", "bad"); assert n >= 1 and bad
    n, bad = A.synth_run(browser, "overlay_buttons", "good"); assert n >= 1 and not bad


@pytest.mark.parametrize("width", [1440, 1024])
def test_w10_the_backlog_filter_opens_right_under_its_button_and_the_page_does_not_jump(site, width):
    pg = site(width); go(pg, "backlog"); pg.evaluate("window.scrollTo(0, 0)"); pg.click("#bkfb"); pg.wait_for_timeout(300)
    r = pg.evaluate("() => { const a = document.getElementById('bkfb').getBoundingClientRect(), p = document.getElementById('bkpop').getBoundingClientRect(); return { dy: Math.round(p.top - a.bottom), dx: Math.round(p.right - a.right), sy: scrollY, hid: document.getElementById('bkpop').hidden }; }")
    assert not r["hid"] and 0 <= r["dy"] <= 12 and abs(r["dx"]) <= 1 and r["sy"] == 0, r      # it opened 700 px lower and scrolled the page when .bkfw lost position: relative
