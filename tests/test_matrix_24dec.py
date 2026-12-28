"""Fixes from the 24 Dec 2026 matrix test round (desktop D01 to D37, phone PH-01 to PH-29, personas F01 to F18).
Each test names the finding it guards. Real-data tests copy data/ to a scratch site and add Sprint success the way every pull does (scripts/refresh.py add_success)."""
import importlib.util, json, pathlib, shutil, subprocess, sys, tempfile
import pytest
from conftest import ROOT, NOW, LAND_MAP
import mockserver

sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("retro_pdf_m", ROOT / "scripts" / "retro_pdf.py"); RP = importlib.util.module_from_spec(spec); spec.loader.exec_module(RP)
spec2 = importlib.util.spec_from_file_location("refresh_m", ROOT / "scripts" / "refresh.py"); RF = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(RF)
SIGN = "localStorage.setItem('sd_auth','fa9304349b9d');"


# ---------------------------------------------------------------- real-data site with Sprint success written as a pull writes it
@pytest.fixture(scope="module")
def real():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); data = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", data)
    RF.add_success(data)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, data); m.reset(); m.data_dir = data; yield m; m.srv.shutdown()


def open_real(browser, real, w=1440, h=900, touch=False, hash_="#/bd", init=""):
    c = browser.new_context(viewport={"width": w, "height": h}, **({"has_touch": True, "is_mobile": True} if touch else {}))
    c.add_init_script(SIGN + init)
    pg = c.new_page(); pg.errors = []; pg.on("pageerror", lambda e: pg.errors.append(str(e)[:200]))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(real.url + "/index.html" + hash_); pg.wait_for_function("LOADED && D.stories.length > 0"); return c, pg


# F01 and F09: one Sprint success rule. The page widget, burndown.json and the retrospective model agree for Sprints 22 to 26
def test_f01_sprint_success_agrees_on_page_file_and_pdf_model(browser, real):
    bd = json.loads((real.data_dir / "burndown.json").read_text()); D = RP.load_data(real.data_dir)
    c, pg = open_real(browser, real)
    try:
        for sp in ["S22", "S23", "S24", "S25", "S26"]:
            if sp not in bd or not bd[sp].get("win"): continue
            M = RP.model(D, sp); f = bd[sp]["success"]
            assert (f["committed"], f["closed"]) == (M["committed"], M["closed"]), sp
            pg.evaluate(f"selOne = '{sp}'; bdView = 'overall'; tab = 'bd'; show();")
            txt = pg.inner_text("#wsuccess")
            assert f"{M['closed']} closed / {M['committed']} committed" in txt, (sp, txt)
            assert ("so far" in txt.lower()) == bool(M["so_far"]), (sp, txt)      # F09: a running sprint is never labelled like a final result
        assert not pg.errors, pg.errors
    finally: c.close()


def test_f01_add_success_writes_every_dated_sprint_and_keeps_the_stamp(tmp_path):
    d = tmp_path / "data"; shutil.copytree(ROOT / "data", d); before = json.loads((d / "burndown.json").read_text())
    RF.add_success(d); after = json.loads((d / "burndown.json").read_text())
    for k, v in after.items():
        if isinstance(v, dict): assert v.get("asOf") == before[k].get("asOf")
        if isinstance(v, dict) and v.get("win") and k >= "S20": assert "success" in v and v["success"]["committed"] >= v["success"]["closed"], k


def test_f01_page_never_computes_its_own_success(page):
    src = page.evaluate("dayWidgets.toString()"); assert "succOf" in src and ".filter(t => t.d)" not in src
    page.evaluate("BD.S24.success = undefined; selOne = 'S24'; bdView = 'overall'; tab = 'bd'; show();")
    assert "Not worked out" in page.inner_text("#wsuccess")      # data from an older pull says so instead of guessing


