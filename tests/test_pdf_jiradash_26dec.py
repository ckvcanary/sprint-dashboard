"""Regression guard for the owner's 23 Dec request list ("jira dash.pdf", 13 pages), audited 26 Dec 2026.
Report: state/pdf-audit-jiradash-26dec.md. FIXED items are plain tests; PERSISTS items are xfail(strict=True):
when one is fixed the xfail turns into an XPASS failure, so remove the marker then.
Serves the CURRENT index.html and data/ on a local server (does not run build.py)."""
import pathlib, shutil, sys, tempfile
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver

pytestmark = pytest.mark.guard


@pytest.fixture(scope="module")
def jsite():
    s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pr)
    (s / "index.html").write_text((ROOT / "index.html").read_text()); shutil.copytree(ROOT / "assets", s / "assets")
    m = mockserver.Mock(s, pr); m.reset(); yield m; m.srv.shutdown()


def opn(browser, site, width=1440, scheme="dark"):
    c = browser.new_context(viewport={"width": width, "height": 900 if width > 700 else 844}, color_scheme=scheme)
    c.add_init_script(f"localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','{scheme}')")
    pg = c.new_page(); pg.set_default_timeout(12000)
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(site.url + "/index.html#/map"); pg.wait_for_function("D.stories.length > 0"); return c, pg


@pytest.fixture
def pgd(browser, jsite):
    c, pg = opn(browser, jsite); yield pg; c.close()


def tab(pg, t): pg.click(f'[data-tab="{t}"]'); pg.wait_for_timeout(450)


def tip(pg, sel):
    pg.locator(sel).first.hover(); pg.wait_for_timeout(250); return pg.evaluate("(document.querySelector('#gtip')||{}).innerText||''")


def open_tasks(pg):
    tab(pg, "people"); pg.locator('button:has-text("open")').nth(2).click(); pg.wait_for_selector(".scrow")


# ---- Page 1 and 2 (Scrum) ----
def test_01_all_levels_status_chips_share_one_column(pgd):
    tab(pgd, "people"); pgd.click("text=Expand all"); pgd.wait_for_timeout(400)
    xs = pgd.evaluate("[...document.querySelectorAll('#v-people .ptr .pst')].filter(e=>e.offsetParent).map(e=>Math.round(e.getBoundingClientRect().left))")
    assert len(xs) > 20 and len(set(xs)) == 1, sorted(set(xs))


def test_04_open_items_ticket_numbers_share_one_column(pgd):
    open_tasks(pgd)
    xs = pgd.evaluate("[...document.querySelectorAll('.scrow td:first-child')].map(e=>Math.round(e.getBoundingClientRect().left))")
    assert len(xs) > 10 and len(set(xs)) == 1


def test_05_open_items_rows_show_a_hover_and_pointer(pgd):
    open_tasks(pgd); row = pgd.locator(".scrow").nth(1); td = row.locator("td").first
    a = td.evaluate("e=>getComputedStyle(e).backgroundColor"); row.hover(); pgd.wait_for_timeout(250)
    assert td.evaluate("e=>getComputedStyle(e).backgroundColor") != a and row.evaluate("e=>getComputedStyle(e).cursor") == "pointer"


def test_05b_open_item_click_opens_the_panel(pgd):
    open_tasks(pgd); pgd.locator(".scrow").nth(1).click(); pgd.wait_for_selector(".drawer.on")


def test_06_open_items_have_search_and_filters(pgd):
    open_tasks(pgd); n = pgd.locator(".scrow").count()
    for s in ("#scq", "#scty", "#scow", "#scst"): assert pgd.locator(s).count() == 1, s
    pgd.fill("#scq", "4120"); pgd.wait_for_timeout(250); assert 0 < pgd.locator(".scrow").count() < n


# ---- Page 3 and 6 and 7 (capacity wording) ----
def test_07_capacity_info_box_says_planning_days_are_not_capacity(pgd):
    tab(pgd, "cap"); t = tip(pgd, '#v-cap th:has-text("Capacity") .ibtn')
    assert "Sprint Planning" in t and "not capacity" in t.lower() and "planning time" in t.lower(), t


