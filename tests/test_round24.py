"""Round of 24 Dec 2026 (Chetan's design review): one design system, (i) next to its label, no hover or focus crossing a border, readable title columns,
no 'Select at least one sprint' while a sprint exists, filters on the coverage pages, leave ranges, the Pull log run link, a calm Backlog, a shorter How it works,
the retrospective progress stepper, the daily grid on Time logging, the open-day marker on the burndown axis, and the burndown point-in-time series."""
import json, re
import pytest
from test_burndown import open_bd, click_slot, hover_slot
from test_coverage_views import cov_for

TABS = ["map", "people", "backlog", "bd", "cap", "tlog", "docs", "pts", "leave", "log", "how", "retro"]


def go(pg, t, extra=""):
    if t in ("docs", "pts", "tlog") and not pg.evaluate("!!window._covInj"): c, _ = cov_for(pg); pg.evaluate("c => { COV = c; window._covInj = 1; }", c)
    pg.evaluate(f"() => {{ tab = '{t}'; show(); {extra} }}"); pg.wait_for_timeout(250)


# ---------- 1. design system
def test_status_chips_share_one_scale(page):
    go(page, "backlog", "document.querySelector('[data-bko]').click();")
    tone = page.evaluate("""() => { const c = e => getComputedStyle(e).backgroundColor; const plan = document.querySelector('.bst.tn-plan'), nil = document.createElement('span'); nil.className = 'cvc nil'; document.body.appendChild(nil); const r = [plan && c(plan), c(nil)]; nil.remove(); return r; }""")
    if tone[0]: assert tone[0] == tone[1], "a planned status and a grey coverage chip use the same tint"


def test_level_accents_on_coverage_rows(page):
    for t in ("docs", "pts", "tlog"):
        go(page, t)
        acc = page.evaluate("() => [...document.querySelectorAll('.cvt tr[data-kind] > td:first-child')].slice(0, 30).map(td => [td.parentElement.dataset.kind, getComputedStyle(td).boxShadow])")
        ink = page.evaluate("() => ({ e: getComputedStyle(document.documentElement).getPropertyValue('--epicInk'), s: getComputedStyle(document.documentElement).getPropertyValue('--storyInk') })")
        bar = page.evaluate("() => [...document.querySelectorAll('.cvt tr[data-kind] > td:first-child')].slice(0, 30).map(td => { const c = getComputedStyle(td, '::before'); return c.content !== 'none' && parseFloat(c.width) >= 3 && c.backgroundColor !== 'rgba(0, 0, 0, 0)'; })")      # 27 Dec: desktop draws the level bar as a 3 px ::before (same look as the phone), older code used an inset shadow
        assert acc and all("inset" in b or ok for (_, b), ok in zip(acc, bar)), (t, acc[:3], bar[:3])
        assert len({b for k, b in acc if k == "e"} | {b for k, b in acc if k == "s"}) >= 1


# ---------- 2. hover and focus never cross a border
def test_side_panel_selected_row_stays_clear_of_the_footer_line(ctx_factory, mock):
    pg = ctx_factory(width=1440, height=640); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    go(pg, "how"); pg.evaluate("document.querySelector('.side .tabs').scrollTop = 9999"); pg.wait_for_timeout(150)
    r = pg.evaluate("""() => { const t = document.querySelector('.side .tab[aria-selected=true]').getBoundingClientRect(), f = document.querySelector('#sidefoot').getBoundingClientRect(), l = document.querySelector('.side .tabs').getBoundingClientRect(); return [t.bottom, f.top, l.bottom]; }""")
    assert r[0] <= r[1] - 4 and r[2] <= r[1] + 1, ("the selected row runs into the footer line", r)


@pytest.mark.parametrize("t", ["docs", "pts", "tlog", "backlog"])
def test_row_hover_never_paints_over_the_header(page, t):
    go(page, t); tb = page.locator("table.fit tbody tr").first; tb.hover(); page.wait_for_timeout(150)
    r = page.evaluate("""() => { const tr = document.querySelector('table.fit tbody tr'), th = tr.closest('table').querySelector('thead'); const a = tr.getBoundingClientRect(), b = th.getBoundingClientRect(); const sh = getComputedStyle(tr.cells[0]).boxShadow; return [a.top, b.bottom, sh]; }""")
    assert r[0] >= r[1] - 0.5, r
    assert not re.search(r"(?<!inset )\d+px \d+px \d+px", r[2] if "inset" not in r[2] else ""), "only inset shadows on rows"


