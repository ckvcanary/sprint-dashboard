"""Phone bug hunt, 23 Dec 2026: one test per defect class found by the hostile phone sweep (state/phone-bugs-20261223.md).
Runs on a copy of the REAL data in data/ (the small fixture does not reach these layouts), served by the same mock server the suite uses.
Run:  DASH_PASSWORD=x python3 -m pytest tests/test_phone_hunt_23dec.py -q
Each test names the bug ID from the report, so a fix can be checked one by one."""
import pathlib, re, shutil, subprocess, sys, tempfile
import pytest
from conftest import ROOT
import mockserver

PHONES = [(320, 640), (390, 844), (430, 932)]


@pytest.fixture(scope="module")
def site():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); pristine = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pristine)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, pristine); m.reset(); yield m; m.srv.shutdown()


def phone(ctx_factory, site, w=390, h=844, sprint="S26", scheme="light", touch=True):
    pg = ctx_factory(width=w, height=h, touch=touch, scheme=scheme, now=None)
    pg.context.add_init_script(f"localStorage.setItem('sprintdash.one','{sprint}')")
    pg.goto(site.url + "/index.html"); pg.wait_for_function("typeof D !== 'undefined' && D.stories && D.stories.length > 0"); pg.wait_for_timeout(500)
    return pg


def go(pg, tab, view=None):
    pg.evaluate(f"tab = '{tab}'; show()"); pg.wait_for_timeout(300)
    if view: pg.evaluate(f"document.querySelector('[data-bdview={view}]').click()"); pg.wait_for_timeout(300)
    pg.evaluate("scrollTo(0, 0)")


DRAWER_ON = "document.getElementById('drawer').classList.contains('on')"

# effective touch area of an element: probe outwards from its centre with elementFromPoint (pseudo-element touch areas count)
HIT = """el => { const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  const hit = (x, y) => { const h = document.elementFromPoint(x, y); return h && (h === el || el.contains(h)); };
  if (!hit(cx, cy)) return null; let L = 0, R = 0, T = 0, B = 0;
  for (let d = 1; d <= 30 && hit(cx - d, cy); d++) L = d; for (let d = 1; d <= 30 && hit(cx + d, cy); d++) R = d;
  for (let d = 1; d <= 30 && hit(cx, cy - d); d++) T = d; for (let d = 1; d <= 30 && hit(cx, cy + d); d++) B = d;
  return [L + R + 1, T + B + 1]; }"""


# ---------------------------------------------------------------- P1 Scrum open-items panel: phone cards show only the ticket key
@pytest.mark.parametrize("w,h", PHONES)
def test_P1_scrum_open_items_rows_show_title_type_owner_status_on_a_phone(ctx_factory, site, w, h):
    pg = phone(ctx_factory, site, w, h); go(pg, "people")
    pg.locator(".stbtn[data-scopen]").first.tap(); pg.wait_for_selector("#scopen tr.scrow"); pg.wait_for_timeout(400)      # phoneCompact runs 30 ms after the panel renders
    shown = pg.evaluate("[...document.querySelector('#scopen tr.scrow').cells].filter(c => getComputedStyle(c).display !== 'none' && c.innerText.trim()).map(c => c.dataset.l)")
    assert "Title" in shown and "Status" in shown, f"first open-items row shows only {shown}: the title and status are hidden in the phone card"


# ---------------------------------------------------------------- P2 leave tables on Burndown per person break names letter by letter
@pytest.mark.parametrize("w,h", PHONES)
def test_P2_leave_card_names_are_not_broken_mid_word(ctx_factory, site, w, h):
    pg = phone(ctx_factory, site, w, h); go(pg, "bd", "person")
    bad = pg.evaluate("""[...document.querySelectorAll('#leavep table.lvg tr.pcc td:first-child')].map(td => { const rg = document.createRange(); rg.selectNodeContents(td); const lines = new Set([...rg.getClientRects()].filter(r => r.width > 1).map(r => Math.round(r.top))).size; return [td.innerText.trim(), Math.round(td.getBoundingClientRect().width), lines]; }).filter(x => x[0] && x[2] > 1)""")
    assert not bad, f"names wrap inside a {bad[0][1] if bad else 0} px cell (.lvg td:first-child width:20%!important applies to the phone card): {bad[:4]}"


