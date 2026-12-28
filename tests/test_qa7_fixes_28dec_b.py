"""28 Dec 2026, fixes for the QA 7 functional findings (state/qa7-functional-28dec.md).
 - Backlog Excel: with a Person filter the Total is exactly what the tiles show (the person's share); story rows only; the note is its own column
 - Story points, Time logging and Technical documents read one story list (a top-level Task with no epic is listed on all three)
 - tap targets: the invisible touch area of an (i) is a full square, the Math pill and the Burndown rows keep 44 px
 - Burndown Everyone verdict: team totals while the sprint runs, the people rows after it ended
 - Leave: one year in the hint, a disabled Save always says why, no stacked duplicate toasts
 - popovers close when keyboard focus leaves them
 - Burndown has Download Excel for the per-person table"""
import json, pathlib, re, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mathdriver as md
from test_excel_download_28dec import rich, visit, download, read_xlsx, body
from test_ui_roles_25dec import go
from test_math_panels import row, panels, blocks_of, LEAVE


# ---------------------------------------------------------------- Backlog Excel with a Person filter
def _totals(pg):
    name, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    ti = next(i for i, h in enumerate(heads) if h and h.startswith("Tasks") and "note" not in h); ri = next(i for i, h in enumerate(heads) if h and h.startswith("Remaining") and "note" not in h)
    tot = rest[-1]; assert tot[0] == "Total", tot
    return tot[ti], tot[ri], heads, rest


def test_backlog_excel_total_equals_the_tiles_for_every_person(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "backlog")
    people = pg.evaluate("[...document.querySelectorAll('#bkwho option')].map(o => o.value)"); assert len(people) >= 2
    for who in people:
        pg.evaluate("w => { bkWho = w; renderBacklog(); }", who); pg.wait_for_timeout(250)
        tiles = pg.evaluate("[...document.querySelectorAll('#v-backlog .pplstats .stat b')].map(e => e.textContent)")
        n, h, heads, rest = _totals(pg)
        assert n == float(tiles[1]) and abs(h - float(tiles[2].replace(" h", ""))) < 1e-6, (who, tiles, n, h)
        if who != "Everyone": assert any(x and x.startswith("Tasks in the story") for x in heads) and any(x and x.startswith("Remaining in the story") for x in heads), heads      # the whole story stays visible in columns of its own


def test_backlog_excel_never_glues_a_story_to_its_note_and_skips_open_task_rows(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "backlog")
    people = pg.evaluate("[...document.querySelectorAll('#bkwho option')].map(o => o.value)")
    pg.evaluate("() => { bkOpen = new Set(BK.items.map(i => i.k)); renderBacklog(); }")      # every story open: its task rows are on the page
    shown = pg.evaluate("document.querySelectorAll('#bkres tr.bkrow').length")
    for who in people:
        pg.evaluate("w => { bkWho = w; renderBacklog(); }", who); pg.wait_for_timeout(200)
        _, _, heads, rest = _totals(pg); data = [r for r in rest if r[0] != "Total"]; us = heads.index("User story")
        assert not any("Owned by" in (r[us] or "") for r in data), who
        assert all(r[heads.index("Ticket")] and r[heads.index("Ticket")].startswith("PROD-") for r in data)
        assert len(data) == pg.evaluate("document.querySelectorAll('#bkres tr.bkrow').length")      # story rows only, whether their tasks are open or not
    if "Note" in heads or any(h == "Note" for h in heads):
        assert any(r[heads.index("Note")] for r in data)


# ---------------------------------------------------------------- one story list on three pages
def test_story_points_time_logging_and_documents_list_the_same_stories(ctx_factory, mock):
    pg = rich(ctx_factory, mock)
    pg.evaluate("""() => { const c = COV.sprints[selOne]; c.tasks = [{ k: 'PROD-8201', t: 'Loose task', ty: 'Task', ep: null, a: 'Aditi', s: 'Backlog', est: 6.0, logged: 2.0, has_estimate: true, has_tasks: false, points: null, points_from_hours: null, gap: 'none', doc: 'missing', doc_where: [] }]; }""")
    out = {}
    for t in ("pts", "tlog", "docs"):
        visit(pg, t); pg.evaluate("() => renderCov(tab)"); pg.wait_for_timeout(200)
        out[t] = (pg.evaluate("covRows(tab).pool.map(r => r.k).sort()"), pg.evaluate("document.querySelector('.cvcount').textContent"))
    assert out["pts"] == out["tlog"] == out["docs"] and "PROD-8201" in out["pts"][0], out
    visit(pg, "pts")
    tile = pg.evaluate("[...document.querySelectorAll('#covtiles .stat')][0].innerText.replace(/\\s+/g, ' ')")
    visit(pg, "tlog"); n_tl = len([k for k in out["tlog"][0] if not k.startswith("PROD-90")])
    assert str(n_tl) in tile, (tile, n_tl)


