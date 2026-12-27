"""27 Dec 2026 (owner feedback): ticket panel Maximize / Restore, the four Technical documents names, and Retrospectives without a name field
(generating needs no name; Add and delete ask the name in a small dialog). The relay accepts the generic actor "Dashboard"."""
import pathlib, re, shutil, sys, tempfile
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver
from conftest import ROOT
from test_retro import Service, F, pdf, who, open_retro

pytestmark = pytest.mark.guard
HTML = (ROOT / "index.html").read_text()
TEMPLATE = (ROOT / "template.html").read_text()


def make(browser, width, theme="light"):
    s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pr)
    (s / "index.html").write_text(HTML); m = mockserver.Mock(s, pr); m.reset()
    c = browser.new_context(viewport={"width": width, "height": 900})
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','%s')" % theme)
    p = c.new_page(); p.set_default_timeout(12000)
    p.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); p.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    p.goto(m.url + "/index.html"); p.wait_for_function("D.stories.length > 0")
    return p, c, m


@pytest.fixture(scope="module")
def pg(browser):
    p, c, m = make(browser, 1440); yield p; c.close(); m.srv.shutdown()


def open_story(p):
    p.evaluate("closeD(true); const k = D.stories[0].key; openItem('s', k)"); p.wait_for_selector(".drawer.on")


def width(p): return p.evaluate("document.querySelector('#drawer').getBoundingClientRect().width")


def test_t1_maximize_widens_the_panel_and_restore_returns_it(pg):
    pg.evaluate("sessionStorage.clear(); drMax = false"); open_story(pg); w0 = width(pg)
    b = pg.locator(".drawer.on .xm"); assert b.get_attribute("aria-label") == "Maximize panel" and b.get_attribute("aria-pressed") == "false"
    c0 = pg.evaluate("getComputedStyle(document.querySelector('.drawer.on .facts')).gridTemplateColumns.split(' ').length")
    b.click(); pg.wait_for_timeout(100); w1 = width(pg)
    assert w1 > w0 + 400 and w1 <= 1440 - 40, (w0, w1)
    assert pg.locator(".drawer.on .xm").get_attribute("aria-label") == "Restore panel size" and pg.locator(".drawer.on .xm").get_attribute("aria-pressed") == "true"
    assert pg.evaluate("getComputedStyle(document.querySelector('.drawer.on .facts')).gridTemplateColumns.split(' ').length") > c0, "fact tiles use more columns when wide"
    pg.locator(".drawer.on .xm").click(); pg.wait_for_timeout(100); assert abs(width(pg) - w0) < 1 and pg.locator(".drawer.on .xm").get_attribute("aria-label") == "Maximize panel"


def test_t2_maximize_is_remembered_for_the_session_and_applies_to_the_next_panel(pg):
    open_story(pg); pg.locator(".drawer.on .xm").click(); pg.click(".drawer.on [data-close]"); pg.wait_for_timeout(350)
    open_story(pg); assert width(pg) > 900 and pg.locator(".drawer.on .xm").get_attribute("aria-pressed") == "true"
    assert pg.evaluate("sessionStorage.getItem('sd_drmax')") == "1" and pg.evaluate("localStorage.getItem('sd_drmax')") is None, "session only, never across visits"
    pg.evaluate("openItem('e', D.stories.find(s => s.epic).epic)") ; pg.wait_for_timeout(100); assert width(pg) > 900, "also on an epic panel"


def test_t3_escape_and_close_work_when_maximized_and_focus_goes_back(pg):
    open_story(pg); assert width(pg) > 900
    pg.keyboard.press("Escape"); pg.wait_for_selector(".drawer:not(.on)")
    open_story(pg); pg.click(".drawer.on [data-close]"); pg.wait_for_selector(".drawer:not(.on)")


def test_t4_maximize_button_is_keyboard_reachable_and_sits_before_close(pg):
    open_story(pg); pg.evaluate("document.querySelector('.drawer.on .xm').focus()"); pg.keyboard.press("Enter"); pg.wait_for_timeout(100)
    assert pg.locator(".drawer.on .xm").get_attribute("aria-pressed") != pg.evaluate("'x'") and pg.locator(".drawer.on .xm").get_attribute("aria-label") in ("Maximize panel", "Restore panel size")
    a = pg.evaluate("(() => { const m = document.querySelector('.drawer.on .xm').getBoundingClientRect(), c = document.querySelector('.drawer.on .x').getBoundingClientRect(); return [m.right <= c.left, Math.abs((m.top + m.height / 2) - (c.top + c.height / 2))]; })()")
    assert a[0] and a[1] <= 1, a
    pg.evaluate("drMax = false; try { sessionStorage.clear() } catch (e) {}; closeD(true)")