def test_16_17_capacity_math_panel_is_summary_tiles_and_old_wording_is_gone(pgd):
    tab(pgd, "cap"); pgd.locator("#v-cap tbody tr", has_text="Nikita").first.click(); pgd.wait_for_timeout(400)
    t = pgd.evaluate("document.querySelector('#v-cap').innerText")
    assert "Show the working" in t and "WORK PLANNED" in t.upper() and "TIME AVAILABLE" in t.upper()
    assert "Sprint Planning days are not capacity" in t
    assert "per person, less leave" not in t


def test_18_burndown_worked_out_box_is_a_labelled_list_and_mentions_planning(pgd):
    tab(pgd, "bd"); t = pgd.evaluate("document.querySelector('#v-bd').innerText")
    assert "HOW THIS IS WORKED OUT" in t.upper() and "Capacity per person" in t and "Sprint Planning days are not capacity" in t


# ---- Page 8 ----
def test_19_capacity_row_chevron_does_not_run_into_the_name(pgd):
    tab(pgd, "cap"); r = pgd.locator("#v-cap tbody tr").nth(2); r.hover(); pgd.wait_for_timeout(200)
    res = pgd.evaluate("""() => { const c = document.querySelectorAll('#v-cap tbody tr')[2].cells[0], w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT); let lab; while (w.nextNode()) { if (w.currentNode.textContent.trim()) { lab = w.currentNode; break; } }
      const g = document.createRange(); g.selectNodeContents(lab); const l = g.getBoundingClientRect(), cr = c.getBoundingClientRect(); return [l.left - cr.left, cr.width]; }""")
    assert res[0] >= 24, res      # the label starts at least 24 px in, clear of the chevron


# ---- Page 9 ----
def test_20_21_leave_tables_have_no_hours_available_per_day_and_no_day_ranges(pgd):
    tab(pgd, "bd"); t = pgd.evaluate("document.querySelector('#v-bd').innerText") + pgd.evaluate("(tab=>{return ''})(0)")
    tab(pgd, "leave"); t += pgd.evaluate("document.querySelector('#v-leave').innerText")
    low = t.lower()
    assert "available per day" not in low and "hours available" not in low
    import re
    assert not re.search(r"day \d+ to \d+ of \d+", low)
    assert "counts toward capacity" in low


@pytest.mark.parametrize("t,form", [("docs", True), ("pts", False), ("tlog", False)])
def test_22_to_25_documents_points_timelog_pages_have_filter_and_person(pgd, t, form):
    tab(pgd, t); assert pgd.locator(f"#v-{t} .cvrow, #v-{t} table").count() > 0
    pgd.click("#cvfb"); pgd.wait_for_timeout(250)
    assert pgd.locator("#cvwho").count() == 1 and pgd.locator("#cvlvl").count() == 1 and pgd.locator("#cvst").count() == 1
    assert (pgd.locator("#cvform").count() == 1) is form


def test_23_docs_distinguishes_four_states_including_not_required(pgd):
    tab(pgd, "docs"); t = pgd.evaluate("document.querySelector('#v-docs').innerText")
    for w in ("OWN DOCUMENT", "NOT REQUIRED", "NO DOCUMENT", "EPIC'S DOCUMENT"): assert w in t.upper(), w


def test_26_story_without_subtasks_gets_points_from_its_own_hours(pgd):
    tab(pgd, "pts"); t = pgd.evaluate("document.querySelector('#v-pts').innerText")
    assert "counts its own estimate as one task" in t
    row = pgd.locator("#v-pts tbody tr", has_text="PROD-4120").first        # a story with no sub-tasks and its own estimate
    cells = row.evaluate("r=>[...r.cells].map(c=>c.innerText.trim())") if row.count() else None
    if cells: assert cells[5] not in ("", "–"), cells


# ---- Page 4 and 5 ----
def test_10_backlog_rows_have_hover_and_pointer(pgd):
    tab(pgd, "backlog"); r = pgd.locator("tr[data-bkr]").first; td = r.locator("td").first
    a = td.evaluate("e=>getComputedStyle(e).backgroundColor"); r.hover(); pgd.wait_for_timeout(250)
    assert td.evaluate("e=>getComputedStyle(e).backgroundColor") != a and r.evaluate("e=>getComputedStyle(e).cursor") == "pointer"
    assert r.locator("button.bkid").count() == 1