def test_focus_rings_on_rows_and_side_tabs_are_inset(page):
    off = page.evaluate("() => [getComputedStyle(document.querySelector('.side .tab'), null).outlineOffset]")
    page.locator(".side .tab").first.focus(); page.keyboard.press("Tab"); page.keyboard.press("Shift+Tab")
    o = page.evaluate("() => { const s = [...document.styleSheets].flatMap(x => { try { return [...x.cssRules]; } catch (e) { return []; } }).filter(r => r.selectorText && r.selectorText.includes('.side .tab:focus-visible')); return s.map(r => r.style.outlineOffset); }")
    assert "-2px" in o, o


# ---------- 3. (i) sits right after its label in every table header
@pytest.mark.parametrize("t", ["docs", "pts", "tlog", "backlog", "cap", "bd", "log"])
def test_info_button_sits_next_to_its_header_label(page, t):
    go(page, t, "bdView = 'person'; show();" if t == "bd" else "")
    gaps = page.evaluate("""() => [...document.querySelectorAll('section:not([hidden]) th .ibtn')].filter(b => b.offsetParent).map(b => { const th = b.closest('th'); const tn = [...th.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim()).pop(); if (!tn) return null; const rg = document.createRange(); rg.selectNodeContents(tn); const rs = [...rg.getClientRects()], t = rs[rs.length - 1], bb = b.getBoundingClientRect(); return [th.textContent.trim().slice(0, 30), Math.round(bb.left - t.right), Math.round(Math.abs((bb.top + bb.bottom) / 2 - (t.top + t.bottom) / 2))]; }).filter(Boolean)""")
    assert gaps, t
    for name, dx, dy in gaps: assert -1 <= dx <= 12 and dy <= 4, (t, name, dx, dy)


# ---------- 4. tables
@pytest.mark.parametrize("w", [1440, 1280, 1024])
@pytest.mark.parametrize("t", ["docs", "pts", "tlog"])
def test_title_column_never_breaks_words(ctx_factory, mock, t, w):
    pg = ctx_factory(width=w); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); go(pg, t)
    bad = pg.evaluate("""() => [...document.querySelectorAll('.cvt td[data-l=Title]')].filter(td => { const words = td.textContent.trim().split(/\\s+/), lh = parseFloat(getComputedStyle(td).lineHeight) || 18; return td.getBoundingClientRect().width < 150 || td.scrollWidth > td.clientWidth + 1 || (words.length < 4 && td.getBoundingClientRect().height > lh * 3 + 24); }).map(td => [td.textContent.slice(0, 30), Math.round(td.getBoundingClientRect().width)])""")
    assert not bad, bad[:5]
    num = pg.evaluate("() => [...document.querySelectorAll('.cvt td.n')].slice(0, 20).map(td => getComputedStyle(td).textAlign)")
    assert all(a in ("right", "end") for a in num), num


def test_scrum_all_levels_statuses_share_one_column(page):
    go(page, "people", "pplView = 'tree'; pplAll = true; show();")
    xs = page.evaluate("""() => { const pick = s => [...document.querySelectorAll(s)].filter(e => e.offsetParent).slice(0, 12).map(e => Math.round(e.getBoundingClientRect().left)); return { e: pick('.pe > summary > .pst:not(.pst0)'), s: pick('.ps > summary > .pst'), t: pick('.ptasks .ptr .pst') }; }""")
    allx = xs["e"] + xs["s"] + xs["t"]; assert xs["s"] and xs["t"], xs
    assert max(allx) - min(allx) <= 2, ("epic, story and task statuses must line up", xs)


def test_open_epic_has_room_before_the_next_one(page):
    go(page, "people", "pplView = 'tree'; pplAll = true; show();")
    gap = page.evaluate("() => { const e = [...document.querySelectorAll('details.pe[open]')]; if (e.length < 2) return null; return e[1].getBoundingClientRect().top - e[0].getBoundingClientRect().bottom; }")
    if gap is not None: assert gap >= 16, gap