# ---------------------------------------------------------------- P3 coverage pages: phone cards show the wrong columns on Story points and Time logging
@pytest.mark.parametrize("tab,need", [("pts", "point"), ("tlog", "log")])
def test_P3_story_points_and_time_logging_cards_show_their_own_key_number(ctx_factory, site, tab, need):
    pg = phone(ctx_factory, site); go(pg, tab)
    heads = pg.evaluate(f"[...document.querySelector('#v-{tab} table.cvt thead tr').cells].map(c => c.innerText.trim().toLowerCase())")
    shown = pg.evaluate(f"[...document.querySelector('#v-{tab} table.cvt tbody tr.pcc').cells].map((c, i) => getComputedStyle(c).display !== 'none' ? i : -1).filter(i => i >= 0)")
    labels = [heads[i] for i in shown if i < len(heads)]
    assert any(need in l for l in labels[1:]), f"closed card on {tab} shows {labels}; PH_CFG['.cvt'] = [0, 1, 3] fits Technical documents only"


# ---------------------------------------------------------------- P4 one tap on a coverage row both unfolds the card and opens the ticket panel
@pytest.mark.parametrize("tab", ["docs", "pts", "tlog"])
def test_P4_a_tap_on_a_coverage_row_does_one_thing(ctx_factory, site, tab):
    pg = phone(ctx_factory, site); go(pg, tab)
    row = pg.locator(f"#v-{tab} table.cvt tbody tr.pcc").first; row.scroll_into_view_if_needed(); row.locator("td").first.tap(); pg.wait_for_timeout(400)
    both = "open" in (row.get_attribute("class") or "") and pg.evaluate(DRAWER_ON)
    assert not both, "the tap unfolded the card AND opened the ticket panel on top of it"


# ---------------------------------------------------------------- P5 the ideal pace line runs past the last day of the chart (capacity counts 11 working days, the axis 10)
@pytest.mark.parametrize("w,h", [(360, 740), (568, 320)])
def test_P5_ideal_pace_line_stays_inside_the_plot(ctx_factory, site, w, h):
    pg = phone(ctx_factory, site, w, h); go(pg, "bd", "person")
    r = pg.evaluate("""(() => { const pl = document.getElementById('idealline'), svg = pl.ownerSVGElement; const xs = pl.getAttribute('points').trim().split(/\\s+/).map(p => +p.split(',')[0]);
      const grid = [...svg.querySelectorAll('line')].map(l => Math.max(+l.getAttribute('x1') || 0, +l.getAttribute('x2') || 0)); return [Math.max(...xs), Math.max(...grid), svg.viewBox.baseVal.width]; })()""")
    assert r[0] <= r[1] + 1, f"ideal pace ends at x={r[0]:.0f}, the plot's right edge is x={r[1]:.0f} (viewBox {r[2]})"


def test_P5b_capacity_days_agree_with_the_sprint_strip(ctx_factory, site):
    pg = phone(ctx_factory, site); go(pg, "bd")
    txt = pg.locator("#v-bd .sfacts").inner_text(); m = re.search(r"Days 2 to (\d+)", txt)
    days = pg.evaluate("[...document.querySelectorAll('#v-bd .sdays *, #v-bd .strip *')].map(e => e.innerText).join(' ')")
    last = max([int(x) for x in re.findall(r"Day (\d+)", days)] or [0])
    assert m and last and int(m.group(1)) == last, f"facts say 'Days 2 to {m.group(1) if m else '?'}' but the strip ends at Day {last}"