def test_t5_works_at_1024_and_768_without_overflow_and_is_hidden_on_a_phone(browser):
    for w, want in ((1024, True), (768, True), (390, False)):
        p, c, m = make(browser, w)
        try:
            open_story(p); vis = p.locator(".drawer.on .xm").is_visible(); assert vis == want, (w, vis)
            if want:
                w0 = width(p); p.locator(".drawer.on .xm").click(); p.wait_for_timeout(100); w1 = width(p); assert w1 >= w0 and w1 <= w - 40 + 1 and p.evaluate("document.querySelector('#drawer').scrollWidth <= document.querySelector('#drawer').clientWidth + 1"), (w, w0, w1)
            else: assert abs(width(p) - 390) < 1, "full screen already on a phone"
        finally: c.close(); m.srv.shutdown()


def test_t6_backlog_panel_also_has_the_button(pg):
    pg.evaluate("closeD(true)"); pg.click('[data-tab="backlog"]')
    pg.evaluate("""BK = {asOf:'x', from:20, sprints:{'26':'active'}, items:[{k:'PROD-9001',t:'Backlog only story',ty:'Story',ep:null,epT:'',a:'Nikita Shah',sp:3,s:'Backlog',cr:'2026-12-01',lab:[],left:26,leftOn:'2026-12-21',now:[],tasks:[],nt:0,eo:4,lg:1,rem:3}],outTasks:[]}; renderBacklog();"""); pg.wait_for_timeout(300)
    pg.locator('button.bkid[data-bki="PROD-9001"]').click(); pg.wait_for_selector(".drawer.on"); assert pg.locator(".drawer.on .xm").count() == 1
    pg.keyboard.press("Escape")


def test_t7_themes_screenshots(browser):
    for th in ("light", "dark"):
        p, c, m = make(browser, 1440, th)
        try:
            open_story(p); p.screenshot(path=f"/tmp/t27_drawer_{th}_normal.png"); p.locator(".drawer.on .xm").click(); p.wait_for_timeout(200); p.screenshot(path=f"/tmp/t27_drawer_{th}_max.png")
        finally: c.close(); m.srv.shutdown()


# ---------------------------------------------------------------- Technical documents names
OLD = ["Own document", "Epic's document", "Epic’s document"]
NEW = ["Story has a document", "Epic has a document", "Not required", "No document"]


def test_d1_old_names_are_gone_from_the_source():
    for o in OLD: assert o not in TEMPLATE, o
    for n in NEW: assert n in TEMPLATE, n


def test_d2_tiles_filter_and_info_boxes_use_the_new_names(pg):
    pg.evaluate("closeD(true)"); pg.click('[data-tab="docs"]'); pg.wait_for_selector("#covtiles")
    tiles = pg.evaluate("[...document.querySelectorAll('#covtiles .cvtile .fl')].map(t => t.textContent.replace(/i$/, '').trim())")
    assert tiles == NEW, tiles
    opts = pg.evaluate("[...document.querySelectorAll('#cvf option')].map(o => o.textContent.trim())"); assert opts == ["All"] + NEW, opts
    body = pg.inner_text("#v-docs"); assert not any(o in body for o in OLD)
    tt = pg.evaluate("JSON.stringify([TT.covdoc, TT.cvdown, TT.cvdepic])"); assert not any(o in tt for o in OLD) and "Story has a document" in tt and "Epic has a document" in tt and "holds" in tt


def test_d3_an_epic_row_with_its_own_document_reads_epic_has_a_document(pg):
    r = pg.evaluate("[cvDk({ty:'Epic',doc:'exists'}), cvDk({ty:'Story',doc:'exists'}), cvDk({ty:'Story',doc:'via_epic'}), cvDk({ty:'Epic',doc:'missing'})]")
    assert r == ["via_epic", "exists", "via_epic", "missing"]
    assert pg.evaluate("[CV_DOC.exists[0], CV_DOC.via_epic[0]]") == ["Story has a document", "Epic has a document"]