def test_08_backlog_shows_tasks_moved_in_under_another_story(pgd):
    tab(pgd, "backlog"); pgd.locator("tr[data-bkr] td").nth(1).click(position={"x": 200, "y": 6}); pgd.wait_for_timeout(400)
    for i in range(1, 6):
        t = pgd.evaluate("document.querySelector('#v-backlog').innerText")
        if "Moved here from PROD-" in t: break
        pgd.locator("tr[data-bkr]").nth(i).locator("td").nth(1).click(position={"x": 200, "y": 6}); pgd.wait_for_timeout(300)
    assert "Moved here from PROD-" in t and "tasks were moved in from another story" in t


def test_11_12_retrospectives_page_can_generate_and_add(pgd):
    tab(pgd, "retro"); t = pgd.evaluate("document.querySelector('#v-retro').innerText")
    assert "Generate retrospective PDF" in t and "Add a retrospective" in t and "PDF only" in t


def test_13_generator_covers_the_mandatory_pages():
    src = (ROOT / "scripts" / "retro_pdf.py").read_text().lower()
    for w in ("contents", "documentation-task", "themes", "epic", "success"): assert w in src, w


# ---- Page 13 ----
def test_34_guide_covers_the_new_pages(pgd):
    tabs = pgd.evaluate("GUIDE.map(s => s.tab)")
    for t in ("docs", "pts", "tlog", "retro", "backlog", "people"): assert t in tabs, t


def test_37_menu_is_grouped_into_four_parents(pgd):
    t = pgd.evaluate("document.body.innerText")
    for g in ("WORK", "PROGRESS", "DOCUMENTS", "SYSTEM"): assert g in t, g


# ---------------- PERSISTS: strict xfail ----------------
@pytest.mark.xfail(strict=True, reason="Page 1: the ticket panel tiles still read 'USER STORIES, ALL SPRINTS' and 'STORY POINTS, TOTAL OF ITS USER STORIES IN ALL SPRINTS' (owner: the all-sprints line is confusing)")
def test_03_epic_panel_has_no_all_sprints_wording(pgd):
    tab(pgd, "people"); pgd.click("text=Expand all"); pgd.locator(".pdet").first.click(); pgd.wait_for_selector(".drawer.on")
    assert "ALL SPRINTS" not in pgd.evaluate("document.querySelector('.drawer').innerText").upper()


@pytest.mark.xfail(strict=True, reason="Page 10: the TYPE (i) box lists Epic, User story, Sub-task but not the column's own values 'Task' and 'User story, no tasks'")
def test_28_type_info_box_lists_every_value_of_the_column(pgd):
    open_tasks(pgd); t = tip(pgd, '.sctbl th:has-text("Type") .ibtn')
    for v in pgd.evaluate("[...document.querySelectorAll('#scty option')].map(o=>o.value).filter(v=>v!=='All')"): assert v in t, v


@pytest.mark.xfail(strict=True, reason="Page 4: clicking a Backlog row expands its tasks; the right-hand ticket panel opens only from the ticket number")
def test_10b_backlog_row_click_opens_the_right_panel(pgd):
    tab(pgd, "backlog"); pgd.locator("tr[data-bkr] td").nth(1).click(position={"x": 200, "y": 6}); pgd.wait_for_timeout(500)
    assert pgd.locator(".drawer.on").count() == 1


@pytest.mark.xfail(strict=True, reason="Page 4: the ticket number in a Backlog row (button.bkid, title 'Open the ticket panel') opens nothing: no right-hand panel, no expansion")
def test_10c_backlog_ticket_number_opens_the_right_panel(pgd):
    tab(pgd, "backlog"); pgd.locator("button.bkid").first.click(); pgd.wait_for_selector(".drawer.on", timeout=3000)


@pytest.mark.xfail(strict=True, reason="Page 4: board_memory.json holds a 'discrepancies' list but the Backlog page never shows it (the Board check strip is a plain statement)")
def test_09_backlog_shows_discrepancies_against_the_remembered_board(pgd):
    tab(pgd, "backlog"); assert "discrepan" in pgd.evaluate("document.querySelector('#v-backlog').innerText").lower()


@pytest.mark.xfail(strict=True, reason="Page 11: Time logging has no Overall / Per person / story / epic switch; only Person and Level filters in the Filter popover")
def test_29_time_logging_has_overall_and_per_person_views(pgd):
    tab(pgd, "tlog"); assert pgd.locator("#v-tlog [data-tlview], #v-tlog .seg").count() > 0