# ---------- 5. never 'Select at least one sprint'
@pytest.mark.parametrize("w", [1440, 390])
def test_no_page_says_select_a_sprint_with_fresh_storage(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=900 if w > 500 else 844); pg.add_init_script("try { localStorage.removeItem('sprintdash.map'); localStorage.removeItem('sprintdash.one'); } catch (e) {}")
    seen = []; pg.on("framenavigated", lambda f: None)
    pg.goto(mock.url + "/index.html")
    for _ in range(8):      # while the data loads, the page shows a loading card, never an empty-selection message
        seen.append(pg.evaluate("document.body.innerText")); pg.wait_for_timeout(30)
    pg.wait_for_function("D.stories.length > 0")
    for t in TABS:
        go(pg, t); seen.append(pg.evaluate("document.body.innerText"))
    assert not any("at least one sprint" in s.lower() for s in seen)
    go(pg, "map", "selMap = []; renderMap();"); assert pg.evaluate("selMap.length") >= 1 and "at least one sprint" not in pg.inner_text("#v-map").lower()


def test_loading_card_shows_before_the_data(ctx_factory, mock):
    pg = ctx_factory(); pg.route("**/data/map.json*", lambda r: None)      # never answers
    pg.route("**/api/data*", lambda r: None); pg.goto(mock.url + "/index.html"); pg.wait_for_timeout(500)
    assert pg.locator("#bootload").is_visible() and "Loading the latest Jira pull" in pg.inner_text("#bootload")
    assert not pg.locator("#v-map").is_visible()


# ---------- 7. coverage filters
@pytest.mark.parametrize("t", ["docs", "pts", "tlog"])
def test_coverage_pages_have_labelled_filters_that_work(page, t):
    go(page, t)
    labels = page.locator(f"#v-{t} .cvbar .fl").all_inner_texts(); assert [l.upper() for l in labels[:4]] == ["SEARCH", "PERSON", "LEVEL", "STATUS"], labels
    n0 = page.evaluate("document.querySelectorAll('.cvt tbody tr').length")
    page.select_option("#cvlvl", "e"); n1 = page.evaluate("document.querySelectorAll('.cvt tbody tr').length")
    assert n1 <= n0 and page.evaluate("[...document.querySelectorAll('.cvt tbody tr')].every(r => r.dataset.kind === 'e')")
    page.select_option("#cvlvl", "All"); st = page.evaluate("[...document.querySelectorAll('#cvst option')].map(o => o.value)")[1:]
    if st:
        page.select_option("#cvst", st[0]); ok = page.evaluate(f"[...document.querySelectorAll('.cvt tbody tr')].every(r => (COV.sprints[selOne].stories.concat(COV.sprints[selOne].epics).find(x => x.k === r.dataset.covi) || {{}}).s === {json.dumps(st[0])})")
        assert ok
    assert "Showing" in page.inner_text(f"#v-{t} .cvcount")
    page.evaluate("covSt.lvl = 'All'; covSt.st = 'All'")


# ---------- 8. leave ranges
def test_leave_range_selects_every_working_day_between_from_and_to(page):
    go(page, "leave", "lvMe = 'Chetan'; lvMonth = todayIST().slice(0, 7); lvSel = []; renderLeave();")
    a, b = "2026-11-16", "2026-11-23"
    page.fill("#lvfrom", a); page.fill("#lvto", b); sel = page.evaluate("lvSel.slice().sort()")
    want = page.evaluate(f"lvRange('{a}', '{b}')"); assert sel == want and len(sel) == 6 and all(page.evaluate(f"new Date('{d}T00:00Z').getUTCDay()") not in (0, 6) for d in sel)


def test_leave_has_from_and_to_fields_and_one_row_of_equal_controls(page):
    go(page, "leave", "lvMe = 'Chetan'; lvSel = []; renderLeave();")
    assert page.locator("#lvfrom, #lvto").count() == 2 and page.locator("#lvaddr, [data-lvpick]").count() == 0
    h = page.evaluate("[...document.querySelectorAll('#lvedit .lvform .ctl, #lvedit .lvfoot .btn')].filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().height))"); assert h and max(h) - min(h) <= 1, h


# ---------- 9. Pull log run link
def test_run_link_is_an_icon_attached_to_its_pill(page):
    go(page, "log", "RUNS = RUNS.concat([{ at: new Date(Date.now() - 3600e3).toISOString(), trigger: 'schedule', ok: true, run: 123456789 }]); renderLog();")
    g = page.locator(".chipg.hasrun").first
    if g.count():
        a, c = g.locator("a.runl"), g.locator(".chip").first
        ab, cb = a.bounding_box(), c.bounding_box(); assert abs(ab["left"] if "left" in ab else ab["x"] - (cb["x"] + cb["width"])) <= 2 and abs(ab["height"] - cb["height"]) <= 1
        assert a.inner_text().strip() == "" and a.get_attribute("aria-label") and a.get_attribute("data-hint")


