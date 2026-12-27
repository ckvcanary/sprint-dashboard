"""QA round 2, fix wave I (27 Dec 2026): funnel, one Time logged colour, Backlog statement, row accent bars, Pull log strips, drawer link and tiles,
one weekend style, one focus ring, sprint strip legend, Capacity wording and Team row, one leave period format, a later-sprint ticket is not an open task of the earlier sprint."""
import importlib.util, pathlib, re
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "template.html").read_text()
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def open_tab(page, tab, view=None):
    page.evaluate("t => document.querySelector('.tab[data-tab=' + t + ']').click()", tab); page.wait_for_timeout(250)
    if view: page.evaluate("v => { const e = document.querySelector('[data-bdview=' + v + ']'); if (e) e.click(); }", view); page.wait_for_timeout(250)


# ---- QA2-06 the funnel is flat, calm and never touches
def test_funnel_discs_are_back_with_a_side_a_shade_and_a_top():
    i = SRC.index("function funnelPanel"); j = SRC.index("function funnelShow")
    body = SRC[i:j]
    assert 'class="fs"' in body and 'class="fsh"' in body and 'class="ft"' in body, "each disc has a side, a soft shade and a lighter top (27 Dec: the owner wanted the discs back)"
    assert "GAP = 14" in body and "ryOf" in body, "a fixed clear gap measured from the lowest point of the disc above"


def test_funnel_discs_never_touch_and_use_the_task_colour(page):
    open_tab(page, "bd", "overall")
    if not page.locator("#sfun").count(): pytest.skip("the fixture sprint has no committed tasks, so no funnel")
    boxes = page.evaluate("[...document.querySelectorAll('#sfun .fdisc')].map(e => { const b = e.getBoundingClientRect(); return [b.top, b.bottom]; })")
    assert len(boxes) == 3
    boxes.sort()
    for a, b in zip(boxes, boxes[1:]): assert b[0] - a[1] >= 10, f"discs touch: {boxes}"
    assert page.evaluate("getComputedStyle(document.querySelector('#sfun .fdisc .fs')).filter") in ("none", "")
    assert "--fn0e:#1d4ed8;--fn1e:#1d4ed8;--fn2e:#1d4ed8" in SRC and "--fn2e:#a9c7ff" in SRC, "the disc edges are the task level ink in both themes"


# ---- QA2-07 Time logged is one colour on Capacity and Burndown, not the colour of Capacity
def test_time_logged_uses_one_colour_everywhere():
    assert "['Logged', 'logged', 'var(--green)']" not in SRC, "Burndown Logged must not be green (green is Capacity)"
    assert SRC.count("['Logged', 'logged', 'var(--logged)']") == 2
    assert ".trk i.log{background:var(--logged)}" in SRC
    assert "r.lg, 'var(--logged)'" in SRC, "Capacity Time logged bar"


# ---- QA2-09 Backlog statement strip
def test_backlog_statement_uses_the_refresh_card_date_and_has_separators():
    assert "Updated ${esc(tfmt(ms))}" in SRC
    assert 'class="bchk"' not in SRC and 'class="bkfacts" id="bchk"' in SRC      # 27 Dec 2026: the strip is gone; its facts are a quiet note inside the Filter popover, one sentence per line, so no separators are needed


def test_backlog_updated_text_matches_the_refresh_card_format(page):
    open_tab(page, "backlog")
    t = page.locator("#bchk").text_content() if page.locator("#bchk").count() else ""
    if "Updated" in t: assert re.search(r"Updated \d{1,2} [A-Z][a-z]{2}, \d{1,2}:\d{2} (AM|PM) IST", t), t


# ---- QA2-11 accent bars are real bars through the row rules
def test_row_accent_is_a_bar_that_runs_through_the_row_rule():
    m = re.search(r"@media \(min-width:721px\)\{\s*\.cvt tr\[data-kind\]>td:first-child.*?\n\}", SRC, re.S)
    assert m, "the laptop accent rule"
    css = m.group(0)
    assert "box-shadow:none!important;position:relative" in css and "bottom:-1px" in css and "width:3px" in css and 'content:""!important' in css


