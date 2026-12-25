"""Fixes from the 25 Dec 2026 retest (phone R25-*, PH-07, PH-24; desktop D08 to D36; personas F11, NEW-01 to NEW-03; North Star C2, T2, T3).
Each test names the finding it guards. Sample-data tests use the fixture; layout checks on real data copy data/ to a scratch site."""
import json, pathlib, shutil, subprocess, sys, tempfile, importlib.util
import pytest
from conftest import ROOT, LAND_MAP
import mockserver
from test_burndown import open_bd, click_slot

SIGN = "localStorage.setItem('sd_auth','fa9304349b9d');"
spec = importlib.util.spec_from_file_location("refresh_r25", ROOT / "scripts" / "refresh.py"); RF = importlib.util.module_from_spec(spec); spec.loader.exec_module(RF)


def rect(pg, sel): return pg.evaluate("s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} }", sel)


@pytest.fixture(scope="module")
def real():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); data = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", data); RF.add_success(data)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, data); m.reset(); yield m; m.srv.shutdown()


def open_real(browser, real, w=1440, h=900, touch=False, hash_="#/bd"):
    c = browser.new_context(viewport={"width": w, "height": h}, **({"has_touch": True, "is_mobile": True} if touch else {}))
    c.add_init_script(SIGN)
    pg = c.new_page(); pg.errors = []; pg.on("pageerror", lambda e: pg.errors.append(str(e)[:200]))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(real.url + "/index.html" + hash_); pg.wait_for_function("LOADED && D.stories.length > 0"); return c, pg


def phone(ctx_factory, mock, w=390, h=844, hash_="#/map"):
    pg = ctx_factory(width=w, height=h, touch=True); pg.goto(mock.url + "/index.html" + hash_); pg.wait_for_function("LOADED"); pg.wait_for_timeout(150); return pg


# R25-N4: only the dismissing tap is swallowed; a genuine second tap 300 ms later works
def test_r25n4_second_tap_after_closing_an_info_box_works(ctx_factory, mock):
    pg = phone(ctx_factory, mock, hash_="#/people"); pg.wait_for_selector("#v-people .ibtn")
    b = pg.locator("#v-people .ibtn").first.bounding_box(); pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); pg.wait_for_selector("#gtip.pop:not([hidden])")
    t = pg.locator('#tabs [data-tab="backlog"]').bounding_box(); x, y = t["x"] + t["width"] / 2, t["y"] + t["height"] / 2
    pg.touchscreen.tap(x, y); pg.wait_for_timeout(60)
    assert pg.evaluate("location.hash") == "#/people" and pg.locator("#gtip").is_hidden()      # the first tap only closes the box (PH-03 kept)
    pg.wait_for_timeout(300); pg.touchscreen.tap(x, y); pg.wait_for_timeout(250)
    assert pg.evaluate("location.hash") == "#/backlog", "a genuine second tap must switch the page"


def test_r25n4_guard_compares_the_tap_not_a_time_window():
    src = (ROOT / "template.html").read_text()
    assert "tipSameTap" in src and "else tipSwallow = null" in src and "Date.now() - tipSwallow < 800" not in src


# R25-N2: Back with the Guide open ends the Guide only
@pytest.mark.parametrize("w", [1440, 390])
def test_r25n2_back_ends_the_guide_only(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=844, touch=w < 700); pg.goto(mock.url + "/index.html#/map"); pg.wait_for_function("LOADED && D.stories.length > 0")
    pg.evaluate("goTab('backlog'); goTab('map');"); pg.evaluate("startGuide()"); pg.wait_for_selector("#gd")
    pg.click('[data-gdsec="nav"]'); pg.wait_for_timeout(200)
    pg.go_back(); pg.wait_for_timeout(300)
    assert pg.locator("#gd").count() == 0 and pg.evaluate("[location.hash, tab]") == ["#/map", "map"]
    pg.go_back(); pg.wait_for_timeout(300); assert pg.evaluate("tab") == "backlog"      # the next Back steps through pages as before