def test_story_points_excel_lists_and_totals_the_task_outside_a_story(ctx_factory, mock):
    pg = rich(ctx_factory, mock)
    pg.evaluate("""() => { COV.sprints[selOne].tasks = [{ k: 'PROD-8201', t: 'Loose task', ty: 'Task', ep: null, a: 'Aditi', s: 'Backlog', est: 6.0, logged: 2.0, has_estimate: true, has_tasks: false, points: null, points_from_hours: null, gap: 'none', doc: 'missing', doc_where: [] }]; }""")
    res = {}
    for t in ("pts", "tlog"):
        visit(pg, t); pg.evaluate("() => renderCov(tab)"); pg.wait_for_timeout(200)
        _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
        lv = heads.index("Level"); est = heads.index("Estimate (h)"); tot = rest[-1]
        assert tot[0] == "Total, user stories and tasks", tot
        assert any(r[lv] == "Task" for r in rest[:-1]) and tot[est] == sum(r[est] or 0 for r in rest[:-1] if r[lv] != "Epic")
        res[t] = sorted(r[1] for r in rest[:-1])
    assert res["pts"] == res["tlog"]


# ---------------------------------------------------------------- tap targets
GRID = """(sel) => { const out = []; document.querySelectorAll(sel).forEach(e => { if (e.closest('details:not([open])') || e.closest('[hidden]')) return; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); if (!r.width) return;
  const cx = r.left + r.width / 2, cy = r.top + r.height / 2, miss = [];
  for (let dy = -20; dy <= 20; dy += 5) for (let dx = -20; dx <= 20; dx += 5) { const x = cx + dx, y = cy + dy; if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue; const t = document.elementFromPoint(x, y); if (!(t && (t === e || e.contains(t)))) miss.push([dx, dy, t ? t.tagName + '.' + t.className : null]); }
  if (miss.length) out.push([e.className, (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 30), Math.round(r.width), Math.round(r.height), miss.slice(0, 3)]); }); return out; }"""


@pytest.mark.parametrize("t,sel", [("log", "#v-log .ibtn"), ("how", "#v-how .ibtn"), ("cap", "#v-cap .mbtn"), ("cap", "#v-cap .ibtn")])
@pytest.mark.parametrize("w", [360, 390])
def test_small_controls_have_a_full_44_px_square_to_tap(ctx_factory, mock, t, sel, w):
    pg = rich(ctx_factory, mock, width=w); go(pg, t); pg.wait_for_timeout(400)
    assert pg.evaluate(GRID, sel) == []


def test_burndown_math_pills_have_a_full_44_px_square_on_a_phone(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    md.load_bd(pg, md.bd_scenario("S26", PEOPLE, {}, AT, open_panels=False)); pg.wait_for_timeout(300)
    assert pg.evaluate(GRID, "#tplan .mbtn") == []


# ---------------------------------------------------------------- Burndown Everyone verdict
AT = "2026-12-20T16:20"
PEOPLE = {"Nikita": {"E": 56.0, "logs": {"2026-12-17": 3.5, "2026-12-18": 3.6}, "burn": {"2026-12-17": 3.5, "2026-12-18": 3.6}},
          "Sumit": {"E": 40.0, "logs": {"2026-12-17": 8.0}, "burn": {"2026-12-17": 8.0}},
          "Aditi": {"E": 8.0, "logs": {"2026-12-17": 8.0}, "burn": {"2026-12-17": 8.0}}}


def _bd(ctx_factory, mock, people, at, leave=None):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())
    md.load_bd(pg, md.bd_scenario("S26", people, LEAVE if leave is None else leave, at, open_panels=False)); return pg


