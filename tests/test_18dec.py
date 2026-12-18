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
    assert "Means the work does not involve any deployment" in t and "(epic)" in t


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
    assert b.locator(".rtspin").count() == 1 and "Adding 42%" in b.inner_text() and b.get_attribute("aria-busy") == "true"
    assert pg.evaluate("getComputedStyle(document.querySelector('#rtgo .rtspin')).animationName") == "rtsp"
    assert pg.evaluate("document.querySelector('#rtgo .rtbar').style.width") == "42%"
    pg.evaluate("RT.busy = false; renderRetro()"); assert b.inner_text().strip() == "Add" and b.locator(".rtspin").count() == 0