def test_r25n2_guide_from_the_more_sheet_then_back(ctx_factory, mock):
    pg = phone(ctx_factory, mock, hash_="#/bd"); pg.tap("#tabmore"); pg.wait_for_selector("#moresheet.on")
    pg.tap('#moresheet [data-mx="guide"]'); pg.wait_for_selector("#gd"); pg.wait_for_timeout(300)
    assert pg.evaluate("history.state && history.state.ovl") == "g"
    pg.go_back(); pg.wait_for_timeout(300); assert pg.locator("#gd").count() == 0 and pg.evaluate("tab") == "bd"


def test_r25n2_leave_button_removes_its_history_entry(page):
    n0 = page.evaluate("history.length"); page.evaluate("startGuide()"); page.wait_for_selector("#gd"); page.click('[data-gd="leave"]'); page.wait_for_timeout(300)
    assert page.locator("#gd").count() == 0 and not page.evaluate("history.state && history.state.ovl")


# PH-07: with the keyboard up the first match is right under the search box
def test_ph07_backlog_search_results_sit_under_the_box(browser, real):
    c, pg = open_real(browser, real, 393, 516, True, "#/backlog")
    try:
        pg.tap("#bkq"); first = pg.evaluate("BK.items[0].t.split(' ')[0]"); pg.keyboard.type(first); pg.wait_for_timeout(400)
        q, r = rect(pg, "#bkq"), rect(pg, "#bkres tr.bkrow")
        assert q["t"] < 80 and r and r["t"] - q["b"] < 120 and r["t"] < 516 - 40, (q, r)
        assert pg.locator("#v-backlog .pplstats").count() == 0 and pg.locator("#v-backlog .bkh").count() == 0 and pg.locator(".tabs").is_hidden()
        pg.fill("#bkq", ""); pg.dispatch_event("#bkq", "input"); pg.wait_for_timeout(300); pg.locator("#bkq").blur(); pg.wait_for_timeout(100)
        assert pg.locator("#v-backlog .pplstats").count() == 1      # the tiles come back once the search is cleared
    finally: c.close()


# PH-24: the phone header is an app bar of about 15 percent of the first screen; theme and Sign out live in More
@pytest.mark.parametrize("w,h", [(390, 844), (320, 568)])
def test_ph24_phone_header_is_slim(ctx_factory, mock, w, h):
    pg = phone(ctx_factory, mock, w, h, "#/bd")
    hb = max(rect(pg, ".rfcard")["b"], rect(pg, "#guidebtn")["b"], rect(pg, "#fsprint")["b"])
    assert hb <= 0.17 * h + (40 if h < 600 else 0), hb      # 15 percent on a tall phone; 320 x 568 keeps two 44 px rows
    assert not pg.locator("#hdrend").is_visible() and not pg.locator("#fasof").is_visible()
    for sel in ("#guidebtn", "#rfbtn", "#ddbtn"):
        b = rect(pg, sel); assert b["h"] >= 44 and b["w"] >= 44 and b["r"] <= w, (sel, b)
    assert pg.evaluate("document.documentElement.scrollWidth") <= w
    f = pg.evaluate("(() => { const e = document.querySelector('.rfcard .fl'); return e.scrollWidth - e.clientWidth; })()"); assert f <= 2, f      # the refresh line fits
    pg.tap("#tabmore"); pg.wait_for_selector("#moresheet.on"); assert pg.locator('#moresheet [data-mx="theme"]').is_visible() and pg.locator('#moresheet [data-mx="signout"]').is_visible()
    pg.tap('#moresheet [data-mx="signout"]'); pg.wait_for_selector("#gate", state="visible"); assert pg.evaluate("localStorage.getItem('sd_auth')") is None


def test_ph24_desktop_header_unchanged(page):
    assert page.locator("#side #signout").is_visible() and page.locator("#side #themebtn").is_visible() and page.locator("#fasof").count() == 1 and page.locator("#bar .fl").first.is_visible()


