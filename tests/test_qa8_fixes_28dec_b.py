"""28 Dec 2026, fixes for the QA 8 functional findings (state/qa8-functional-28dec.md), second batch.
 - P2-2  the editable Team calendar works from the keyboard (one tab stop, arrows, Enter or Space picks From then To)
 - P2-3  every (i), Math pill and the Last refreshed link has a real 44 px touch area at 390 px (checked with elementFromPoint)
 - P3    Burndown Excel: Verdict, Open, Closed are three columns; Leave Excel: real From and To dates; Excel keeps full precision
 - P3    Full screen calendar shows the summary, Save and Remove; Remove leave is off when nothing is saved; days outside the window cannot be picked
 - P3    Esc closes an inline math panel and the Backlog reason editor; Enter on a focused (i) keeps its tip open
 - P3    the phone Guide counts the steps it really shows; the Time logging Logged (i) says what each page counts"""
import json, pathlib, sys, re
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_excel_download_28dec import rich, visit, download, read_xlsx, body
from test_ui_roles_25dec import go

pytestmark = pytest.mark.guard


def leave_page(ctx_factory, mock, width=1440, scheme="light", name="Sumit"):
    pg = rich(ctx_factory, mock, width, scheme); go(pg, "leave"); pg.wait_for_timeout(250)
    pg.select_option("#lvme", name); pg.wait_for_timeout(150); return pg


def cells(pg): return pg.evaluate("() => [...document.querySelectorAll('#lvteam .tmcell[data-d]')].map(c => [c.dataset.d, c.classList.contains('we'), c.getAttribute('role'), c.getAttribute('tabindex'), c.getAttribute('aria-disabled'), c.classList.contains('pad')])")


# ------------------------------------------------------------------ P2-2 keyboard calendar
def test_every_working_day_is_a_button_with_one_tab_stop(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); c = cells(pg)
    work = [x for x in c if not x[1] and not x[5]]; assert len(work) >= 18
    assert all(x[2] == "button" and x[3] in ("0", "-1") for x in work), work[:3]
    assert sum(1 for x in work if x[3] == "0") == 1      # roving tabindex: the grid is one tab stop
    assert all(x[2] is None and x[3] is None for x in c if x[1] and not x[5])      # a weekend is not a control


def test_arrows_move_and_enter_or_space_picks_from_then_to_like_a_click(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock)
    start = pg.evaluate("() => document.querySelector('#lvteam .tmcell[tabindex=\"0\"]').dataset.d"); pg.focus(f'#lvteam .tmcell[data-d="{start}"]')
    pg.keyboard.press("ArrowRight"); d1 = pg.evaluate("document.activeElement.dataset.d"); assert d1 > start
    assert pg.evaluate("document.querySelectorAll('#lvteam .tmcell[tabindex=\"0\"]').length") == 1      # the tab stop moved with the focus
    pg.keyboard.press("ArrowDown"); d2 = pg.evaluate("document.activeElement.dataset.d"); assert d2 > d1
    pg.keyboard.press("ArrowUp"); assert pg.evaluate("document.activeElement.dataset.d") == d1
    pg.keyboard.press("Enter"); assert pg.input_value("#lvfrom") == d1 and pg.input_value("#lvto") == ""
    assert pg.get_attribute(f'#lvteam .tmcell[data-d="{d1}"]', "aria-pressed") == "true" and "selected" in pg.get_attribute(f'#lvteam .tmcell[data-d="{d1}"]', "aria-label")
    pg.keyboard.press("ArrowDown"); d3 = pg.evaluate("document.activeElement.dataset.d"); pg.keyboard.press("Space")
    assert pg.input_value("#lvfrom") == d1 and pg.input_value("#lvto") == d3      # exactly what two clicks do
    assert pg.evaluate("document.querySelectorAll('#lvteam .tmcell.pick').length") >= 2
    assert "working day" in pg.inner_text("#lvsum")


def test_the_calendar_focus_ring_is_neutral_and_visible(ctx_factory, mock):
    for scheme in ("light", "dark"):
        pg = leave_page(ctx_factory, mock, scheme=scheme)
        pg.keyboard.press("Tab")      # any key marks the input as keyboard
        d = pg.evaluate("() => document.querySelector('#lvteam .tmcell[tabindex=\"0\"]').dataset.d"); pg.focus(f'#lvteam .tmcell[data-d="{d}"]'); pg.keyboard.press("ArrowRight")
        o = pg.evaluate("() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, parseFloat(s.outlineWidth), s.outlineColor]; }")
        assert o[0] == "solid" and o[1] >= 2, o
        r, g, b = [int(x) for x in re.findall(r"\d+", o[2])[:3]]; assert abs(r - g) < 30 and abs(g - b) < 30, o      # grey, never blue