# PH-01: Story points, Technical documents and Time logging are readable cards on a phone
@pytest.mark.parametrize("t", ["pts", "docs", "tlog"])
def test_ph01_coverage_pages_are_cards_on_a_phone(browser, real, t):
    c, pg = open_real(browser, real, 390, 844, True, "#/" + t)
    try:
        pg.wait_for_selector(f"#v-{t} .cvt tbody tr", state="attached")
        r = pg.evaluate(f"""() => {{ const rows = [...document.querySelectorAll('#v-{t} .cvt tbody tr')].slice(0, 12); return {{ sw: document.documentElement.scrollWidth, wide: rows.filter(x => x.getBoundingClientRect().right > innerWidth + 1).length,
          chips: rows.map(x => x.querySelector('.cvc')).filter(Boolean).filter(ch => {{ const b = ch.getBoundingClientRect(); return b.width > 0 && b.right <= innerWidth && b.left >= 0; }}).length, withChip: rows.filter(x => x.querySelector('.cvc')).length }}; }}""")
        assert r["sw"] <= 390 and r["wide"] == 0 and r["chips"] == r["withChip"], r
    finally: c.close()


# PH-02 and PH-17: the More sheet fits the screen and scrolls inside itself
@pytest.mark.parametrize("w,h", [(667, 375), (568, 320), (320, 568)])
def test_ph02_more_sheet_is_reachable(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    pg.evaluate("document.querySelector('#tabmore').click()"); pg.wait_for_selector("#moresheet.on")
    pg.wait_for_timeout(250)
    r = pg.evaluate("(() => { const s = document.querySelector('#moresheet').getBoundingClientRect(); return { top: s.top, bottom: s.bottom, vh: innerHeight }; })()")
    assert r["top"] >= 0 and r["bottom"] <= r["vh"] + 1, r
    last = pg.locator('#moresheet [data-mt="how"]'); last.scroll_into_view_if_needed(); last.tap(); pg.wait_for_function("tab === 'how'")


# PH-03 and PH-29: the tap that closes an (i) never presses what is underneath
def test_ph03_tap_outside_an_info_box_only_closes_it(ctx_factory, mock):
    from conftest import posts
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_selector("#v-bd [data-bdview]")
    pg.evaluate("window.scrollTo(0, 0)"); n0 = posts(mock)
    for sel, check in (("#rfbtn", lambda: posts(mock) == n0), ('[data-bdview="person"]', lambda: pg.evaluate("bdView") == "overall")):
        pg.evaluate("showTip(document.querySelector('#wsuccess .ibtn'))"); pg.wait_for_selector("#gtip:not([hidden])")
        b = pg.locator(sel).bounding_box(); g = pg.locator("#gtip").bounding_box()
        if g["y"] < b["y"] + b["height"] and b["y"] < g["y"] + g["height"] and g["x"] < b["x"] + b["width"] and b["x"] < g["x"] + g["width"]: continue      # the box covers this control: a tap there lands in the box
        pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); pg.wait_for_timeout(200)      # a finger tap where the control is, with no scrolling first
        assert check() and pg.evaluate("document.querySelector('#gtip').hidden"), sel
    pg.evaluate("hideTip()"); pg.wait_for_timeout(700); b = pg.locator('[data-bdview="person"]').bounding_box(); pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); pg.wait_for_function("bdView === 'person'")      # with no box open a tap works as normal


# PH-04 and F13: Back closes the open panel first, then returns to the previous page, never leaves the app
def test_ph04_back_closes_panel_then_previous_page(page):
    page.click('[data-tab="backlog"]'); page.wait_for_function("tab === 'backlog'"); assert page.evaluate("location.hash") == "#/backlog"
    page.click('[data-tab="map"]'); page.wait_for_function("tab === 'map'"); page.click('#map .card[data-s]'); page.wait_for_selector("#drawer.on")
    page.go_back(); page.wait_for_function("!document.querySelector('#drawer').classList.contains('on')"); assert page.evaluate("tab") == "map"
    page.go_back(); page.wait_for_function("tab === 'backlog'"); assert page.url.startswith("http")