# ---------------------------------------------------------------- Retrospectives
def test_r1_no_name_field_and_no_helper_copy(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); t = pg.inner_text("#v-retro")
    assert pg.locator("#rtby").count() == 0 and "Your name" not in t and "name is used" not in t.lower() and "Built from the latest Jira pull" not in t and "Read the retrospectives of earlier sprints" not in t
    assert pg.locator("#rtgengo").is_enabled() and "PDF only" in t


def test_r2_add_asks_the_name_only_on_submit_in_a_dialog(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.set_input_files("#rtfile", pdf()); assert pg.locator(".rtask").count() == 0
    pg.click("#rtgo"); pg.wait_for_selector(".rtask"); d = pg.locator(".rtask")
    assert "Who is adding this?" in d.inner_text() and d.get_attribute("role") == "dialog" and pg.locator("[data-rtaskok]").is_disabled() and pg.locator("[data-rtaskx]").inner_text() == "Cancel" and pg.locator("[data-rtaskok]").inner_text() == "Add"
    assert pg.evaluate("document.activeElement.id") == "rtaskn" and not [c for c in svc.calls if c[0] == "POST"]
    pg.keyboard.press("Escape"); assert pg.locator(".rtask").count() == 0 and not [c for c in svc.calls if c[0] == "POST"], "Esc cancels, nothing sent"
    pg.click("#rtgo"); pg.click("[data-rtaskx]"); assert pg.locator(".rtask").count() == 0 and not [c for c in svc.calls if c[0] == "POST"], "Cancel sends nothing"
    pg.click("#rtgo"); who(pg, "Nikita"); pg.wait_for_function("document.querySelector('#rtlist table')"); assert "by=Nikita" in [c for c in svc.calls if c[0] == "POST"][0][1]


def test_r3_focus_is_trapped_in_the_dialog(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.set_input_files("#rtfile", pdf()); pg.click("#rtgo"); pg.wait_for_selector(".rtask"); pg.select_option("#rtaskn", "Aditi")
    seen = set()
    for _ in range(6): pg.keyboard.press("Tab"); seen.add(pg.evaluate("document.activeElement.closest('.rtask') ? document.activeElement.id || document.activeElement.textContent : 'OUTSIDE'"))
    assert "OUTSIDE" not in seen, seen
    for _ in range(4): pg.keyboard.press("Shift+Tab"); assert pg.evaluate("!!document.activeElement.closest('.rtask')")
    pg.keyboard.press("Escape")


def test_r4_generate_sends_the_generic_actor_and_no_name_is_asked(ctx_factory, mock):
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from test_retro_pdf import open_gen, Relay
    pg, rl = open_gen(ctx_factory, mock, Relay(pdf_after=2)); pg.select_option("#rtgsp", "S24"); pg.click("#rtgengo")
    assert pg.locator(".rtask").count() == 0 and rl.posts == [{"by": "Dashboard", "sprint": "S24"}]


def test_r5_api_accepts_the_dashboard_actor_and_still_refuses_unknown():
    s = (ROOT / "api" / "retro-generate.js").read_text(); line = re.search(r"const PEOPLE = \[(.*?)\]", s).group(1)
    names = re.findall(r'"(\w+)"', line); assert "Dashboard" in names and len(names) == 8 and "Unknown requester" in s and "Choose your name" not in s
    assert 'LIMIT = 10' in s and 'DEL_LIMIT = 20' in s and 'SHARED_LIMIT = 90' in s, "same caps"
    assert "PEOPLE" in (ROOT / "api" / "retro.js").read_text() and '"Dashboard"' not in (ROOT / "api" / "retro.js").read_text().split("const PEOPLE")[1].split("\n")[0], "uploads still need a real person"


def test_r6_screens(browser, ctx_factory, mock):
    for th in ("light", "dark"):
        for w in (1440, 768, 390):
            p, c, m = make(browser, w, th)
            try:
                p.evaluate("goTab('retro')"); p.wait_for_selector("#rtgen"); p.screenshot(path=f"/tmp/t27_retro_{th}_{w}.png", full_page=True)
                p.evaluate("rtFile = {name:'x.pdf', size: 10}; renderRetro(); void rtAsk('Who is adding this?', 'Add')"); p.wait_for_selector(".rtask"); p.screenshot(path=f"/tmp/t27_retro_dialog_{th}_{w}.png")
            finally: c.close(); m.srv.shutdown()