def test_a_day_with_leave_keeps_its_tip_on_focus(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock)
    d = pg.evaluate("() => (document.querySelector('#lvteam .tmcell.has') || {dataset: {}}).dataset.d")
    if not d: pytest.skip("no leave in the shown month")
    pg.focus(f'#lvteam .tmcell[data-d="{d}"]'); pg.wait_for_selector(".lvtip"); assert "h" in pg.inner_text(".lvtip")


# ------------------------------------------------------------------ P3 days outside the window and Remove leave
def test_days_outside_the_allowed_window_are_disabled_and_not_clickable(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock)
    pg.evaluate("() => { lvMonth = '2028-02'; renderLeave(); }")
    off = pg.evaluate("() => [...document.querySelectorAll('#lvteam .tmcell.off')].map(c => [c.dataset.d, c.getAttribute('aria-disabled'), c.getAttribute('aria-label')])")
    assert len(off) >= 15 and all(x[1] == "true" and "not available" in x[2] for x in off), off[:2]
    pg.click(f'#lvteam .tmcell.off >> nth=0', force=True); assert pg.input_value("#lvfrom") == ""      # a click does nothing
    pg.focus(f'#lvteam .tmcell.off >> nth=0'); pg.keyboard.press("Enter"); assert pg.input_value("#lvfrom") == ""      # nor does Enter


def test_remove_leave_is_off_with_a_reason_when_nothing_is_saved_and_never_posts(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); posted = []
    pg.route("**/api/leave", lambda r: (posted.append(r.request.post_data), r.fulfill(status=204, body="")))
    free = pg.evaluate("() => { const w = [...document.querySelectorAll('#lvteam .tmcell[role=button]:not(.off):not(.has)')]; return w.map(c => c.dataset.d); }")
    d = free[0]; pg.click(f'#lvteam .tmcell[data-d="{d}"]'); pg.wait_for_timeout(100)
    assert pg.is_disabled("#lvremove") is True and pg.is_enabled("#lvsave") and pg.get_attribute("#lvremove", "title") == "No saved leave on these days"
    pg.evaluate("() => document.querySelector('#lvremove').disabled = false; document.querySelector('#lvremove').click()"); pg.wait_for_timeout(200)
    assert posted == []      # even a forced click sends nothing: the update would be wasted
    assert pg.evaluate("() => lvHasSaved()") is False


def test_remove_leave_is_on_when_a_chosen_day_holds_saved_leave(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, name="Sumit")
    d = pg.evaluate("() => { const x = LEAVE_FLAT.find(y => y.name === 'Sumit'); return x ? x.date : ''; }")
    if not d: pytest.skip("no saved leave for Sumit in the fixture")
    pg.evaluate("m => { lvMonth = m; renderLeave(); }", d[:7]); pg.click(f'#lvteam .tmcell[data-d="{d}"]'); pg.wait_for_timeout(100)
    assert pg.is_enabled("#lvremove") and pg.get_attribute("#lvremove", "title") is None


# ------------------------------------------------------------------ P3 full screen calendar
def test_full_screen_calendar_shows_summary_save_and_remove(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pg.click("#lvfs"); pg.wait_for_timeout(250)
    assert pg.is_visible("#lvsave2") and pg.is_visible("#lvremove2") and pg.is_visible("#lvsum2") and pg.is_visible("#lvme2")
    free = pg.evaluate("() => [...document.querySelectorAll('#lvteam .tmcell[role=button]:not(.off)')].map(c => c.dataset.d)")
    pg.click(f'#lvteam .tmcell[data-d="{free[2]}"]'); pg.click(f'#lvteam .tmcell[data-d="{free[4]}"]'); pg.wait_for_timeout(120)
    t = pg.inner_text("#lvsum2"); assert "working day" in t and "h" in t, t
    assert pg.is_enabled("#lvsave2")
    assert pg.evaluate("() => { const b = document.querySelector('#lvsave2').getBoundingClientRect(); const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!e && e.closest('#lvsave2') !== null && b.bottom <= innerHeight && b.top >= 0; }")      # on top of the page, inside the window
    pg.select_option("#lvme2", "Nikita"); pg.wait_for_timeout(100); assert pg.evaluate("lvMe") == "Nikita"
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150); assert pg.locator("#lvsave2").count() == 0      # leaving full screen removes the extra row