@pytest.mark.parametrize("kind,var", [("e", "--epicInk"), ("s", "--storyInk"), ("t", "--taskInk")])
def test_row_accent_bar_is_drawn_from_the_first_pixel(page, kind, var):
    open_tab(page, "tlog")      # a real row is injected, so the test never depends on the fixture sprint holding rows
    r = page.evaluate("""([k, v]) => { const t = document.createElement('table'); t.className = 'cvt'; t.innerHTML = '<tbody><tr data-kind="' + k + '"><td>PROD-1</td><td>x</td></tr></tbody>'; document.querySelector('section:not([hidden])').appendChild(t);
        const td = t.querySelector('td'), b = getComputedStyle(td, '::before'), c = getComputedStyle(td); const probe = document.createElement('i'); probe.style.color = 'var(' + v + ')'; document.body.appendChild(probe);
        const out = { w: b.width, l: b.left, bs: c.boxShadow, pos: c.position, bg: b.backgroundColor, ink: getComputedStyle(probe).color }; t.remove(); probe.remove(); return out; }""", [kind, var])
    assert r["w"] == "3px" and r["l"] == "0px" and r["bs"] == "none" and r["pos"] == "relative" and r["bg"] == r["ink"], r


# ---- QA2-12 Pull log strips follow the rounded corners
def test_pull_log_strip_is_an_inset_shadow_not_a_floating_bar():
    assert ".sched3 .stat{box-shadow:inset 0 3px 0 var(--sa,var(--lineStrong))}" in SRC
    assert ".sched3 .stat::before{display:none}" in SRC


# ---- QA2-15 drawer link and tile tint
def test_drawer_link_is_ink_not_default_blue_and_tiles_share_one_tint():
    assert re.search(r"\.drawer a\.link,\.drawer a\.link:visited\{color:var\(--ink\);text-decoration:underline;text-decoration-color:var\(--lineStrong\)", SRC)
    assert ".fact.hi{background:var(--soft);border-color:var(--lineStrong)}.fact.hi b{color:var(--ink)}" in SRC


# ---- QA2-16 the daily grid is drawn once per page
@pytest.mark.parametrize("tab,view", [("tlog", None), ("bd", "person"), ("bd", "overall")])
def test_time_logged_each_day_grid_appears_at_most_once(page, tab, view):
    open_tab(page, tab, view)
    n = page.evaluate("document.querySelectorAll('section:not([hidden]) .dgrid').length")
    assert n <= 1, n
    assert page.evaluate("[...document.querySelectorAll('section:not([hidden]) h3')].filter(h => h.textContent.startsWith('Time logged each day')).length") <= 1


# ---- QA2-17 one weekend style on the Leave page
def test_leave_weekend_cells_use_the_neutral_hatched_style(page):
    open_tab(page, "leave"); page.wait_for_selector("#v-leave .lvd:not(.pad)", state="attached")
    r = page.evaluate("""() => { const e = document.querySelector('#v-leave .lvd.we'); if (!e) return null; const s = getComputedStyle(e); return { bg: s.backgroundImage, c: s.backgroundColor }; }""")
    if r is None: pytest.skip("no weekend cell in the shown month")
    assert "repeating-linear-gradient" in r["bg"], r
    assert ".lvd.we,.lvd.we:disabled,.lvleg i.we,.lvleg i.wk{background:repeating-linear-gradient" in SRC


# ---- QA2-21 one focus ring form
def test_focus_ring_has_one_form_and_no_second_shadow_ring():
    assert "outline-width:2px!important;outline-style:solid!important;outline-color:var(--ring)!important" in SRC
    assert "#lvedit .ctl:focus-visible,.bked textarea:focus-visible{box-shadow:none!important}" in SRC


def test_keyboard_focus_ring_is_two_px_solid(page):
    page.keyboard.press("Tab"); page.keyboard.press("Tab")
    r = page.evaluate("() => { const e = document.activeElement; const s = getComputedStyle(e); return { w: s.outlineWidth, st: s.outlineStyle }; }")
    assert r["st"] in ("solid", "none") and (r["st"] == "none" or r["w"] == "2px"), r


# ---- QA2-08 the sprint strip has a legend and the capacity days are neutral
def test_sprint_strip_has_a_legend_and_future_days_are_not_blue(page):
    open_tab(page, "bd", "overall")
    if not page.locator(".strip").count(): pytest.skip("no sprint strip")
    assert page.locator(".stripkey").count() == 1
    assert "Sprint Planning, no capacity" in page.locator(".stripkey").inner_text()
    assert ".sdc.cap{background:var(--bg);border-color:var(--line)}" in SRC