# ---------------------------------------------------------------- P6 Burndown facts: label runs out of its card at 320 px
def test_P6_sprint_fact_labels_fit_their_cards_at_320(ctx_factory, site):
    pg = phone(ctx_factory, site, 320, 640); go(pg, "bd")
    bad = pg.evaluate("[...document.querySelectorAll('#v-bd .sfc')].map(c => { const l = c.querySelector('.fl'); return l && l.scrollWidth > c.clientWidth - 8 ? l.innerText + ' ' + l.scrollWidth + '>' + (c.clientWidth - 8) : null; }).filter(Boolean)")
    assert not bad, f"fact labels overflow their card: {bad}"


# ---------------------------------------------------------------- P7 (i) explanations: landscape phone cuts them off; portrait ones too tall; labels under 11 px
TIPS_LANDSCAPE = ["#wsuccess .ibtn", "#dgrid .ibtn"]


@pytest.mark.parametrize("sel", TIPS_LANDSCAPE)
def test_P7_info_box_fits_the_screen_on_a_landscape_phone(ctx_factory, site, sel):
    pg = phone(ctx_factory, site, 844, 390); go(pg, "bd", "person")
    b = pg.locator(sel).first; b.evaluate("b => b.scrollIntoView({block: 'center'})"); pg.wait_for_timeout(150); bb = b.bounding_box()
    pg.touchscreen.tap(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); pg.wait_for_timeout(300)
    r = pg.evaluate("(() => { const g = document.getElementById('gtip'), r = g.getBoundingClientRect(); return [g.hidden, r.top, r.bottom, getComputedStyle(g).overflowY]; })()")
    assert not r[0] and r[1] >= 0 and r[2] <= 390 + 1 or r[3] in ("auto", "scroll") and r[1] >= 0, f"(i) box runs off the screen: top {r[1]:.0f}, bottom {r[2]:.0f}, overflow {r[3]}"


def test_P7b_info_boxes_on_a_phone_stay_under_half_the_screen(ctx_factory, site):
    pg = phone(ctx_factory, site); bad = []
    for tab, tip in (("people", "@scStory"), ("backlog", "@bkdef"), ("bd", "@success")):
        go(pg, tab); b = pg.locator(f'section:not([hidden]) .ibtn[data-tip="{tip}"]').first; b.evaluate("b => b.scrollIntoView({block: 'center'})"); pg.wait_for_timeout(150); bb = b.bounding_box()
        pg.touchscreen.tap(bb["x"] + 8, bb["y"] + 8); pg.wait_for_timeout(250)
        hgt = pg.evaluate("document.getElementById('gtip').getBoundingClientRect().height")
        if hgt > 844 * 0.46: bad.append(f"{tip} {hgt:.0f}px")
        pg.keyboard.press("Escape")
    assert not bad, f"(i) boxes taller than 46% of an 844 px screen: {bad}"


def test_P7c_info_box_section_labels_are_at_least_11px(ctx_factory, site):
    pg = phone(ctx_factory, site); go(pg, "bd")
    b = pg.locator('#v-bd .ibtn[data-tip="@capday"]').first; b.evaluate("b => b.scrollIntoView({block: 'center'})"); bb = b.bounding_box(); pg.touchscreen.tap(bb["x"] + 8, bb["y"] + 8); pg.wait_for_timeout(250)
    fs = pg.evaluate("[...document.querySelectorAll('#gtip .tmk')].map(e => parseFloat(getComputedStyle(e).fontSize))")
    assert fs and min(fs) >= 11, f"'Calculation' / 'Example' labels are {fs} px"


