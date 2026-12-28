"""20 Nov 2026 checks: small screens (overflow, clipped text, overlapping text) and logic (status lists in the info boxes against the data script and the grids)"""
import importlib.util, json, pathlib
import pytest
from test_burndown import open_bd

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

# ------------------------------------------------------------------ small screens
WIDTHS = [(320, 640), (360, 740), (375, 812), (390, 844), (412, 915), (430, 932), (600, 900), (720, 900), (768, 1024)]
PAGES = ["map", "people-all-levels", "people-tasks", "people-epics", "cap", "bd-overall", "bd-person", "leave", "leave-selected", "log", "how"]

CHECK = """() => {
  const vw = innerWidth, out = [], vis = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 2 && r.height > 2 && c.visibility !== 'hidden' && c.display !== 'none' && c.opacity !== '0' && !e.closest('[hidden]') && !(e.closest('details:not([open])') && !e.closest('summary')) && !e.closest('#drawer:not(.on)'); };
  const sideways = document.documentElement.scrollWidth - vw; if (sideways > 1) out.push('page scrolls sideways by ' + sideways + 'px');
  const scrolls = e => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll') return true; } return false; };
  const label = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/)[0] : '')) + ' "' + (e.textContent || '').trim().slice(0, 30) + '"';
  const scope = document.querySelector('main') || document.body;
  scope.querySelectorAll('*').forEach(e => { if (!vis(e) || e.closest('svg') || e.closest('.tip, #gtip, #tip, #toasts, #stack, .sr')) return; const r = e.getBoundingClientRect();
    if ((r.right > vw + 1 || r.left < -1) && !scrolls(e)) out.push('sticks out of the screen: ' + label(e));
    const c = getComputedStyle(e); if ((c.overflow === 'hidden' || c.overflowX === 'hidden') && c.textOverflow !== 'ellipsis' && e.children.length === 0 && (e.textContent || '').trim() && e.scrollWidth > e.clientWidth + 1) out.push('text is cut off: ' + label(e)); });
  const leaves = [...scope.querySelectorAll('*')].filter(e => vis(e) && !e.closest('svg') && !e.closest('.tip, #gtip, #tip, #toasts, #stack, .sr, select, option') && e.children.length === 0 && (e.textContent || '').trim().length > 0);
  for (let i = 0; i < leaves.length; i++) for (let j = i + 1; j < leaves.length; j++) { const a = leaves[i], b = leaves[j]; if (a.contains(b) || b.contains(a)) continue; const box = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e), pt = parseFloat(c.paddingTop) || 0, pb = parseFloat(c.paddingBottom) || 0, pl = parseFloat(c.paddingLeft) || 0, pr = parseFloat(c.paddingRight) || 0; return { left: r.left + pl, right: r.right - pr, top: r.top + pt, bottom: r.bottom - pb }; };  // text overlap is judged on the content box: padding that only widens a 44 px touch area is not text
    const p = box(a), q = box(b);
    const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top); if (w > 3 && h > 3) out.push('text overlaps: ' + label(a) + ' and ' + label(b)); }
  document.querySelectorAll('svg').forEach(svg => { if (!vis(svg)) return; const sr = svg.getBoundingClientRect(), ts = [...svg.querySelectorAll('text')].filter(x => x.textContent.trim() && !x.closest('[visibility=hidden]') && x.getAttribute('visibility') !== 'hidden');
    ts.forEach(x => { const r = x.getBoundingClientRect(); if (r.left < sr.left - 1 || r.right > sr.right + 1) out.push('chart text outside its chart: ' + x.textContent.trim().slice(0, 24)); });
    for (let i = 0; i < ts.length; i++) for (let j = i + 1; j < ts.length; j++) { const ta = ts[i].getAttribute('transform') || '', tb = ts[j].getAttribute('transform') || ''; if (/rotate/.test(ta) && /rotate/.test(tb)) continue;      // tilted names run side by side, their boxes overlap but the letters do not
      const a = ts[i].getBoundingClientRect(), b = ts[j].getBoundingClientRect(), ow = Math.min(a.right, b.right) - Math.max(a.left, b.left), oh = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top); if (ow > 2 && oh > 2) out.push('chart text overlap: ' + ts[i].textContent.trim().slice(0, 18) + ' x ' + ts[j].textContent.trim().slice(0, 18)); } });
  return out.slice(0, 12);
}"""


