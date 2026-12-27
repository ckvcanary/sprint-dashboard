"""18 Dec 2026 review: linked work items say status AND sprint, epics never described as 'no deployment', calendar badge never covers a day number, table header alignment."""
import json, pytest
from test_burndown_math import load
from test_people_leave import leave_page
from test_backlog import open_backlog, DATA

pytestmark = pytest.mark.math
LEAVE = {"_all": [{"name": n, "date": d, "hours": 8} for n in ("Sumit", "Aditi") for d in ("2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31")]}


def boxes_overlap(a, b): return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])


@pytest.mark.parametrize("width", [320, 360, 390, 430, 720, 1024, 1440])
def test_leave_badge_never_covers_the_day_number(ctx_factory, mock, width):
    pg = leave_page(ctx_factory, mock, saved=LEAVE, width=width)
    pg.evaluate("() => { const m = document.querySelector('#lvmt'); }")
    for _ in range(2):                       # December 2026 is two months ahead of the sample sprint data: step the month until the badges show
        if pg.locator("#lvcal .lvd .o").count(): break
        pg.click("#lvnext") if pg.locator("#lvnext").count() else None
    bad = pg.evaluate("""() => [...document.querySelectorAll('#lvcal .lvd[data-d]')].map(c => { const o = c.querySelector('.o'); if (!o) return null;
        const r = document.createRange(), n = [...c.childNodes].find(x => x.nodeType === 3 && x.textContent.trim()) || c.querySelector('.n'); if (!n) return null; r.selectNodeContents(n);
        const a = r.getBoundingClientRect(), b = o.getBoundingClientRect(); const hit = !(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top); return hit ? c.dataset.d : null; }).filter(Boolean)""")
    assert bad == [], f"badge covers the number on {bad} at {width}px"