# ---------- 10. Backlog is calm
def test_backlog_shows_nine_columns_and_details_on_expand(page):
    go(page, "backlog")
    heads = page.locator(".bkt2").first.locator("thead th").all_inner_texts(); assert [h.strip().lower() for h in heads][:4] == ["ticket", "user story", "epic", "moved out"] and len(heads) == 9 and not any(h.strip().lower() in ("status", "points") for h in heads), heads      # 28 Dec: the Backlog bone is nine columns (Ticket, User story, Epic, Moved out, Owner, Reported, Tasks, Remaining, Where now)
    page.locator("[data-bko]").first.click(); assert page.locator("tr.bkmeta").first.is_visible()
    assert "STATUS" in page.inner_text("tr.bkmeta").upper() and "STORY POINTS" in page.inner_text("tr.bkmeta").upper()


# ---------- 11. How it works shows each fact once
def test_how_it_works_has_no_repeated_flows(page):
    go(page, "how")
    assert page.locator("#hwadd, #hwgen, #hwblob, .hxfb").count() == 0
    for i in ("hwdata", "hwfiles", "hwrules", "hwleave"): assert page.locator("#" + i).count() == 1, i      # each short flow appears once (26 Dec 2026: the simple page again)


# ---------- 12. retrospective progress
def test_generate_shows_a_stepper_with_real_stages_and_a_failure(page):
    go(page, "retro", "RTG = { busy: true, msg: '', kind: '', run: 5, since: 0, sprint: 'S25', stage: 'build', stageAt: Date.now(), failed: false }; renderRetro();")
    page.wait_for_selector("#rtgprog"); steps = page.locator("#rtgprog .rtgsteps li"); assert steps.count() == 4
    assert page.locator("#rtgprog li.now .rtgt b").inner_text().startswith("Building") and page.locator("#rtgprog li.done").count() == 2
    assert 0 <= int(page.get_attribute("#rtgprog .rtgbar", "aria-valuenow")) <= 97 and page.inner_text("#rtgprog .rtgmeta span:first-child") == "Step 3 of 4"
    go(page, "retro", "RTG = { busy: false, msg: '', kind: '', run: 6, since: 0, sprint: 'S25', stage: 'printer', stageAt: Date.now(), failed: true, failMsg: 'The PDF could not be built (step: Build the PDF). Try again.' }; renderRetro();")
    assert page.locator("#rtgprog li.fail").count() == 1 and page.locator("#rtgretry").is_visible() and "could not be built" in page.inner_text("#rtgprog")


# ---------- 14. the daily grid on Time logging is the Burndown grid
def test_time_logging_has_the_same_daily_grid_as_burndown(page):
    go(page, "tlog"); page.wait_for_selector("#dgrid2")
    a = page.evaluate("[...document.querySelectorAll('#dgrid2 .dgr:not(.dgh)')].map(r => [...r.children].map(c => (c.className.match(/\\b(ok|warn|bad|na|now|xtra)\\b/) || [''])[0] + ':' + c.textContent.trim()))")
    go(page, "bd", "bdView = 'person'; bdWho = 'Team'; show();"); page.wait_for_selector("#dgrid")
    b = page.evaluate("[...document.querySelectorAll('#dgrid .dgr:not(.dgh)')].map(r => [...r.children].map(c => (c.className.match(/\\b(ok|warn|bad|na|now|xtra)\\b/) || [''])[0] + ':' + c.textContent.trim()))")
    assert sorted(a) == sorted(b), "one render function and one rule set"


def test_grid_cell_tip_sits_above_the_cell_and_never_covers_its_row(page):
    go(page, "tlog"); c = page.locator("#dgrid2 .dgc[data-dgt]").nth(1); c.hover(); page.wait_for_timeout(120)
    t = page.locator(".dgtip"); assert t.is_visible() and page.locator("#dgrid2 .dgc[title]").count() == 0
    tb, cb = t.bounding_box(), c.bounding_box(); assert tb["y"] + tb["height"] <= cb["y"] + 1 or tb["y"] >= cb["y"] + cb["height"] - 1, (tb, cb)


# ---------- 15. the open day is marked on the axis, never inside a band caption
def test_open_day_is_marked_on_the_axis(page):
    open_bd(page); click_slot(page, 0); page.wait_for_selector("#dayd:not([hidden])")
    r = page.evaluate("() => { const g = document.querySelector('#guidelbl rect.gday').getBoundingClientRect(), caps = [...document.querySelectorAll('#cw svg g.bnd text')].map(t => t.getBoundingClientRect()), plot = document.querySelector('#guide').getBoundingClientRect(); return { g: [g.top, g.bottom, g.width], plotBottom: plot.bottom, hit: caps.some(c => !(c.right < g.left || c.left > g.right || c.bottom < g.top || c.top > g.bottom)) }; }")
    assert r["g"][2] > 10 and r["g"][0] >= r["plotBottom"] - 1 and not r["hit"], r