# R25-N1: landscape phone, the header is one row and the page starts on the first screen
@pytest.mark.parametrize("w,h", [(863, 360), (568, 320)])
def test_r25n1_landscape_header_is_one_row(browser, mock, w, h):
    c = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True); c.add_init_script(LAND_MAP + SIGN)
    pg = c.new_page()
    try:
        pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_function("LOADED"); pg.wait_for_timeout(300)
        ih = pg.evaluate("innerHeight"); rf, g, sp = rect(pg, ".rfcard"), rect(pg, "#guidebtn"), rect(pg, "#fsprint")
        assert abs(rf["t"] - g["t"]) < 4 and abs(sp["t"] - g["t"]) < 4 and rf["b"] <= 0.25 * ih, (rf, g, sp, ih)
        bar = rect(pg, "#tabs"); title = rect(pg, "#v-bd .pgtitle"); assert title["b"] < bar["t"], (title, bar)
        assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
    finally: c.close()


# R25-N3, D10, C2: Overall shows each person's work left, time left and verdict near the top, and who is behind pace and why
def test_r25n3_overall_by_person_list(page):
    open_bd(page, "overall"); page.wait_for_selector("#bdpeople")
    assert rect(page, "#bdpeople")["t"] < rect(page, "#daywidgets")["t"]
    names = page.evaluate("CALC.rs.map(r => r.name)"); rows = page.locator("#bdplist .bdpr")
    assert rows.count() == len(names)
    for i, n in enumerate(names):
        t = rows.nth(i).inner_text(); r = page.evaluate(f"(() => {{ const r = CALC.rs[{i}]; return [f1(r.remain), f1(r.left), r.vd]; }})()")
        assert n in t and r[0] + " h" in t and r[1] + " h" in t and r[2] in t, (t, r)
    rows.nth(1).click(); assert page.evaluate("[bdView, bdWho]") == ["person", names[1]]


def test_c2_behind_pace_lists_the_reason(page):
    open_bd(page, "overall")
    page.evaluate("(() => { const p = BD.S24.people.Nikita; p.logs = {}; p.burn = {}; renderBd(); })()")
    b = page.locator("#bdbehind"); assert "Behind pace" in b.inner_text()
    row = b.locator(".bdbr", has_text="Nikita"); assert row.count() == 1
    r = page.evaluate("CALC.rs.find(x => x.name === 'Nikita')"); assert r["cl"] in ("warn", "bad")
    assert ("pace target by now is " + page.evaluate(f"f1({r['exp']})") + " h") in row.inner_text()
    row.click(); assert page.evaluate("[bdView, bdWho]") == ["person", "Nikita"]


def test_c2_everyone_on_pace_says_so(page):
    open_bd(page, "overall")
    if page.evaluate("CALC.rs.every(r => r.cl === 'ok')"): assert "Everyone is on pace" in page.inner_text("#bdbehind")
    else: assert "Behind pace" in page.inner_text("#bdbehind")


# T2: the last two finished sprints' success next to the current one
def test_t2_last_two_sprints_success(page):
    page.evaluate("BD.S22.success = { committed: 10, closed: 9, soFar: false }; BD.S23.success = { committed: 20, closed: 15, soFar: false };")
    open_bd(page, "overall"); t = page.inner_text("#prevsucc")
    assert "Sprint 23" in t and "75%" in t and "Sprint 22" in t and "90%" in t and t.index("Sprint 23") < t.index("Sprint 22"), t
    assert "3 closed / 6 committed" in page.inner_text("#wsuccess")


def test_t2_no_earlier_sprint_no_line(page):
    page.evaluate("Object.keys(BD).forEach(k => { if (k !== 'S24') BD[k].success = undefined; })"); open_bd(page, "overall")
    assert page.locator("#prevsucc").count() == 0