# ------------------------------------------------------------------ P3 Esc and Enter
def test_escape_closes_an_inline_math_panel_and_returns_to_its_arrow(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "cap"); pg.wait_for_timeout(250)
    b = pg.locator("#v-cap tr.mrow .mbtn").first; b.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(150)
    assert pg.locator("#v-cap tr.mathrow").count() == 1
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
    assert pg.locator("#v-cap tr.mathrow").count() == 0 and pg.evaluate("document.activeElement.classList.contains('mbtn')")
    assert pg.get_attribute("#v-cap tr.mrow .mbtn >> nth=0", "aria-expanded") == "false"


def test_enter_on_a_focused_info_button_keeps_its_tip_open(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "tlog"); pg.wait_for_timeout(250)
    b = pg.locator("#v-tlog .stat .ibtn").first; b.focus(); pg.wait_for_selector("#gtip:not([hidden])"); pg.keyboard.press("Enter"); pg.wait_for_timeout(200)
    assert pg.evaluate("!document.getElementById('gtip').hidden")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150); assert pg.evaluate("document.getElementById('gtip').hidden")


# ------------------------------------------------------------------ P3 Excel
def test_burndown_excel_splits_the_verdict_into_three_columns(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_timeout(300)
    pg.click('[data-bdview="person"]'); pg.wait_for_timeout(300); pg.wait_for_selector(".xlbtn", state="attached")
    name, data = download(pg); rows, sh, z = read_xlsx(data); heads, rs = body(rows)
    rs = rs[:next((k for k, r in enumerate(rs) if r and r[0] == "Logging pace"), len(rs))]      # the Logging pace block (QA9 P3-A) sits below
    i = heads.index("Verdict"); assert heads[i + 1:i + 3] == ["Open", "Closed"], heads
    for r in rs:
        assert isinstance(r[i + 1], float) and isinstance(r[i + 2], float), r
        assert "open" not in str(r[i]) and "closed" not in str(r[i]), r      # no count is left inside the verdict text


def test_leave_excel_has_real_from_and_to_dates_days_and_hours(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); visit(pg, "leave")
    name, data = download(pg); rows, sh, z = read_xlsx(data); heads, rs = body(rows)
    assert heads[:4] == ["Person", "From", "To", "Days"] and "Hours" in heads, heads
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"; r6 = [r for r in sh.iter(ns + "row") if r.get("r") == "6"][0]
    cs = r6.findall(ns + "c"); assert cs[1].get("t") != "inlineStr" and cs[2].get("t") != "inlineStr", "From and To must be numbers (dates)"
    first = [r for r in rs if isinstance(r[1], float)][0]; assert first[2] >= first[1] > 46000      # an Excel date serial in 2026 or later
    for r in rs:
        if isinstance(r[1], float) and isinstance(r[3], float): assert r[3] >= 1


def test_excel_keeps_full_precision_and_shows_one_decimal(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); visit(pg, "tlog")
    # one ticket with an estimate and a log that one decimal would round
    pg.evaluate("""() => { const s = COV.sprints[selOne].stories.find(x => x.has_estimate); s.est = 15.083333; s.logged = 15.583333; renderCov('tlog'); }""")
    pg.wait_for_timeout(200)
    est = pg.evaluate("() => [...document.querySelectorAll('#v-tlog td[data-l=\"Original estimate (h)\"][data-xv]')].map(c => +c.dataset.xv)")
    lg = pg.evaluate("() => [...document.querySelectorAll('#v-tlog td[data-l=\"Logged (h)\"][data-xv]')].map(c => +c.dataset.xv)")
    assert est and lg
    name, data = download(pg); rows, sh, z = read_xlsx(data); heads, rs = body(rows)
    ie, il = heads.index("Estimate (h)"), heads.index("Logged (h)"); tot = rs[-1]
    vals = [r for r in rs[:-1] if isinstance(r[ie], float)]
    assert abs(sum(r[il] for r in vals if isinstance(r[il], float) and r[0] != "Epic") - tot[il]) < 1e-4
    # the file holds what the page holds underneath, not the one-decimal text
    assert any(abs(r[il] * 10 - round(r[il] * 10)) > 1e-6 for r in vals) or all(abs(x * 10 - round(x * 10)) < 1e-6 for x in lg)
    st = z.read("xl/styles.xml").decode(); assert 'formatCode="#,##0.0"' in st      # shown with one decimal


# ------------------------------------------------------------------ P2-3 touch targets at 390 px
PROBE = """() => { const out = []; const sel = '.ibtn, .mbtn, .rftx .rfv, .xlbtn, .fsbtn, button.btn, [role=link]';
 [...document.querySelectorAll(sel)].filter(b => { const r = b.getBoundingClientRect(); return r.width && r.height && getComputedStyle(b).visibility !== 'hidden' && !b.closest('[hidden]'); }).forEach(b => {
  let fixed = false; for (let e = b; e; e = e.parentElement) { const p = getComputedStyle(e).position; if (p === 'fixed' || p === 'sticky') fixed = true; }
  if (!fixed) b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2; let miss = 0;
  for (const dx of [-21, 0, 21]) for (const dy of [-21, 0, 21]) { if (dy > 0 && b.closest('.rfcard')) continue; /* 28 Dec: the Refresh card is 48 px tall and its date line (a second 44 px target, opens the Pull log) sits straight under the (i); the (i) area is 52 wide, 46 tall, reaching up out of the card and down to the date text, so only points at and above its centre count (WCAG 2.5.8 spacing exception) */ const x = cx + dx, y = cy + dy; if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue; const e = document.elementFromPoint(x, y); if (!(e && (e === b || b.contains(e)))) miss++; }
  if (miss && !(r.width >= 44 && r.height >= 44)) out.push([b.className.toString().slice(0, 24), (b.getAttribute('aria-label') || b.textContent || '').trim().slice(0, 24), Math.round(r.width) + 'x' + Math.round(r.height), miss]); });
 return out; }"""


@pytest.mark.parametrize("t", ["bd", "cap", "tlog", "log", "how", "docs", "pts", "leave", "backlog", "people", "map"])
def test_every_small_control_has_a_real_44px_touch_area_at_390(ctx_factory, mock, t):
    pg = rich(ctx_factory, mock, 390, "light")
    if t == "bd": pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_timeout(350)
    else: go(pg, t); pg.wait_for_timeout(300)
    bad = pg.evaluate(PROBE); assert not bad, bad
    if t == "bd":
        pg.evaluate("document.querySelector('[data-bdview=person]').click()"); pg.wait_for_timeout(300); bad = pg.evaluate(PROBE); assert not bad, bad
    if t == "cap":
        pg.evaluate("document.querySelector('#v-cap tr.mrow .mbtn').click()"); pg.wait_for_timeout(200); bad = pg.evaluate(PROBE); assert not bad, bad


# ------------------------------------------------------------------ P3 Guide count on a phone
@pytest.mark.parametrize("width", [390, 1440])
def test_guide_counts_the_steps_it_really_shows(ctx_factory, mock, width):
    pg = rich(ctx_factory, mock, width, "light")
    pg.evaluate("startGuide()"); pg.wait_for_selector("#gdp [data-gd=all]"); pg.click("#gdp [data-gd=all]")
    seen = []; total = None
    for _ in range(80):
        pg.wait_for_timeout(120); t = pg.evaluate("() => { const n = document.querySelector('#gdp .nw'); return n ? n.textContent : ''; }")
        if not t:
            if pg.evaluate("!!document.querySelector('#gdp .gdmenu')"): break
            continue
        m = re.match(r"Step (\d+) of (\d+)", t); seen.append(int(m.group(1))); total = int(m.group(2))
        if seen[-1] == total: break
        pg.evaluate("document.querySelector('#gdp [data-gd=next]').click()")
    assert total and seen == list(range(1, total + 1)), (total, seen)      # every number from 1 to the total is shown once: no step is skipped silently
    pg.evaluate("endGuide()")


# ------------------------------------------------------------------ P3 Logged tile (i)
def test_time_logging_logged_info_says_what_each_page_counts(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "tlog"); pg.wait_for_timeout(250)
    pg.locator("#v-tlog .stat", has_text="Logged").first.locator(".ibtn").focus(); pg.wait_for_selector("#gtip:not([hidden])")
    t = pg.inner_text("#gtip"); assert "this page counts" in t.lower() and "burndown also counts" in t.lower() and "moved to a later sprint" in t, t