def go(pg, name):
    if name == "map": pg.click('[data-tab="map"]')
    elif name == "cap": pg.click('[data-tab="cap"]')
    elif name == "bd-overall": pg.click('[data-tab="bd"]'); pg.click('[data-bdview="overall"]')
    elif name == "bd-person": pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#cw svg")
    elif name == "leave": pg.click('[data-tab="leave"]')
    elif name.startswith("people"):
        pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.click('[data-pv="%s"]' % {"people-all-levels": "tree", "people-tasks": "task", "people-epics": "epic"}[name])
        if name == "people-all-levels": pg.click('[data-fold="open"]'); pg.wait_for_timeout(150)      # a phone starts with the epics closed: open them so every level is checked
    elif name == "leave-selected":
        pg.click('[data-tab="leave"]'); pg.select_option("#lvme", "Sumit"); pg.fill('#lvfrom', '2026-11-18'); pg.select_option('#lvmode', 'custom')
    elif name == "log": pg.click('[data-tab="log"]')
    elif name == "how": pg.click('[data-tab="how"]')
    pg.wait_for_timeout(250)


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("w,h", WIDTHS)
def test_no_overflow_cut_off_or_overlapping_text_on_small_screens(ctx_factory, mock, w, h, name):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html"); pg.wait_for_function("() => document.querySelectorAll('#mlist .item, #mlist button, #map .card').length > 0")
    go(pg, name); problems = pg.evaluate(CHECK)
    assert not problems, (w, name, problems)
    assert not pg.errors, pg.errors