# ---------------------------------------------------------------- P8 Guide: highlight drifts off its target; Story points step highlights nothing (duplicate ids)
def test_P8_guide_highlight_sits_on_its_target_after_the_page_settles(ctx_factory, site):
    pg = phone(ctx_factory, site); go(pg, "bd"); pg.evaluate("document.querySelector('#guidebtn').click()"); pg.wait_for_selector("#gdp"); bad = []
    for _ in range(40):
        pg.wait_for_timeout(600)
        r = pg.evaluate("""(() => { if (!window.GD && typeof GD === 'undefined' || !GD) return null; const st = GUIDE[GD.i], el = st.sel ? document.querySelector(isNarrow() && st.sn ? st.sn : st.sel) : null; if (!el) return null; const t = el.getBoundingClientRect(), h = document.getElementById('gdh').getBoundingClientRect(); return [GD.i + 1, st.t, Math.round(t.top), Math.round(t.height), Math.round(h.top), Math.round(h.height)]; })()""")
        if r and r[5] > 24:
            if r[3] == 0: bad.append(f"step {r[0]} '{r[1]}': target has no size")
            elif abs((max(6, r[2] - 8)) - r[4]) > 6: bad.append(f"step {r[0]} '{r[1]}': target top {r[2]}, highlight top {r[4]}")
        nx = pg.locator("#gdp [data-gd=next]")
        if not pg.locator("#gdp").count() or not nx.is_visible(): break
        nx.tap()
    assert not bad, bad


def test_P8b_no_duplicate_ids_after_visiting_the_coverage_pages(ctx_factory, site):
    pg = phone(ctx_factory, site)
    for t in ("docs", "pts", "tlog"): go(pg, t)
    dup = pg.evaluate("(() => { const m = {}; document.querySelectorAll('[id]').forEach(e => m[e.id] = (m[e.id] || 0) + 1); return Object.entries(m).filter(x => x[1] > 1); })()")
    assert not dup, f"duplicate ids (querySelector picks a hidden copy): {dup}"


# ---------------------------------------------------------------- P9 sheets and the ticket panel: page scrolls underneath, bottom bar sits on top of the panel
def test_P9_ticket_panel_locks_the_page_and_covers_the_bottom_bar(ctx_factory, site):
    pg = phone(ctx_factory, site); go(pg, "tlog"); pg.evaluate("scrollTo(0, 400)")
    pg.locator("#v-tlog table.cvt tbody tr.pcc").first.locator("td").first.tap(); pg.wait_for_timeout(500)
    assert pg.evaluate(DRAWER_ON)
    y0 = pg.evaluate("scrollY"); pg.mouse.wheel(0, 500); pg.wait_for_timeout(200); y1 = pg.evaluate("scrollY")
    on_bar = pg.evaluate("(() => { const b = document.getElementById('tabs').getBoundingClientRect(); const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!(e && e.closest('#tabs')); })()")
    assert y1 == y0 and not on_bar, f"page scrolled {y0}->{y1} under the open panel; bottom bar still on top of the modal panel: {on_bar}"


def test_P9b_more_sheet_locks_the_page_and_closes_on_rotation(ctx_factory, site):
    pg = phone(ctx_factory, site); go(pg, "bd"); pg.evaluate("scrollTo(0, 200)")
    pg.tap("#tabmore"); pg.wait_for_timeout(300); y0 = pg.evaluate("scrollY"); pg.mouse.wheel(0, 400); pg.wait_for_timeout(200)
    bleed = pg.evaluate("scrollY") != y0
    pg.set_viewport_size({"width": 844, "height": 390}); pg.wait_for_timeout(300); pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)
    still = pg.evaluate("document.getElementById('moresheet').classList.contains('on')")
    assert not bleed and not still, f"page scrolled under the More sheet: {bleed}; sheet re-appears after rotating to landscape and back: {still}"


# ---------------------------------------------------------------- P10 tap targets under 44 px on a phone
TARGETS = [("backlog", None, "#bkres button.bkid"), ("people", None, "#pplpanel button.pdet"), ("cap", None, ".capx .mbtn"),
           ("bd", "person", "#lcpanel .key .ibtn"), ("people", None, "#pplpanel .pplstats .ibtn"), ("how", None, "#hwleave .ibtn"), ("log", None, "#v-log .cnt .ibtn")]