# T3: the Last refreshed card proves the pull and names the next scheduled pull; a tap opens the Pull log
def test_t3_refresh_card_proof_and_next_slot(page):
    t = page.inner_text("#rfpull"); assert "next 6:50 PM" in t, t      # the fixture clock is 4:40 PM IST
    page.evaluate("RUNS.push({ at: META.refreshedAt, trigger: 'schedule', ok: true, run: '51457293262', src: 'github-schedule' }); showMeta();")
    assert page.inner_text("#rfpull").startswith("Verified pull") and "ok" in page.get_attribute("#rfpull", "class")
    page.evaluate("RUNS = RUNS.filter(r => r.at !== META.refreshedAt); showMeta();"); assert "warn" in page.get_attribute("#rfpull", "class")
    page.click("#rfval"); assert page.evaluate("tab") == "log"


def test_t3_tap_on_the_refresh_text_opens_pull_log_on_a_phone(ctx_factory, mock):
    pg = phone(ctx_factory, mock, hash_="#/bd"); pg.tap("#rfval"); pg.wait_for_timeout(200); assert pg.evaluate("location.hash") == "#/log"
    pg.goto(mock.url + "/index.html#/bd"); pg.wait_for_function("LOADED"); pg.tap("#rfbtn"); pg.wait_for_timeout(200); assert pg.evaluate("tab") == "bd"      # Refresh keeps its own job


# D08: the leave table header (i) sits inside its cell and can be pressed
@pytest.mark.parametrize("w", [1280, 1440])
def test_d08_leave_header_info_inside_cell(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=900); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED && D.stories.length > 0")
    pg.evaluate("(() => { const wd = workDays(BD.S24.win); setLeave({ _all: [{ name: 'Sumit', date: wd[2], hours: 8 }] }); selOne = 'S24'; tab = 'bd'; bdView = 'overall'; show(); })()")
    r = pg.evaluate("(() => { const th = document.querySelector('#leavep table.lvg th:last-child'), b = th.querySelector('.ibtn'); b.scrollIntoView({ block: 'center' }); const a = th.getBoundingClientRect(), c = b.getBoundingClientRect(); return [c.left >= a.left - .5 && c.right <= a.right + .5, document.elementFromPoint(c.left + c.width / 2, c.top + c.height / 2) === b]; })()")
    assert r == [True, True], r


# D13: full screen, the chart fills the height until a day is clicked, then shrinks so the day detail fits under it
def test_d13_full_screen_chart_fills_then_shrinks(ctx_factory, mock):
    pg = ctx_factory(width=1440, height=900); pg.goto(mock.url + "/index.html"); open_bd(pg)
    pg.click("#fsbtn"); pg.wait_for_selector("#lcpanel.fs"); c = rect(pg, "#cw svg")
    assert c["b"] >= 900 - 70 and pg.evaluate("document.querySelector('#lcpanel').scrollHeight - innerHeight") <= 1, c
    click_slot(pg, 4); pg.wait_for_selector("#dayd:not([hidden])"); c2, d = rect(pg, "#cw svg"), rect(pg, "#dayd")
    assert c2["h"] < c["h"] - 150 and 0 <= d["t"] - c2["b"] <= 14 and d["t"] < 900 - 120, (c2, d)
    pg.click("[data-dayclose]"); pg.wait_for_timeout(200); assert rect(pg, "#cw svg")["b"] >= 900 - 70


# D14: the Now label sits next to its dot
@pytest.mark.parametrize("w", [1280, 1440, 390])
def test_d14_now_label_next_to_dot(browser, real, w):
    c, pg = open_real(browser, real, w, 900, w < 700)
    try:
        for who in pg.evaluate("['Team'].concat(Object.keys(BD[selOne].people))"):
            pg.evaluate(f"bdView = 'person'; bdWho = {json.dumps(who)}; renderBd();")
            if not pg.locator("#nowlbl").count(): continue
            d, l = rect(pg, "#nowdot"), rect(pg, "#nowlbl")
            gap = max(0, l["l"] - d["r"], d["l"] - l["r"]) + max(0, l["t"] - d["b"], d["t"] - l["b"])
            assert gap <= 30, (who, d, l)
    finally: c.close()