@pytest.mark.parametrize("w,h", WIDTHS)
def test_ticket_panel_and_day_panel_fit_small_screens(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html"); pg.wait_for_function("() => document.querySelectorAll('#mlist .item, #mlist button, #map .card').length > 0")
    for kind, key in (("e", "PROD-9001"), ("s", "PROD-9101"), ("t", "PROD-9111"), ("t", "PROD-9112")):
        pg.evaluate(f"closeD(); openItem('{kind}', '{key}')"); pg.wait_for_timeout(280)
        r = pg.evaluate("""() => { const d = document.querySelector('#drawer'), q = d.getBoundingClientRect(), bad = [];
          d.querySelectorAll('*').forEach(e => { const r = e.getBoundingClientRect(); if (r.width > 0 && (r.right > q.right + 1 || r.left < q.left - 1) && !e.closest('svg')) bad.push(e.tagName + '.' + (e.className || '') + ' ' + (e.textContent || '').trim().slice(0, 24)); });
          return { over: d.scrollWidth - d.clientWidth, width: q.width, bad: bad.slice(0, 6) }; }""")
        assert r["over"] <= 1 and not r["bad"] and r["width"] <= w + 1, (w, key, r)
    pg.evaluate("closeD()"); pg.wait_for_timeout(300); open_bd(pg); pg.evaluate("pinDay(null)") if False else None
    pg.evaluate("() => { bdDay = 3; setGuide(3, true); renderDay(); }"); pg.wait_for_timeout(250)
    assert not pg.evaluate(CHECK), (w, pg.evaluate(CHECK))


# ------------------------------------------------------------------ logic: the status words
def lists(page):
    return page.evaluate("""() => { const grab = tab => { jiraTab = tab; const doc = new DOMParser().parseFromString(jiraPop(), 'text/html'); return [...doc.querySelectorAll('.ttg')].map(g => [g.querySelector('.ttgl').textContent.trim(), [...g.querySelectorAll('.tchip')].map(c => c.textContent.trim())]); };
      const o = grab('open'), c = grab('closed'); jiraTab = 'open'; return { open: o, closed: c, ST_EPIC, ST_STORY, ST_BUG, TASK_CLOSED, STORY_CLOSED, EPIC_CLOSED }; }""")


def test_closed_lists_in_the_page_are_the_ones_the_data_script_uses(page):
    L = lists(page)
    assert set(L["TASK_CLOSED"]) == set(R.TASK_DONE) and set(L["STORY_CLOSED"]) == set(R.STORY_DONE) and set(L["EPIC_CLOSED"]) == set(R.EPIC_DONE), (L["TASK_CLOSED"], R.TASK_DONE)
    assert "Technical Review" not in R.TASK_DONE and "In Documentation" not in R.TASK_DONE and "Done" in R.STORY_DONE and "Technical Review" not in R.STORY_DONE      # Technical Review and In Documentation never close anything; a story closes at Done or Deployed


def test_open_and_closed_lists_never_share_a_status_and_name_only_statuses_in_use(page):
    """25 Dec 2026 (Chetan): the open list names only statuses a ticket of that level is in today, never a workflow status nobody uses."""
    L = lists(page); o = dict(L["open"]); c = dict(L["closed"])
    used = page.evaluate("() => { const f = a => [...new Set(a.map(x => x.s).filter(Boolean))], tk = D.stories.flatMap(s => s.tasks), bug = tk.filter(t => t.ty === 'Bug sub-task'), sub = tk.filter(t => t.ty !== 'Bug sub-task').concat(D.stories.filter(s => !s.tasks.length)); return { Epic: f(D.epics), 'User story': f(D.stories), sub: f(sub), bug: f(bug) }; }")
    for typ, closed in (("Epic", L["EPIC_CLOSED"]), ("User story", L["STORY_CLOSED"])):
        assert not set(o.get(typ, [])) & set(c[typ]), typ
        assert set(o.get(typ, [])) <= set(used[typ]), (typ, o.get(typ), used[typ])
    sub = [k for k in o if k.startswith("Sub-task")]; task_closed = c[[k for k in c if k.startswith("Sub-task")][0]]
    if sub: assert not set(o[sub[0]]) & set(task_closed) and set(o[sub[0]]) <= set(used["sub"]), (o[sub[0]], used["sub"])
    if "Bug sub-task" in o: assert not set(o["Bug sub-task"]) & set(task_closed) and set(o["Bug sub-task"]) <= set(used["bug"])
    flat = set(x for v in o.values() for x in v)
    assert not flat & {"Spec_Completed", "Ready for Development", "New", "Triaged", "Reopened", "Verified", "ACTIVE", "Duplicate", "Won't Fix"} or flat <= set(sum(used.values(), []))


def test_every_status_in_the_data_is_one_the_info_boxes_know(page):
    L = lists(page); known = set(L["ST_EPIC"]) | set(L["ST_STORY"]) | set(L["ST_BUG"]) | set(L["TASK_CLOSED"]) | set(L["STORY_CLOSED"]) | set(L["EPIC_CLOSED"])
    seen = page.evaluate("() => { const s = new Set(); D.epics.forEach(e => e.s && s.add(e.s)); D.stories.forEach(x => { x.s && s.add(x.s); x.tasks.forEach(t => t.s && s.add(t.s)); }); return [...s]; }")
    assert set(seen) <= known, set(seen) - known      # a status that no info box lists would be a stale or invented word


def test_closed_and_open_groups_in_the_day_panel_agree_with_each_ticket_status(page):
    open_bd(page); r = page.evaluate("""() => { const x = BDV.days.find(d => d.d === '2026-11-13'), cl = dayRows(x, { today: false, closed: true, open: false }), op = dayRows(x, { today: false, closed: false, open: true });
      const set = { Task: TASK_CLOSED, Story: STORY_CLOSED, Epic: EPIC_CLOSED }, doc = k => ((INFO(k) || { lb: [] }).lb).some(isDocLabel), closed = r => set[r.kind].includes(r.s);
      return { n: [cl.length, op.length], wrongClosed: cl.filter(r => !closed(r)).map(r => r.key + ' ' + r.s), wrongOpen: op.filter(closed).map(r => r.key + ' ' + r.s) }; }""")
    assert r["n"][0] > 0 and r["n"][1] > 0 and not r["wrongClosed"] and not r["wrongOpen"], r      # nothing listed as closed is open in the map data, and the other way round


def test_status_shown_in_the_panel_and_the_day_list_is_the_status_in_the_data(page):
    open_bd(page); r = page.evaluate("""() => { const x = BDV.days.find(d => d.d === '2026-11-13'); const rows = dayRows(x, { today: true, closed: true, open: true }); const bad = [];
      const all = {}; D.epics.forEach(e => all[e.key] = e.s); D.stories.forEach(s => { all[s.key] = s.s; s.tasks.forEach(t => all[t.key] = t.s); });
      rows.forEach(r => { if (all[r.key] !== undefined && all[r.key] !== r.s) bad.push(r.key + ': ' + r.s + ' vs ' + all[r.key]); }); return { bad, n: rows.length }; }""")
    assert r["n"] > 0 and not r["bad"], r
    page.evaluate("closeD()"); page.wait_for_timeout(300); page.click("[data-tab=\"map\"]")
    for key in ("PROD-9111", "PROD-9112", "PROD-9122"):
        page.evaluate(f"closeD(); openItem('t', '{key}')"); page.wait_for_timeout(250)
        want = page.evaluate(f"T['{key}'].s"); got = page.evaluate("() => [...document.querySelectorAll('#drawer .fact')].find(f => /status/i.test(f.textContent)).querySelector('b').textContent.trim()")
        assert got.startswith(want), (key, got, want)      # the drawer adds an Open or Closed tag after the status


def test_sprint_success_box_lists_what_closes_each_kind_of_ticket(page):
    from test_info_tips import hover
    open_bd(page); t = hover(page, page.locator("#wsuccess .ibtn")); x = t.inner_text()
    L = lists(page)
    xl = x.lower(); chips = page.evaluate("() => [...document.querySelectorAll('#gtip .ttg')].map(g => [g.querySelector('.tpt').innerText.trim().toLowerCase(), [...g.querySelectorAll('.tchip')].map(c => c.innerText.trim())])")
    assert [c[0] for c in chips] == ["epic is closed in", "user story is closed in", "sub-task is closed in"]
    assert chips[0][1] == L["EPIC_CLOSED"] and chips[1][1] == L["STORY_CLOSED"] and chips[2][1] == L["TASK_CLOSED"], chips
    assert "documentation-task" in x and "does not involve any deployment" in x and "audit work" in x and "Technical Review" not in x and xl      # Done is the closing status; the label says what kind of work it was