def test_table_headers_with_an_info_button_sit_on_the_same_line(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    tops = pg.evaluate("""() => [...document.querySelectorAll('.bkt2')].map(tb => [...tb.querySelectorAll('thead th')].map(th => { const w = document.createTreeWalker(th, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (n.textContent.trim()) { const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); return [Math.round(b.top * 2) / 2, Math.round(b.bottom * 2) / 2]; } return null; }).filter(Boolean))""")
    for tb in tops: assert len(tb) >= 5 and max(t[0] for t in tb) - min(t[0] for t in tb) <= 1, f"header text is not on one line: {tb}"
    gaps = pg.evaluate("""() => [...document.querySelectorAll('.bkt2 thead th .ibtn')].map(i => { const p = i.previousSibling; const r = document.createRange(); r.selectNodeContents(p); return Math.round(i.getBoundingClientRect().left - r.getBoundingClientRect().right); })""")
    assert gaps and all(g >= 6 for g in gaps), f"the (i) touches the label: {gaps}"


def test_closed_box_never_says_epics_have_no_deployment(page):
    t = page.evaluate("() => JSON.stringify(TT.closed) + JSON.stringify(TT.success)")
    assert "For user stories and sub-tasks, Done means the work does not involve any deployment" in t
    assert "An epic can include deployments" in t or "an epic can include deployments" in t
    assert "Epic is closed in" in t and "User story is closed in" in t and "Sub-task is closed in" in t      # the Sprint success box lists what closes each kind of ticket


def test_info_boxes_use_the_one_planning_day_convention(page):
    t = page.evaluate("() => JSON.stringify(TT.day) + JSON.stringify(TT.capday)")
    assert "The first 2 are Sprint Planning" not in t and "(6) − (1) = 5 of 9" in t


def test_a_linked_item_says_its_status_and_its_sprint(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline")
    html = pg.evaluate("""() => { const k = Object.keys(D.info).find(x => D.info[x].lk && D.info[x].lk.length) || 'X'; D.info[k].lk = [{t: 'relates to', k: 'PROD-9', s: 'Linked story', st: 'Backlog', sp: 'Sprint 26'}, {t: 'relates to', k: 'PROD-8', s: 'Other', st: 'Backlog', sp: ''}, {t: 'relates to', k: 'PROD-7', s: 'Old', st: 'Done'}]; return linkBlock(k); }""")
    assert "Status: Backlog · In Sprint 26" in html and "Status: Backlog · Not in an active or coming sprint" in html
    assert "Status: Done<" in html and "In Sprint" not in html.split("PROD-7")[1]


def test_retro_buttons_have_room_between_them(ctx_factory, mock):
    from test_retro import open_retro, Service, F
    pg, svc = open_retro(ctx_factory, mock, Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z")]))
    gaps = pg.evaluate("() => [...document.querySelectorAll('.rtact')].map(c => { const b = [...c.querySelectorAll('button,a')]; return b.slice(1).map((x, i) => Math.round(x.getBoundingClientRect().left - b[i].getBoundingClientRect().right)); }).flat()")
    assert gaps and all(g >= 8 for g in gaps), gaps


# ---- Scrum page: the first tile of each view says what is closed at that level, with an (i) that says what closed and open mean
EPIC_C = ["Done"]; STORY_C = ["Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"]; TASK_C = ["Done", "Fixed", "Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Invalid", "Deferred"]
INDEP = """([ec, sc, tc]) => { const sp = selOne, E = {}; (D.epics || []).forEach(e => E[e.key] = e);
  const st = D.stories.filter(s => s.sprint === sp && !(s.a === 'Edgar')), eps = [...new Set(st.map(s => s.epic).filter(Boolean))];
  const tasks = st.flatMap(s => s.tasks.length ? s.tasks.filter(t => t.a !== 'Edgar').map(t => [t.s, 1]) : [[s.s, 0]]);
  return { epic: [eps.filter(k => E[k] && ec.includes(E[k].s)).length, eps.filter(k => E[k]).length], story: [st.filter(s => sc.includes(s.s)).length, st.length], task: [tasks.filter(([s, t]) => (t ? tc : sc).includes(s)).length, tasks.length] }; }"""


def scrum(pg, view):
    pg.evaluate("tab = 'people'; show()"); pg.wait_for_selector("#v-people .pplstats"); pg.click(f'[data-pv="{view}"]'); pg.wait_for_selector(f'[data-pv="{view}"][aria-selected="true"]')
    return pg.evaluate("[...document.querySelectorAll('#v-people .pplstats .stat')].map(s => [s.querySelector('.fl').textContent.trim().replace(/i$/, ''), s.querySelector('b').innerText.trim()])")


def test_scrum_tiles_name_the_level_and_count_it_right(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline")
    pg.evaluate("pplWho = 'Everyone'")
    exp = pg.evaluate(INDEP, [EPIC_C, STORY_C, TASK_C])
    t = scrum(pg, "epic"); assert [x[0] for x in t] == ["Epics closed", "Epics open", "Original estimate"], t
    assert t[0][1] == f"{exp['epic'][0]} of {exp['epic'][1]}" and t[1][1] == str(exp["epic"][1] - exp["epic"][0]), (t, exp)
    t = scrum(pg, "story"); assert [x[0] for x in t][:2] == ["User stories closed", "User stories open"] and t[0][1] == f"{exp['story'][0]} of {exp['story'][1]}", (t, exp)
    t = scrum(pg, "task"); assert [x[0] for x in t][:2] == ["Tasks closed", "Tasks open"] and t[0][1] == f"{exp['task'][0]} of {exp['task'][1]}", (t, exp)
    t = scrum(pg, "tree"); assert [x[0] for x in t] == ["Epics closed", "User stories closed", "Tasks closed", "All levels closed", "Original estimate"], t
    tot = [exp[k][0] for k in ("epic", "story", "task")], [exp[k][1] for k in ("epic", "story", "task")]
    assert t[3][1] == f"{sum(tot[0])} of {sum(tot[1])}", (t, exp)


def test_scrum_closed_tiles_have_an_info_box_with_live_numbers(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline"); pg.evaluate("pplWho = 'Everyone'")
    scrum(pg, "tree")
    for i, (title, must) in enumerate([("Epics closed", "Done"), ("User stories closed", "Deployed to Prod"), ("Tasks closed", "Invalid"), ("All levels closed", "Deployed to UAT")]):
        pg.locator("#v-people .pplstats .stat").nth(i).locator(".ibtn").hover(); pg.wait_for_selector("#gtip:visible"); x = pg.locator("#gtip").inner_text()
        assert x.startswith(title) and must in x and "Open" in x and "Calculation" in x.replace("CALCULATION", "Calculation"), (title, x)
        pg.mouse.move(5, 5)
    pg.locator("#v-people .pplstats .stat").nth(0).locator(".ibtn").hover(); pg.wait_for_selector("#gtip:visible")
    assert "An epic can include deployments" in pg.locator("#gtip").inner_text()


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1440])
@pytest.mark.parametrize("view", ["epic", "story", "task", "tree"])
def test_scrum_tiles_fit_every_screen(ctx_factory, mock, width, view):
    pg, M, info = load(ctx_factory, mock, "baseline", width=width); pg.evaluate("pplWho = 'Everyone'")
    scrum(pg, view)
    r = pg.evaluate("() => { const out = []; for (const s of document.querySelectorAll('#v-people .pplstats .stat')) { const b = s.getBoundingClientRect(); if (b.right > innerWidth + 1 || b.left < -1) out.push('outside'); if (s.scrollWidth > s.clientWidth + 1) out.push('overflow ' + s.innerText.slice(0, 20)); for (const c of s.children) if (c.getBoundingClientRect().right > b.right + 1) out.push('child out ' + c.className); } if (document.documentElement.scrollWidth > innerWidth + 1) out.push('page scrolls'); return out; }")
    assert r == [], r


def test_retro_action_cell_is_a_real_table_cell_so_rows_line_up_with_the_header(ctx_factory, mock):
    from test_retro import open_retro, Service, F
    pg, svc = open_retro(ctx_factory, mock, Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z")]))
    r = pg.evaluate("""() => { const td = document.querySelector('.rtact'), tr = td.closest('tr'), th = td.closest('table').querySelector('thead tr');
        return { disp: getComputedStyle(td).display, rowR: Math.round(tr.getBoundingClientRect().right), headR: Math.round(th.getBoundingClientRect().right), tdR: Math.round(td.getBoundingClientRect().right) }; }""")
    assert r["disp"] == "table-cell" and abs(r["rowR"] - r["headR"]) <= 1 and abs(r["tdR"] - r["headR"]) <= 1, r


def test_retro_add_button_shows_a_spinner_and_real_progress_while_adding(ctx_factory, mock):
    from test_retro import open_retro
    pg, svc = open_retro(ctx_factory, mock)
    pg.evaluate("RT.busy = true; RT.pct = 0; renderRetro(); rtProgress(42)")
    b = pg.locator("#rtgo")
    pg.wait_for_function("document.querySelector('#rtgo .rtpct') && document.querySelector('#rtgo .rtpct').textContent === 'Adding 42%'", timeout=8000)      # 26 Dec 2026: the percentage is smoothed up from 0 (rtProgress), so wait for it to arrive
    assert b.locator(".rtspin").count() == 1 and "Adding 42%" in b.inner_text() and b.get_attribute("aria-busy") == "true"
    assert pg.evaluate("getComputedStyle(document.querySelector('#rtgo .rtspin')).animationName") == "rtsp"
    assert pg.evaluate("document.querySelector('#rtgo .rtbar').style.transform") == "scaleX(0.42)"      # the bar is full width scaled by the percentage (smooth bar, 26 Dec 2026)
    pg.evaluate("RT.busy = false; renderRetro()"); assert b.inner_text().strip() == "Add" and b.locator(".rtspin").count() == 0


# ---- a person filter must match what is listed: items owned by that person, and items owned by others say so
def _scrum_rows(pg):
    return pg.evaluate("""() => { const out = []; let sec = 'own';
      for (const el of document.querySelectorAll('#v-people .plist, #v-people .psec2')) { if (el.classList.contains('psec2')) { sec = 'other'; continue; }
        for (const r of el.querySelectorAll('.ptr:not(.hd)')) out.push([sec, r.dataset.pkey, (r.querySelector('.who') || {}).innerText || '']); }
      return out; }""")


@pytest.mark.parametrize("view,kind", [("epic", "e"), ("story", "s")])
def test_scrum_person_filter_lists_their_own_items_and_marks_the_rest(ctx_factory, mock, view, kind):
    pg, M, info = load(ctx_factory, mock, "baseline")
    # make one epic and one story belong to someone else while the chosen person still has tasks inside
    who = pg.evaluate("""() => { const sp = selOne, st = D.stories.filter(s => s.sprint === sp && s.tasks.length && s.epic); const s = st[0]; const p = s.tasks[0].a;
        s.a = 'Somebody'; const e = D.epics.find(x => x.key === s.epic); if (e) e.a = 'Somebody'; ingest(); pplWho = p; return p; }""")
    pg.evaluate("tab = 'people'; show()"); pg.wait_for_selector("#pplwho"); pg.click(f'[data-pv="{view}"]'); pg.wait_for_timeout(200)
    rows = _scrum_rows(pg)
    for sec, key, shown in rows:
        real = pg.evaluate("([k, kind]) => kind === 'e' ? ((E[k] || {}).a || '') : ((S[k] || {}).a || '')", [key, kind])
        if sec == "own": assert real == who, (view, key, real, who)
        else: assert real != who and real.split()[0] in shown, (view, key, real, shown)
    assert any(r[0] == "other" for r in rows), "the epic or story owned by someone else is listed in its own section"
    assert f"owned by others, with {who}'s tasks" in pg.locator("#v-people").inner_text()


def test_backlog_person_filter_counts_only_that_persons_work_and_marks_others_stories(ctx_factory, mock):
    data = json.loads(json.dumps(DATA)); data["items"][0]["tasks"][0]["a"] = "Sumit"          # Sumit has a task inside Nikita's story PROD-8001
    pg = open_backlog(ctx_factory, mock, data=data); pg.select_option("#bkwho", "Sumit"); pg.wait_for_timeout(200)
    rows = {r.get_attribute("data-bkr"): r.inner_text() for r in pg.locator("tr[data-bkr]").all()}
    assert "Owned by Nikita. Sumit has 1 open task here (8 h)." in rows["PROD-8001"] and "Owned by" not in rows["PROD-8002"]
    stats = pg.locator("#v-backlog .pplstats .stat b").all_inner_texts()
    assert stats[1] == "2" and stats[2] == "48 h", stats        # (Sumit's PROD-8001 task: 10 h - 2 h = 8 h) + (PROD-8002: 40 h) = 48 h; 2 open tasks


@pytest.mark.parametrize("width", [390, 768, 1024, 1440, 1920])
def test_scrum_tree_headers_stay_on_one_line_with_an_owner_tag(ctx_factory, mock, width):
    pg, M, info = load(ctx_factory, mock, "baseline", width=width)
    pg.evaluate("""() => { const sp = selOne, s = D.stories.filter(x => x.sprint === sp && x.tasks.length && x.epic)[0]; const p = s.tasks[0].a;
        s.a = 'Somebody Else'; const e = D.epics.find(x => x.key === s.epic); if (e) e.a = 'Somebody Else'; ingest(); pplWho = p; pplView = 'tree'; pplAll = true; tab = 'people'; show(); }""")
    pg.wait_for_selector("#v-people details.pe"); pg.wait_for_timeout(200)
    assert pg.locator("#v-people .pown").count() >= 1, "an epic or story owned by someone else carries an owner tag"
    bad = pg.evaluate("""() => { const out = [];
      for (const sm of document.querySelectorAll('#v-people details > summary')) { const box = sm.getBoundingClientRect(), d = sm.querySelector('.pdet'), tt = sm.querySelector('.tt');
        if (!d || !tt || !d.offsetParent) continue; const a = d.getBoundingClientRect(), b = tt.getBoundingClientRect();
        const lab = sm.querySelector('.kb').getBoundingClientRect(), line = innerWidth > 1100 ? b : lab;      // wide: Details sits on the title line; narrower: on the Epic / User story label line, the title below
        if (Math.abs((a.top + a.bottom) / 2 - (line.top + line.bottom) / 2) > 6) out.push('Details not on its line: ' + tt.innerText.slice(0, 30));
        if (b.width < 120) out.push('title squeezed: ' + tt.innerText.slice(0, 30));
        if (a.right > box.right + 1 || a.left < box.left - 1 || a.bottom > box.bottom + 1) out.push('Details outside its header: ' + tt.innerText.slice(0, 30)); }
      if (document.documentElement.scrollWidth > innerWidth + 1) out.push('page scrolls sideways'); return out; }""")
    assert bad == [], bad


# ---- break round, 18 Dec 2026: each bug found gets a test
def test_backlog_owner_sees_their_story_even_when_its_open_tasks_are_others(ctx_factory, mock):
    data = json.loads(json.dumps(DATA)); data["items"][1]["a"] = "Sumit"; data["items"][1]["tasks"][0]["a"] = "Aditi"      # Sumit owns PROD-8002, its only open task is Aditi's
    pg = open_backlog(ctx_factory, mock, data=data); pg.select_option("#bkwho", "Sumit"); pg.wait_for_timeout(150)
    assert "PROD-8002" in [r.get_attribute("data-bkr") for r in pg.locator("tr[data-bkr]").all()]


def test_backlog_everyone_total_equals_the_sum_of_every_person(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    total = int(pg.locator("#v-backlog .pplstats .stat b").nth(1).inner_text())
    people = [o for o in pg.locator("#bkwho option").all_inner_texts() if o != "Everyone"]; s = 0
    for p in people:
        pg.select_option("#bkwho", p); pg.wait_for_timeout(80); s += int(pg.locator("#v-backlog .pplstats .stat b").nth(1).inner_text())
    assert s == total, (s, total)


def test_sprint_success_counts_stories_with_no_sub_tasks(page):
    r = page.evaluate("""() => { const sp = Object.keys(BD).find(k => (BD[k].tasks || []).some(t => t.y)); if (!sp) return null; const s = BD[sp];
        return [s.tasks.length, s.tasks.filter(t => t.y).length]; }""")
    if r: assert "!t.y" not in page.evaluate("dayWidgets.toString()"), "a user story with no sub-tasks is a task and counts in Sprint success"


def test_over_estimate_is_the_persons_own_overrun_not_time_logged_on_others_tasks(page):
    src = page.evaluate("document.documentElement.outerHTML")
    assert "over = p.over != null ? Math.max(0, p.over)" in src


def test_scrum_and_capacity_use_the_same_people_for_team_capacity(page):
    page.evaluate("selOne = 'S26' in BD ? 'S26' : selOne; pplWho = 'Everyone'; tab = 'people'; show()")
    scrum = page.locator("#v-people .pplstats .stat").last.inner_text()
    page.evaluate("tab = 'cap'; show()")
    names = page.evaluate("capPeople(selOne, hoursBy(selOne))"); cap = page.evaluate("capOf(selOne)"); lv = page.evaluate("capPeople(selOne, hoursBy(selOne)).reduce((a, n) => a + leaveInSprint(n, selOne), 0)")
    want = cap * len(names) - lv
    assert f"of {('%g' % want)} h" in scrum.replace(".0 h", " h"), (scrum, want)


def test_leave_goes_to_the_sprint_whose_working_days_hold_it(page):
    r = page.evaluate("""() => { const ids = Object.keys(BD).filter(k => BD[k].win); for (const k of ids) { const w = BD[k].win; if (spOfDate(w[0]) !== k) return [k, w[0], spOfDate(w[0])]; } return null; }""")
    assert r is None, r


def test_sprint_end_before_the_working_day_means_the_day_before():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("refresh", pathlib.Path(__file__).resolve().parent.parent / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    assert R.end_day("2026-12-30T00:00:00.000Z") == "2026-12-29"      # 05:30 IST: the sprint ended the evening before
    assert R.end_day("2026-11-23T05:42:00.000Z") == "2026-11-23"      # 11:12 IST: that day counts
    assert R.end_day("2026-12-12T00:00:00.000Z") == "2026-12-11"      # Saturday morning: the last working day was Friday


# ---- Retrospectives: Delete shows a spinner while the server works, and the row goes the moment the server confirms
def _held_delete(ctx_factory, mock):
    from test_retro import open_retro, Service, F
    svc = Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z"), F("S23", "Nikita", "Sprint23_Retro", "2026-11-11T10:00:00.000Z")])
    held = []; orig = svc.handle
    pg, svc = open_retro(ctx_factory, mock, svc)
    def handle(route):
        if route.request.method == "DELETE": svc.calls.append(("DELETE", route.request.url)); return held.append(route)       # the answer comes later: the test decides when
        orig(route)
    pg.unroute("**/api/retro*"); pg.route("**/api/retro*", handle)
    pg.evaluate("rtBy = 'Chetan'; renderRetro()")
    return pg, svc, held


def _ask(pg, name="Chetan"):
    """27 Dec 2026: deleting asks who is deleting, in a small dialog, after the Delete confirmation"""
    pg.wait_for_selector(".rtask"); pg.select_option("#rtaskn", name); pg.click("[data-rtaskok]"); pg.wait_for_selector(".rtask", state="detached")


def test_delete_button_shows_a_spinner_while_the_server_works_and_the_row_leaves_at_once(ctx_factory, mock):
    import json as _j
    pg, svc, held = _held_delete(ctx_factory, mock)
    pg.click('[aria-label="Delete Sprint24_Retro.pdf"]'); pg.click("[data-rtyes]"); _ask(pg)
    b = pg.locator("#rtt-S24 .rtdel.yes")
    assert b.count() == 1 and b.is_disabled() and "Deleting" in b.inner_text() and b.locator(".rtspin").count() == 1 and b.get_attribute("aria-busy") == "true", "the button shows the wait the moment it is pressed"
    assert pg.evaluate("getComputedStyle(document.querySelector('#rtt-S24 .rtdel.yes .rtspin')).animationName") == "rtsp"
    assert pg.locator("#rtt-S24 tr.rtbusy").count() == 1 and pg.locator("#rtt-S24 .rtdel[disabled]").count() == 2, "the row is dimmed and Keep cannot be pressed"
    assert pg.locator("#rtt-S24 [data-rtyes]").count() == 0, "a second press is impossible"
    svc.files = [f for f in svc.files if f["sprint"] != "S24"]      # the service really removes the file, so the list the page reads afterwards no longer has it
    held[0].fulfill(status=200, body=_j.dumps({"state": "deleted"}), content_type="application/json")
    pg.wait_for_function("!document.querySelector('#rtt-S24')")
    assert "Retrospective deleted" in pg.locator("#toasts").inner_text() and pg.locator("#rtt-S23").count() == 1, "the row is gone, the other file stays, the toast shows"


def test_a_failed_delete_stops_the_spinner_and_says_why(ctx_factory, mock):
    import json as _j
    pg, svc, held = _held_delete(ctx_factory, mock)
    pg.click('[aria-label="Delete Sprint24_Retro.pdf"]'); pg.click("[data-rtyes]"); _ask(pg)
    held[0].fulfill(status=429, body=_j.dumps({"state": "limit"}), content_type="application/json")
    pg.wait_for_function("!document.querySelector('.rtdel.busy')")
    assert pg.locator("#rtt-S24").count() == 1 and "daily limit of 60" in pg.locator("#toasts").inner_text() and pg.locator("#rtt-S24 .rtdel[data-rtd]").count() == 1