# D22: a range in another month switches the calendar to the From month
def test_d22_range_in_another_month_shows_the_from_month(page):
    page.evaluate("lvMe = 'Nikita'; tab = 'leave'; show();"); page.wait_for_selector("#lvedit")
    nxt = page.evaluate("(() => { const d = new Date(dUTC(todayIST())); d.setUTCMonth(d.getUTCMonth() + 2, 1); while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); })()")
    page.click('[data-lvpick="range"]'); page.fill("#lvfrom", nxt); page.dispatch_event("#lvfrom", "change"); page.fill("#lvto", nxt); page.dispatch_event("#lvto", "change"); page.click("#lvaddr")
    assert page.evaluate("lvMonth") == nxt[:7] and page.evaluate("lvSel") == [nxt]


# D32: a tooltip never covers its own (i)
@pytest.mark.parametrize("w,h", [(1024, 768), (1280, 800), (1920, 1080)])
def test_d32_tip_never_covers_its_button(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html#/how"); pg.wait_for_selector("#v-how .ibtn")
    n = pg.locator("#v-how .ibtn").count(); bad = []
    for i in range(n):
        b = pg.locator("#v-how .ibtn").nth(i)
        if not b.is_visible(): continue
        b.scroll_into_view_if_needed(); b.hover(); pg.wait_for_timeout(60)
        o = pg.evaluate(f"(() => {{ const b = document.querySelectorAll('#v-how .ibtn')[{i}].getBoundingClientRect(), t = document.querySelector('#gtip'); if (t.hidden) return false; const g = t.getBoundingClientRect(); return !(g.right <= b.left || g.left >= b.right || g.bottom <= b.top || g.top >= b.bottom); }})()")
        if o: bad.append(i)
        pg.mouse.move(1, 1); pg.wait_for_timeout(180)
    assert not bad, bad


# D33: the Guide ring around an (i) takes in its label, so it never sits on the words
def test_d33_guide_ring_holds_the_label(page):
    page.evaluate("startGuide()"); page.click('[data-gdsec="nav"]')
    for _ in range(6):
        st = page.evaluate("GUIDE[GD.list[GD.i]].sel")
        if st == "#tplan .ibtn": break
        page.click('[data-gd="next"]'); page.wait_for_timeout(350)
    assert page.evaluate("GUIDE[GD.list[GD.i]].sel") == "#tplan .ibtn"
    page.wait_for_timeout(400); h, th = rect(page, "#gdh"), page.evaluate("(() => { const r = document.querySelector('#tplan .ibtn').closest('th').getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; })()")
    assert h["l"] <= th["l"] + 1 and h["r"] >= th["r"] - 1 and h["t"] <= th["t"] + 1 and h["b"] >= th["b"] - 1, (h, th)


# D35: the Map uses the width of a wide screen
def test_d35_map_uses_the_width_at_1920(ctx_factory, mock):
    pg = ctx_factory(width=1920, height=1080); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    m = rect(pg, "#map"); right = pg.evaluate("Math.max(...[...document.querySelectorAll('#map .card')].map(c => c.getBoundingClientRect().right))")
    assert right >= m["r"] - 0.1 * m["w"], (right, m)
    pg2 = ctx_factory(width=1440, height=900); pg2.goto(mock.url + "/index.html"); pg2.wait_for_selector("#map .card"); assert "240px" in pg2.evaluate("getComputedStyle(document.querySelector('#map')).gridTemplateColumns")


# D36: at least 8 px between the level bar and the ticket key
@pytest.mark.parametrize("w", [1024, 390, 1440])
def test_d36_level_bar_gap(browser, real, w):
    c, pg = open_real(browser, real, w, 900, w < 700, "#/backlog")
    try:
        g = pg.evaluate("(() => { const td = document.querySelector('.bkt2 tr.bkrow>td:first-child'), b = td.querySelector('.bkid'), rg = document.createRange(); rg.selectNodeContents(b); return rg.getBoundingClientRect().left - td.getBoundingClientRect().left - 3; })()")
        assert g >= 6.5, g
    finally: c.close()


# F11: every leave day is listed, after the sprint too, under a plain heading
def test_f11_leave_after_the_sprint_listed_in_full(page):
    page.evaluate("(() => { const w = BD.S24.win, wd = workDays(w), a = nextWD(w[1]), b = nextWD(a), c = nextWD(b); window.__after = [a, b, c]; setLeave({ _all: [{ name: 'Nikita', date: wd[1], hours: 8 }].concat([a, b, c].map(d => ({ name: 'Nikita', date: d, hours: 8 }))) }); selOne = 'S24'; tab = 'bd'; bdView = 'overall'; show(); })()")
    assert page.inner_text("#lvafter").lower() == "leave after the sprint ends"
    rows = page.locator("#leavep table.lva tbody tr"); assert rows.count() == 1
    cells = [x.strip() for x in rows.first.locator("td").all_inner_texts()]
    assert cells[0] == "Nikita" and cells[1] == page.evaluate("mdRange(__after[0], __after[2])") and cells[2] == "3" and cells[3] == "24", cells
    assert "No, after the sprint" not in page.inner_text("#leavep table.lvg:not(.lva)")


# NEW-01: a long owner wraps inside its cell
@pytest.mark.parametrize("w", [1280, 1440])
@pytest.mark.parametrize("t", ["docs", "pts"])
def test_new01_owner_wraps(browser, real, w, t):
    c, pg = open_real(browser, real, w, 900, False, "#/" + t)
    try:
        pg.wait_for_selector(f"#v-{t} .cvt")
        pg.evaluate(f"(() => {{ const td = document.querySelector('#v-{t} .cvt td[data-l=\"Owner\"]'); if (td) td.querySelector('.v') ? td.querySelector('.v').textContent = OUT : td.textContent = OUT; }})()")
        over = pg.evaluate(f"[...document.querySelectorAll('#v-{t} .cvt td[data-l=\"Owner\"]')].filter(td => {{ const r = document.createRange(); r.selectNodeContents(td); return r.getBoundingClientRect().right > td.getBoundingClientRect().right + 1; }}).length")
        assert over == 0
    finally: c.close()


# NEW-02: Scrum and Burndown say what their task counts count
def test_new02_task_counts_say_what_they_count(page):
    page.click('[data-tab="people"]'); page.wait_for_selector("#v-people .pplstats")
    page.evaluate("pplWho = 'Everyone'; selOne = 'S24'; renderPeople();")
    assert "tasks now in Sprint 24" in page.inner_text("#v-people .pplstats")
    page.evaluate("BD.S24.success = { committed: 99, closed: 3, soFar: true }; renderPeople();")
    assert any(r[0] == "Burndown counts" and "3 of 99 tasks committed at the sprint end" in r[1] for r in page.evaluate("SCR.scTask")), page.evaluate("SCR.scTask")
    page.evaluate("goTab('bd'); bdView = 'overall'; renderBd();"); page.wait_for_selector("#wsuccess"); assert "3 closed / 99 committed at sprint end" in page.inner_text("#wsuccess")
    assert "Scrum counts only the tasks in the sprint now" in page.evaluate("TT.success.p")


# NEW-03: the "check this log" flag has a visible mark, a legend and works by tap
def test_new03_check_flag_visible_and_tappable(ctx_factory, mock):
    pg = phone(ctx_factory, mock, hash_="#/bd")
    pg.evaluate("(() => { const s = BD.S24, wd = workDays(s.win); s.people.Nikita.logs[wd[0]] = 13; selOne = 'S24'; bdView = 'person'; bdWho = 'Team'; renderBd(); })()")
    c = pg.locator("#dgrid .dgc.chk").first; assert c.count() == 1
    assert pg.evaluate("getComputedStyle(document.querySelector('#dgrid .dgc.chk'), '::after').content") == '"!"'
    assert "Check this log" in pg.inner_text("#dgridchk")
    c.scroll_into_view_if_needed(); pg.wait_for_timeout(250); b = c.bounding_box(); pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); pg.wait_for_selector(".dgtip:not([hidden])", timeout=3000)
    assert pg.locator(".dgtip").is_visible() and "13 h logged in one day" in pg.inner_text(".dgtip")