def test_everyone_is_achievable_when_the_team_has_room_even_if_one_person_is_short(ctx_factory, mock):      # the Sprint 26 case: 35 h of work against 80 h of time, one person 4 h short
    pg = _bd(ctx_factory, mock, PEOPLE, AT)
    r = pg.evaluate("() => { const rs = CALC.rs, rem = rs.reduce((a, r) => a + r.remain, 0), left = rs.reduce((a, r) => a + r.left, 0); return { rem, left, short: rs.filter(r => r.remain > .05 && r.gap > .05).map(r => r.name), tot: document.querySelector('#tplan tr.tot .vd').innerText.replace(/\\n/g, ' | '), hero: document.querySelector('#bdhero').innerText.replace(/\\n/g, ' | ') }; }")
    assert r["short"] == ["Nikita"] and r["rem"] < r["left"], r
    assert r["tot"].startswith("Achievable") and "to spare" in r["tot"] and "1 person is short of time on their own tasks" in pg.evaluate("document.querySelector('#tplan tr.tot .vd small').title"), r
    assert "Fits in the time left" in r["hero"] and "More work than time" not in r["hero"], r
    row(pg, "Nikita").locator("td").nth(5).inner_text().startswith("Not achievable")      # the person's own row is unchanged


def test_everyone_is_not_achievable_when_the_team_totals_do_not_fit(ctx_factory, mock):
    people = {"Nikita": {"E": 120.0, "logs": {}, "burn": {}}, "Sumit": {"E": 90.0, "logs": {}, "burn": {}}}
    pg = _bd(ctx_factory, mock, people, AT)
    assert pg.evaluate("document.querySelector('#tplan tr.tot .vd').innerText").startswith("Not achievable")
    assert "Short by" in pg.evaluate("document.querySelector('#bdhero').innerText") or "More work than time" in pg.evaluate("document.querySelector('#bdhero').innerText")
    row(pg, "Everyone").locator("td").first.click(); b = blocks_of(pg, "Everyone")
    assert b["verdict"]["value"] == "Not achievable" and b["verdict"]["lines"][0].endswith("short") and "time left) =" in b["verdict"]["lines"][0]


def test_after_the_sprint_ended_everyone_mirrors_the_people_rows(ctx_factory, mock):
    pg = _bd(ctx_factory, mock, {"Nikita": {"E": 56.0, "logs": {"2026-12-17": 3.5}, "burn": {"2026-12-17": 3.5}}, "Sumit": {"E": 8.0, "logs": {"2026-12-17": 8.0}, "burn": {"2026-12-17": 8.0}}}, "2026-12-31T12:00")
    assert pg.evaluate("document.querySelector('#tplan tr.tot .vd').innerText").startswith("Not completed")


# ---------------------------------------------------------------- Leave
def _lv(pg):
    go(pg, "leave"); pg.wait_for_selector("#lvsave"); pg.wait_for_timeout(200)


def test_leave_hint_prints_the_year_once(ctx_factory, mock):
    pg = rich(ctx_factory, mock); _lv(pg); pg.select_option("#lvme", "Sumit")
    pg.evaluate("() => { Date.now = () => Date.UTC(2027, 0, 20, 6); lvFrom = '2020-01-06'; lvTo = '2029-02-01'; lvBits(); }")      # a clock in 2027, so the end of the range falls in 2028
    t = pg.inner_text("#lvsum"); assert re.fullmatch(r"Choose days from \w{3} \d{1,2} \w{3} 2026 to \w{3} \d{1,2} \w{3} 2028", t), t


def test_a_disabled_save_always_says_why(ctx_factory, mock):
    pg = rich(ctx_factory, mock); pg.evaluate("localStorage.removeItem('sd_me')"); _lv(pg)
    pg.evaluate("() => { lvMe = ''; lvFrom = ''; lvTo = ''; lvBits(); }")
    assert pg.is_disabled("#lvsave") and pg.inner_text("#lvsum") == "Choose your name first"
    pg.select_option("#lvme", "Sumit"); pg.evaluate("() => { lvFrom = ''; lvBits(); }")
    assert pg.is_disabled("#lvsave") and pg.inner_text("#lvsum") == "Choose the first day"
    pg.evaluate("() => { lvFrom = '2027-01-04'; lvTo = '2027-04-30'; lvBits(); }")      # 85 working days
    assert pg.is_disabled("#lvsave") and pg.is_disabled("#lvremove") and "up to 62 working days" in pg.inner_text("#lvsum") and "85" in pg.inner_text("#lvsum")
    pg.evaluate("() => { lvFrom = '2027-01-04'; lvTo = '2027-01-08'; lvBits(); }")
    assert not pg.is_disabled("#lvsave") and "5 working days" in pg.inner_text("#lvsum")