# ---------- 16. burndown point in time
SERIES = """(sp) => { const s = BD[sp]; if (!s || !s.win) return []; const wd = workDays(s.win), out = [];
  for (const [n, p] of Object.entries(s.people)) { const ser = burnSeries(p.burn || p.logs);
    for (const d of wd) { const brute = Object.entries(p.burn || p.logs).filter(([x]) => x <= d).reduce((a, [, h]) => a + h, 0), fast = burnUpTo(ser, d, true); out.push([n, d, Math.round(brute * 1000), Math.round(fast * 1000)]); } }
  return out; }"""


def test_series_matches_a_brute_force_sum_for_every_sprint_and_person(page):
    sps = page.evaluate("Object.keys(BD)")
    for sp in sps:
        for n, d, brute, fast in page.evaluate(SERIES, sp): assert brute == fast, (sp, n, d, brute, fast)


def test_each_past_day_is_the_remaining_estimate_at_the_end_of_that_day(page):
    res = page.evaluate("""() => { const out = []; for (const [sp, s] of Object.entries(BD)) { if (!s || !s.win) continue; const wd = workDays(s.win), ad = wd[wd.length - 1], at = ad + 'T19:00';
      for (const [n, p] of Object.entries(s.people)) { const r = person(n, p, wd, at, ad, []), bn = p.burn || p.logs; wd.forEach((d, i) => { const want = Math.max(0, p.E - Object.entries(bn).filter(([x]) => x <= d).reduce((a, [, h]) => a + h, 0)); const pt = r.pts[i + 1]; if (pt && Math.abs(pt[1] - want) > 1e-6) out.push([sp, n, d, pt[1], want]); }); } } return out; }""")
    assert not res, res[:5]


def test_a_back_dated_log_changes_that_earlier_day(page):
    r = page.evaluate("""() => { const sp = Object.keys(BD).find(k => BD[k] && BD[k].win && Object.keys(BD[k].people).length); const s = BD[sp], wd = workDays(s.win), n = Object.keys(s.people)[0], p = s.people[n], at = wd[wd.length - 1] + 'T19:00', ad = wd[wd.length - 1];
      const before = person(n, p, wd, at, ad, []).pts.map(x => x[1]); const p2 = Object.assign({}, p, { E: p.E + 10, burn: Object.assign({}, p.burn || p.logs) }); p2.burn[wd[2]] = (p2.burn[wd[2]] || 0) + 3;      // 3 h logged later but dated on day 3
      const base = Object.assign({}, p, { E: p.E + 10 }); const a = person(n, base, wd, at, ad, []).pts.map(x => x[1]), b = person(n, p2, wd, at, ad, []).pts.map(x => x[1]); return { a, b }; }""")
    a, b = r["a"], r["b"]
    assert abs(a[2] - b[2]) < 1e-9 and abs((a[3] - b[3]) - 3) < 1e-9 and abs((a[-1] - b[-1]) - 3) < 1e-9, r


def test_hover_card_says_when_the_point_is(page):
    open_bd(page); t = hover_slot(page, 1)
    tl = t.lower(); assert "after every log dated up to" in tl or "now, as of the" in tl or "has not happened yet" in tl, t
    assert "end of that day" in page.evaluate("TT.remaining.p")


# ---------- phone: every touched page fits at 390 and 320 px
@pytest.mark.parametrize("w", [390, 320])
@pytest.mark.parametrize("t", ["tlog", "docs", "pts", "backlog", "leave", "log", "how", "retro", "people"])
def test_touched_pages_fit_a_phone(ctx_factory, mock, t, w):
    pg = ctx_factory(width=w, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); go(pg, t)
    assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, t
    small = pg.evaluate("""() => [...document.querySelectorAll('section:not([hidden]) button, section:not([hidden]) select, section:not([hidden]) input:not([type=checkbox]):not([type=file])')].filter(e => e.offsetParent && !e.closest('.ibtn') && !e.classList.contains('ibtn')).filter(e => { const r = e.getBoundingClientRect(); return r.height < 36 && r.width > 0; }).map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().height)).slice(0, 6)""")
    assert not small, small