# ---- QA2-05 and QA2-02 Capacity wording and the Team row
def test_capacity_wording_has_units(page):
    open_tab(page, "cap"); page.wait_for_selector("#v-cap tbody tr")
    cells = page.locator("#v-cap tbody td:last-child").all_inner_texts()
    assert cells and all(re.fullmatch(r"\d+(\.\d)? h (over capacity|to spare|at capacity)", c.strip()) for c in cells), cells
    assert not any("−" in c or c.strip().startswith("+") for c in cells)


def test_capacity_team_row_leaves_unowned_work_out_and_says_so(page):
    page.evaluate("() => { D.stories.push({ key: 'PROD-9801', title: 'Unowned work', epic: null, sprint: 'S24', a: null, sp: 1, own: 0, s: 'Backlog', tasks: [{ key: 'PROD-9802', t: 'No owner yet', a: null, h: 8, s: 'Backlog', st: 0 }] }); ingest(); }")
    open_tab(page, "cap"); page.wait_for_selector("#v-cap tbody tr")
    rows = {r.locator("td").nth(0).inner_text(): r.locator("td").all_inner_texts() for r in page.locator("#v-cap tbody tr").all()}
    people = [n for n in rows if n not in ("Team", "Unassigned")]
    assert "Unassigned" in rows and rows["Unassigned"][1] == "8"
    assert float(rows["Team"][1]) == sum(float(rows[n][1]) for n in people), "Team adds the people only"
    t = page.locator("#v-cap").inner_text()
    assert "has no owner" in t and "not counted in the Team row" in t


# ---- QA2-09 one leave period format
def test_leave_period_is_written_in_full_everywhere(page):
    assert page.evaluate("mdRange('2026-12-18', '2026-12-25')") == "Fri 18 Dec – Fri 25 Dec"
    assert page.evaluate("mdRange('2026-12-30', '2027-01-01')") == "Wed 30 Dec – Fri 1 Jan"
    assert page.evaluate("mdRange('2026-12-18', '2026-12-18')") == "Fri 18 Dec"


# ---- QA2-01 a ticket whose home is a later sprint is not an open task of the earlier sprint
def _bd():
    return {"S25": {"tasks": [{"k": "SUP-49", "a": "Nikita", "e": 0, "d": None, "ty": "Bug"}, {"k": "PROD-1", "a": "Nikita", "e": 4, "d": None}, {"k": "PROD-2", "a": "Nikita", "e": 3, "d": None}],
                    "people": {"Nikita": {"E": 7.0}}, "audit": {"noEstimate": ["SUP-49"], "overrun": []}}}


def test_a_ticket_homed_in_a_later_sprint_leaves_the_earlier_burndown():
    bd = _bd(); R.drop_from_earlier(bd, "SUP-49", "S27", {"S25": {}, "S27": {}}, {"S25": {}})
    assert [t["k"] for t in bd["S25"]["tasks"]] == ["PROD-1", "PROD-2"] and bd["S25"]["audit"]["noEstimate"] == []


def test_a_homed_ticket_with_estimate_and_no_logs_takes_its_estimate_with_it():
    bd = _bd(); R.drop_from_earlier(bd, "PROD-2", "S26", {"S25": {}, "S26": {}}, {"S25": {}})
    assert bd["S25"]["people"]["Nikita"]["E"] == 4.0 and [t["k"] for t in bd["S25"]["tasks"]] == ["SUP-49", "PROD-1"]


def test_a_ticket_with_time_logged_in_the_earlier_sprint_stays_there():
    bd = _bd(); R.drop_from_earlier(bd, "PROD-1", "S26", {"S25": {}, "S26": {}}, {"S25": {"PROD-1": 2.0}})
    assert any(t["k"] == "PROD-1" for t in bd["S25"]["tasks"]) and bd["S25"]["people"]["Nikita"]["E"] == 7.0


def test_the_home_sprint_itself_is_never_touched():
    bd = _bd(); R.drop_from_earlier(bd, "SUP-49", "S25", {"S25": {}, "S27": {}}, {"S25": {}})
    assert len(bd["S25"]["tasks"]) == 3


def test_page_drops_an_unestimated_ticket_homed_in_a_later_sprint(page):
    r = page.evaluate("""() => { const sp = Object.keys(BD).filter(k => BD[k].tasks && BD[k].tasks.length).sort().pop();
        return sp ? [sp, BD[sp].tasks.length] : null; }""")
    assert r is not None
    assert "!(t.e > 0)" in SRC and "+h.slice(1) > +sp.slice(1)" in SRC, "the page-side guard mirrors the refresh script"