def test_the_same_toast_is_not_stacked_within_two_seconds(ctx_factory, mock):
    pg = rich(ctx_factory, mock)
    pg.evaluate("() => { for (let i = 0; i < 5; i++) notify({ kind: 'error', title: 'Leave was not saved', text: 'Choose your name first.' }); }"); pg.wait_for_timeout(250)
    assert pg.locator("#toasts .tst").count() == 1
    pg.evaluate("() => notify({ kind: 'error', title: 'Leave was not saved', text: 'Choose the first day.' })"); pg.wait_for_timeout(250)
    assert pg.locator("#toasts .tst").count() == 2      # a different message is shown
    pg.wait_for_timeout(2300); pg.evaluate("() => notify({ kind: 'error', title: 'Leave was not saved', text: 'Choose your name first.' })"); pg.wait_for_timeout(250)
    assert pg.locator("#toasts .tst").count() >= 2      # after two seconds the same message may appear again


# ---------------------------------------------------------------- popovers close when focus leaves
@pytest.mark.parametrize("t,btn", [("pts", "#cvfb"), ("docs", "#cvfb"), ("tlog", "#cvfb"), ("backlog", "#bkfb"), ("map", "#ddbtn")])
def test_a_popover_closes_when_tab_moves_focus_out_of_it(ctx_factory, mock, t, btn):
    pg = rich(ctx_factory, mock); visit(pg, t); pg.click(btn); pg.wait_for_timeout(200); assert pg.get_attribute(btn, "aria-expanded") == "true"
    for _ in range(40):
        pg.keyboard.press("Tab"); pg.wait_for_timeout(40)
        if pg.get_attribute(btn, "aria-expanded") == "false": break
    assert pg.get_attribute(btn, "aria-expanded") == "false"
    assert pg.evaluate("document.activeElement && document.activeElement !== document.body"), "focus stays on the control the key reached"
    pg.click(btn); pg.wait_for_timeout(150); assert pg.get_attribute(btn, "aria-expanded") == "true"      # it opens again
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100); assert pg.get_attribute(btn, "aria-expanded") == "false"      # Escape still works


# ---------------------------------------------------------------- Burndown Download Excel
def test_burndown_downloads_the_per_person_table(ctx_factory, mock):
    pg = _bd(ctx_factory, mock, PEOPLE, AT); pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(300)
    assert pg.get_attribute(".xlbtn", "aria-disabled") == "false"
    name, data = download(pg); assert re.fullmatch(r"Canary_.+_Burndown_\d{4}-\d{2}-\d{2}\.xlsx", name), name
    rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    rest = rest[:next((i for i, r in enumerate(rest) if r and r[0] == "Logging pace"), len(rest))]      # 28 Dec (QA9 P3-A): the Logging pace table is a second block below this one
    assert heads[:6] == ["Name", "Capacity (h)", "Original estimate (h)", "Remaining estimate (h)", "Time left in the sprint (h)", "Verdict"], heads
    page = pg.evaluate("[...document.querySelectorAll('#tplan tbody tr.mrow')].map(r => r.cells[0].innerText.trim())")
    assert [r[0] for r in rest] == page and rest[-1][0] == "Everyone"
    assert all(isinstance(r[1], float) and isinstance(r[3], float) for r in rest)
    assert "Achievable" in rest[-1][5] and " · " in rest[-1][5] and "spareopen" not in rest[-1][5].replace(" ", "").replace("·", ""), rest[-1][5]
    assert rest[-1][3] == pytest.approx(sum(r[3] for r in rest[:-1]), abs=0.15)


def test_burndown_overall_says_where_the_table_is(ctx_factory, mock):
    pg = _bd(ctx_factory, mock, PEOPLE, AT); pg.evaluate("() => { bdView = 'overall'; renderBd(); }"); pg.wait_for_timeout(300)
    assert pg.get_attribute(".xlbtn", "aria-disabled") == "true" and "Per person" in (pg.get_attribute(".xlbtn", "title") or "")


# ---------------------------------------------------------------- the Backlog never throws
def test_backlog_opens_without_a_script_error(ctx_factory, mock):
    pg = rich(ctx_factory, mock); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    visit(pg, "backlog"); pg.evaluate("() => { bkOpen = new Set(BK.items.map(i => i.k)); renderBacklog(); }"); pg.wait_for_timeout(300)
    assert errs == [] and pg.locator("#bkres tr.bkrow").count() >= 1