@pytest.mark.parametrize("tab,view,sel", TARGETS)
def test_P10_phone_tap_targets_are_44px(ctx_factory, site, tab, view, sel):
    pg = phone(ctx_factory, site, 320, 640); go(pg, tab, view); bad = []
    for el in pg.locator(sel).all()[:6]:
        if not el.is_visible(): continue
        el.evaluate("e => e.scrollIntoView({block: 'center'})"); pg.wait_for_timeout(60)
        s = el.evaluate(HIT)
        if s and (s[0] < 43 or s[1] < 43): bad.append(s)
    assert not bad, f"{sel}: touch areas {bad} (a neighbour covers the invisible 44 px area, or the button itself is small)"


# ---------------------------------------------------------------- P11 landscape phone (844 x 390) falls into the desktop layout with mouse-sized controls
def test_P11_landscape_phone_side_menu_items_are_44px_and_reachable(ctx_factory, site):
    pg = phone(ctx_factory, site, 844, 390); go(pg, "bd")
    tabs = pg.evaluate("[...document.querySelectorAll('#tabs .tab')].filter(t => t.offsetParent).map(t => [t.innerText.trim(), Math.round(t.getBoundingClientRect().height)])")
    small = [t for t in tabs if t[1] < 44]
    assert not small, f"side menu items under 44 px on a landscape phone: {small}"


def test_P11b_landscape_phone_math_buttons_are_44px(ctx_factory, site):
    pg = phone(ctx_factory, site, 844, 390); go(pg, "cap")
    b = pg.locator(".capx .mbtn").first; b.evaluate("e => e.scrollIntoView({block: 'center'})"); s = b.evaluate(HIT)
    assert s and s[0] >= 43 and s[1] >= 43, f"math button touch area {s} on a touch screen in landscape"


# ---------------------------------------------------------------- P12 tablet 721 to 768 px: Pull log table runs off the right edge, day headers collide
def test_P12_pull_log_fits_at_721(ctx_factory, site):
    pg = phone(ctx_factory, site, 721, 1024, touch=False); go(pg, "log")
    sw = pg.evaluate("document.documentElement.scrollWidth")
    assert sw <= 721, f"page is {sw} px wide at 721 px (table.plt runs off the right edge)"


def test_P12b_daily_grid_headers_do_not_overlap_at_721(ctx_factory, site):
    pg = phone(ctx_factory, site, 721, 1024, touch=False); go(pg, "bd", "person")
    ov = pg.evaluate("""(() => { const hs = [...document.querySelectorAll('#dgrid .dgr.dgh > span')].filter(e => e.offsetParent).map(e => { const i = e.querySelector('.wf') || e; return i.getBoundingClientRect(); }); let n = 0; for (let i = 1; i < hs.length; i++) if (hs[i].left < hs[i - 1].right - 1 && hs[i].width > 0) n++; return n; })()""")
    cells = pg.evaluate("[...document.querySelectorAll('#dgrid .dgc')].filter(c => c.scrollWidth > c.clientWidth + 1).length")
    assert ov == 0 and cells == 0, f"{ov} day headers overlap their neighbour and {cells} day cells overflow ('8.1' and '1.5' run together)"


# ---------------------------------------------------------------- P13 iPad portrait (768): inputs and selects under 16 px zoom the page on focus
def test_P13_tablet_inputs_are_16px(ctx_factory, site):
    pg = phone(ctx_factory, site, 768, 1024, touch=True); bad = []
    for tab in ("backlog", "docs", "leave"):
        go(pg, tab); bad += pg.evaluate("[...document.querySelectorAll('section:not([hidden]) input:not([type=checkbox]):not([type=file]), section:not([hidden]) select')].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 16).map(e => (e.id || e.className) + ' ' + getComputedStyle(e).fontSize)")
    assert not bad, f"iOS zooms on focus: {sorted(set(bad))}"