# PH-15 and F14: the dashboard opens on Burndown; a chosen person is remembered
def test_ph15_opens_on_burndown_and_remembers_the_person(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html#/"); pg.wait_for_function("LOADED")      # a link with no page name: the default landing
    assert pg.evaluate("tab") == "bd" and pg.evaluate("location.hash") == "#/bd"
    pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Sumit"); pg.reload(); pg.wait_for_function("LOADED")
    assert pg.evaluate("bdWho") == "Sumit" and pg.evaluate("pplWho") == "Sumit"


# D05: Clear empties the Map choice and offers the running sprint with one tap
def test_d05_map_clear_asks_for_a_sprint(page):
    page.click("#ddbtn"); page.click('#ddact [data-q="none"]'); page.keyboard.press("Escape"); page.wait_for_selector("#mappick")
    assert page.evaluate("selMap.length") == 0 and "No sprint chosen" in page.inner_text("#mappick")
    page.click("#mappick [data-userun]"); page.wait_for_function("selMap.length === 1"); assert page.locator("#map .card").count() > 0


# D06, F12, D34: a sprint with no dates never gets invented capacity
def test_d06_sprint_without_dates_says_so(page):
    for t in ("cap", "bd"):
        page.evaluate(f"selOne = 'S20'; tab = '{t}'; show();")
        x = page.inner_text(f"#v-{t}"); assert "has no dates in Jira yet" in x and "64 h" not in x and "72 h" not in x, x


# F02: a long title with no spaces never widens the phone layout
def test_f02_long_unbroken_title_wraps(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    pg.evaluate("D.stories[0].title = 'https://canaryai.atlassian.net/' + 'A'.repeat(240); BK.items[0].t = 'B'.repeat(240); ingest();")
    for t in ("map", "people", "backlog", "bd"):
        pg.evaluate(f"goTab('{t}')"); pg.wait_for_timeout(120)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 391, t


# F03: files from different pulls are named on first load, with a reload button
def test_f03_mixed_pull_stamps_are_flagged(ctx_factory, mock):
    pg = ctx_factory()
    def meta(r):
        b = json.loads(r.fetch().text()); b["refreshedAt"] = "2026-11-13T12:00:00Z"; r.fulfill(status=200, body=json.dumps(b), content_type="application/json")
    pg.route("**/data/meta.json*", meta); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    assert pg.locator("#datawarn").is_visible() and "different Jira pulls" in pg.inner_text("#datawarn") and pg.locator("#datawarn [data-reload]").count() == 1


# F05: a missing burndown.json is named, and the page keeps the sprint the pull names
def test_f05_missing_burndown_is_named(ctx_factory, mock):
    pg = ctx_factory(); pg.route("**/data/burndown.json*", lambda r: r.fulfill(status=404, body="")); pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_function("LOADED")
    assert "burndown.json" in pg.inner_text("#datawarn") and "did not load" in pg.inner_text("#v-bd") and pg.evaluate("selOne") == "S24"
    assert "old" in pg.get_attribute("#rfdot", "class")


# F04 and D27: every backlog row says why it is here
def test_f04_every_backlog_row_has_a_reason(page):
    page.click('[data-tab="backlog"]'); page.wait_for_selector("#v-backlog .bkrow")
    t = page.inner_text("#v-backlog .bkt2"); assert "MOVED OUT" in t.upper() and "Not finished in Sprint" not in t and "Reason not recorded" not in t      # the group heading names the sprint; the row says only the date
    assert "Care Advantage" not in (ROOT / "data" / "backlog_notes.json").read_text()
    assert not page.locator("#datawarn").is_visible()      # no empty warning strip when the data is fine


# D04: the Backlog (i) is short; the pull steps live on How it works
def test_d04_backlog_box_is_short(page):
    tt = page.evaluate("[!!TT.bkdef.steps, !!TT.bkpull.steps, TT.bkdef.rows.length]"); assert tt == [False, True, 3]


# D01: the Remaining (h) (i) sits inside its own header cell
@pytest.mark.parametrize("w", [1280, 1440])
def test_d01_backlog_header_info_inside_its_cell(ctx_factory, mock, w):
    pg = ctx_factory(width=w); pg.goto(mock.url + "/index.html#/backlog"); pg.wait_for_selector("#v-backlog .bkt2")
    r = pg.evaluate("(() => { const th = [...document.querySelectorAll('#v-backlog .bkt2 th')].find(x => /Remaining/.test(x.textContent)), b = th.querySelector('.ibtn').getBoundingClientRect(), c = th.getBoundingClientRect(), hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return [b.right <= c.right + .5, !!hit && !!hit.closest('.ibtn')]; })()")
    assert r == [True, True], r


# PH-08 and PH-06: a phone Backlog card shows Where now, and the list starts on the first screen
def test_ph08_backlog_card_shows_where_now(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html#/backlog"); pg.wait_for_selector("#v-backlog .bkrow")
    r = pg.evaluate("(() => { const row = document.querySelector('#v-backlog .bkrow'), w = row.querySelector('td[data-l=\"Where now\"]'); return [getComputedStyle(w).display !== 'none', row.getBoundingClientRect().top < innerHeight, !!document.querySelector('#bkfb')]; })()")
    assert r == [True, True, True], r


# PH-05: on a phone the refresh progress lives in the header card; with a panel open it never covers it
def test_ph05_refresh_progress_never_covers_panels(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True, rf="{ poll: 200, expect: 20 }"); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    from conftest import ctl; ctl(mock, "ok", 3)
    pg.click("#rfbtn"); pg.wait_for_selector("#rfprog", state="visible")
    b = pg.locator("#rfprog").bounding_box(); assert b["x"] >= 0 and b["x"] + b["width"] <= 390 and pg.locator("#rfbtn").bounding_box()["y"] + 40 <= b["y"] + 4      # 26 Dec 2026: under the Refresh button, inside the screen


def test_ph05_progress_card_hidden_under_an_open_panel(page):
    page.evaluate("document.querySelector('#rfprog').hidden = false"); page.click('#map .card[data-s]'); page.wait_for_selector("#drawer.on")
    assert not page.locator("#rfprog").is_visible()


# PH-10 and PH-11: a big phone turned sideways keeps the phone layout; every (i) has a 44 px touch area
def test_ph10_landscape_phone_keeps_phone_layout(browser, mock):
    c = browser.new_context(viewport={"width": 852, "height": 393}, has_touch=True, is_mobile=True); c.add_init_script(SIGN + LAND_MAP); pg = c.new_page()
    try:
        pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED"); assert pg.evaluate("innerWidth") <= 720 and pg.evaluate("isNarrow()")
    finally: c.close()


def test_ph11_info_buttons_have_a_44px_touch_area(ctx_factory, mock):
    pg = ctx_factory(width=667, height=375, touch=True); pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_selector("#wsuccess .ibtn")
    r = pg.evaluate("(() => { const b = document.querySelector('#wsuccess .ibtn'); b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2; return [[20, 0], [-20, 0], [0, 20], [0, -20]].map(([x, y]) => { const e = document.elementFromPoint(cx + x, cy + y); return !!e && e.closest('.ibtn') === b; }); })()")
    assert all(r), r


# PH-12, PH-13, D22, D23: date range rules on the Leave page
def test_ph12_leave_range_rules(page):
    page.evaluate("lvMe = 'Nikita'; tab = 'leave'; show();"); page.wait_for_selector("#lvedit")
    page.fill("#lvfrom", "2026-11-16"); page.fill("#lvto", "2026-11-20")      # 27 Dec 2026: From and To fields again
    assert page.evaluate("lvSel.length") == 5 and page.inner_text("#lvsum") == "5 working days, 40 h"
    page.fill("#lvfrom", "2026-11-23"); page.fill("#lvto", "2026-11-24")
    assert page.evaluate("lvSel.length") == 2      # a new range replaces the selection
    page.fill("#lvfrom", "2026-11-25"); page.fill("#lvto", "2026-11-23"); assert page.inner_text("#lvsum") == "To is before From"


# PH-14: open epic and story headers stay on screen while scrolling
def test_ph14_scrum_headers_are_sticky(page):
    page.click('[data-tab="people"]'); page.wait_for_selector("#v-people .pe[open]>summary")
    assert page.evaluate("getComputedStyle(document.querySelector('#v-people .pe[open]>summary')).position") == "sticky"


# PH-16: Burndown leads with one answer
def test_ph16_burndown_hero(page):
    page.evaluate("tab = 'bd'; bdView = 'overall'; show();"); assert page.locator("#bdhero").count() == 0, "25 Dec 2026: Overall is back to the earlier layout, with no Whole team card"
    page.evaluate("bdView = 'person'; bdWho = 'Team'; renderBd();"); h = page.inner_text("#bdhero"); assert "h of work left" in h and "time left" in h
    page.evaluate("bdView = 'person'; bdWho = 'Sumit'; renderBd();"); assert page.locator("#bdhero .tag").count() == 1


# D10: Per person with Everyone repeats nothing from Overall
def test_d10_per_person_everyone_has_no_repeated_blocks(page):
    page.evaluate("tab = 'bd'; bdView = 'person'; bdWho = 'Team'; show();")
    src = page.evaluate("tipHtml.toString()"); assert "working days" not in page.inner_text("#bdhero") and "The work left is ${f1(" not in src      # the hover card says the number of hours once (the Per person blocks stay, see the report)


# D11 and F10: plain verdict words; no capacity with work open is never Achievable
def test_d11_f10_verdict_words(page):
    page.evaluate("tab = 'bd'; bdView = 'person'; bdWho = 'Team'; show();"); assert "Room of" not in page.inner_text("#tplan")
    r = page.evaluate("(() => { const s = BD.S24, wd = workDays(s.win), lv = wd.map(d => ({ name: 'Nikita', date: d, hours: 8 })); const p = person('Nikita', s.people.Nikita, wd, wd[3] + 'T12:00', wd[3], lv); return [p.capP, p.vd]; })()")
    assert r[0] == 0 and r[1] == "Not achievable", r


# D12, F15 (25 Dec 2026: the 12 h flag is removed): future leave shows L; a long day shows its hours with no flag
def test_d12_f15_daily_grid_marks(page):
    page.evaluate("(() => { const s = BD.S24, wd = workDays(s.win); setLeave({ _all: [{ name: 'Sumit', date: wd[wd.length - 1], hours: 8 }] }); s.people.Nikita.logs[wd[0]] = 13; tab = 'bd'; bdView = 'person'; bdWho = 'Team'; show(); })()")
    assert page.locator("#dgrid .dgc.lvf").count() >= 1 and page.locator("#dgrid .dgc.chk").count() == 0


# D16 and PH-23: one title on every page, no coloured dots
def test_d16_every_page_has_a_title(page):
    for t in ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]:
        page.evaluate(f"goTab('{t}')"); assert page.locator(f"#v-{t} .pgtitle").count() >= 1, t
    assert page.locator(".cvhead > i").count() == 0


# D18: one person order (alphabetical)
def test_d18_person_order_is_alphabetical(page):
    page.evaluate("tab = 'cap'; show();"); names = page.evaluate("MATH.cap.rows.map(r => r.n)"); assert names == sorted(names)
    page.evaluate("tab = 'bd'; bdView = 'person'; show();"); o = page.evaluate("[...document.querySelectorAll('#bdwho option')].slice(1).map(x => x.value)"); assert o == sorted(o)


# D19: a story without sub-tasks is shown once in Scrum
def test_d19_story_without_subtasks_shown_once(page):
    # 25 Dec retest: no extra row for a story with no sub-tasks; no tag (Chetan, 25 Dec: the "No sub-tasks" tag is removed) and the row does not open
    page.click('[data-tab="people"]'); page.wait_for_selector("#v-people .pe")
    page.evaluate("pplView = 'tree'; pplAll = true; renderPeople();")
    assert page.locator("#v-people .ptr", has_text="No sub-tasks: this user story counts as one task").count() == 0
    solo = page.locator("#v-people details.ps.solo")
    if solo.count():
        assert solo.first.locator(".nosub").count() == 0 and solo.first.locator(".ptasks").count() == 0
        was = solo.first.get_attribute("open"); solo.first.locator("summary .tt").click(); assert solo.first.get_attribute("open") == was      # nothing to open: a click changes nothing


# D02, D03, D09, D29, D30: chips centred, short headers with their (i) glued, over-logging shown
def test_d02_d09_d29_coverage_details(page):
    assert page.evaluate("(() => { const e = document.createElement('span'); e.className = 'cvc info'; document.body.appendChild(e); const m = getComputedStyle(e).marginBottom; e.remove(); return m; })()") == "0px"
    assert page.evaluate("CV_COLS.pts.map(c => c[0])")[3:6] == ["Estimate (h)", "Jira points", "From hours"]      # D09: short header labels on one line
    assert page.evaluate("cvTl({ has_estimate: true, est: 18.5, logged: 30 })[0]") == "Over by 11.5 h"


# D07: the (i) on the How it works update cards sits right after its label
def test_d07_how_info_next_to_label(page):
    page.evaluate("goTab('how')"); page.wait_for_selector("#hxm .hxs")
    g = page.evaluate("[...document.querySelectorAll('#hxm .hxs')].map(c => { const t = c.querySelector('b').getBoundingClientRect(), i = c.querySelector('.ibtn').getBoundingClientRect(); return Math.abs((t.top + t.height / 2) - (i.top + i.height / 2)); })")
    assert g and all(x <= 3 for x in g), g


# D24, PH-26, F17, F18: Retrospectives ask the name once, say why a button is off, list started sprints only
def test_d24_retro_name_once_and_reasons(page):
    page.evaluate("goTab('retro')"); page.wait_for_selector("#rtgen")
    assert page.locator("#rtby").count() == 0 and page.locator("#rtgby").count() == 0
    assert "Your name" not in page.inner_text("#v-retro") and "not switched on yet" not in page.inner_text("#rtlist")
    assert all(page.evaluate("rtSprints()")[i] != "S25" for i in range(len(page.evaluate("rtSprints()"))))


# D25 and F07: no break inside cron-job.org, unverified is not a warning colour, a passed slot is not Upcoming
def test_d25_f07_pull_log(page):
    page.evaluate("goTab('log')"); assert page.locator("#v-log .nw", has_text="cron-job.org").count() == 1
    assert "Due, waiting" in page.evaluate("pullModel.toString()")


# F06: the dot turns amber when a scheduled pull has not arrived, and the age is always shown
def test_f06_freshness(page):
    assert "ago" in page.get_attribute("#rfval", "title")
    assert page.evaluate("staleWhy(Date.parse('2026-11-13T02:00:00Z'), Date.parse('2026-11-13T11:10:00Z'))").startswith("The 10:50 AM scheduled pull")
    assert page.evaluate("staleWhy(Date.parse('2026-11-13T11:04:00Z'), Date.parse('2026-11-13T11:10:00Z'))") == ""


# PH-09, PH-18, PH-21, PH-22, PH-27, PH-28: phone polish
def test_phone_polish(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    assert pg.evaluate("(() => { const e = document.createElement('ol'); e.className = 'rtgsteps'; document.body.appendChild(e); const g = getComputedStyle(e).gridTemplateColumns; e.remove(); return g.trim().split(/\\s+/).length; })()") == 1
    pg.evaluate("goTab('how')"); assert pg.locator("#hxm").count() == 1
    pg.evaluate("goTab('people')"); assert pg.locator(".pfold button").first.inner_text() == "Expand all"
    ct = pg.evaluate("covTiles.toString()"); assert "Stories with no time logged" in ct and "Epics with no time logged" in ct      # 27 Dec 2026: the tiles name what they count
    pg.evaluate("startGuide(); guideStart(['nav'], false)"); pg.wait_for_function("/^Step 1 of/i.test(document.querySelector('#gdp .gdn').textContent)")


# PH-20: on a touch screen the day panel shows the tickets table once
def test_ph20_day_panel_table_once(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_function("LOADED")
    pg.evaluate("bdView = 'person'; renderBd(); bdDay = 2; renderDay();")
    if pg.locator("#dayd .tipin").count(): assert pg.locator("#dayd .dsum").count() == 0


# 25 Dec 2026: a Refresh button pull read by the Vercel function is proven by its pull id; only GitHub runs get the run link
def test_vercel_pull_rows_are_proven_without_a_run_link(page):
    v = {"ok": True, "ev": "vercel", "src": "button-vercel", "pull": "vp" + "a1" * 9, "req": "r1", "at": "2026-11-13T05:16:00Z", "trigger": "schedule"}
    assert page.evaluate("r => [proven(r), ghRun(r), SRCN['button-vercel']]", v) == [True, False, "Refresh button"]      # 26 Dec 2026: who started it is the Refresh button; where it ran (Vercel) is its own column
    assert page.evaluate("r => proven(r)", dict(v, pull="vp123")) is False
    assert "Reads Jira in a Vercel function (about 8 to 12 s)" in page.evaluate("JSON.stringify(TT.relay)") and "(1 s) + (6 s) + (1 s) = 8 s" in page.evaluate("JSON.stringify(TT.dquick)")


# F06 on a phone: the age is visible and the header card never runs into the Guide button
@pytest.mark.parametrize("w", [320, 390])
def test_f06_phone_header_shows_the_age_and_fits(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=640, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    # PH-24 (25 Dec 2026): Guide sits in the app bar row; the Last refreshed card is the slim row under it, full width, never overlapping Guide
    r = pg.evaluate("(() => { const a = document.querySelector('.rfcard').getBoundingClientRect(), g = document.querySelector('#guidebtn').getBoundingClientRect(), v = document.querySelector('#rfval'); return [a.top >= g.bottom - .5, a.bottom <= 0.22 * innerHeight, v.getBoundingClientRect().width > 0, document.documentElement.scrollWidth <= innerWidth]; })()")
    assert r == [True, True, True, True], r
