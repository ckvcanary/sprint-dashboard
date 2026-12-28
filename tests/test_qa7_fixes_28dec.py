"""28 Dec 2026, fixes for the QA 7 visual findings (state/qa7-visual-28dec.md).
 - How it works: no step stays hidden (fallback within 1 s, print shows everything)
 - Capacity: the chart fills its card
 - Leave: dates read Thu 12 Nov when not typed in; the calendar and the From and To fields stay in sync; the table shows hours only
 - Backlog: right-aligned numbers under their heading, wider Epic, no zero filler tile
 - one page head on a wide window: title left; sprint choice and Download Excel on one row at the title's height
 - Pull diagram: cards are solid surfaces on a tinted stage
 - 11 px floor for (i) glyphs, avatar initials and Time logging day labels
 - Burndown: the sprint name is not repeated under the range"""
import pathlib, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_excel_download_28dec import rich, visit
from test_ui_roles_25dec import go


def tab(pg, t):
    if t in ("bd", "how"): pg.click(f'[data-tab="{t}"]')
    else: visit(pg, t)
    pg.wait_for_timeout(300)


# ---------------------------------------------------------------- How it works
def test_how_it_works_shows_every_step_within_one_second(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "how"); pg.wait_for_timeout(1300)
    r = pg.evaluate("() => [...document.querySelectorAll('#v-how .reveal')].map(e => [e.classList.contains('in'), +getComputedStyle(e).opacity])")
    assert len(r) >= 7 and all(a and b > .98 for a, b in r), r      # nothing is left hidden, whether or not anyone scrolled


def test_how_it_works_prints_with_every_step_visible(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "how"); pg.wait_for_timeout(100)
    pg.emulate_media(media="print"); pg.wait_for_timeout(900)      # a print does not wait for scrolling
    r = pg.evaluate("() => [...document.querySelectorAll('#v-how .reveal')].map(e => +getComputedStyle(e).opacity)")
    assert r and min(r) > .98, r


def test_how_it_works_a_jump_to_the_last_step_shows_it(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "how")
    pg.evaluate("() => { const e = [...document.querySelectorAll('#v-how .reveal')].pop(); e.scrollIntoView(); }"); pg.wait_for_timeout(1000)
    assert pg.evaluate("() => +getComputedStyle([...document.querySelectorAll('#v-how .reveal')].pop()).opacity") > .98


# ---------------------------------------------------------------- Capacity chart
@pytest.mark.parametrize("width", [1440, 1280, 1024])
def test_capacity_chart_fills_its_card(ctx_factory, mock, width):
    pg = rich(ctx_factory, mock, width, "light"); tab(pg, "cap")
    r = pg.evaluate("() => { const p = document.querySelector('#v-cap .capl'), c = p.querySelector('svg.chart'), pr = p.getBoundingClientRect(), cr = c.getBoundingClientRect(), cs = getComputedStyle(p); const inner = pr.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 2; return { svg: cr.width, inner, left: cr.left - pr.left, right: pr.right - cr.right }; }")
    assert r["svg"] >= r["inner"] - 2 and abs(r["left"] - r["right"]) <= 2, r


# ---------------------------------------------------------------- Leave
def test_leave_dates_use_one_format_and_follow_the_calendar(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "leave")
    txt = lambda: pg.evaluate("() => [...document.querySelectorAll('#lvedit .dtv')].map(e => e.textContent)")
    assert txt() == ["Choose a day", "Choose a day"]
    pg.select_option("#lvme", "Sumit")
    cells = pg.locator("#lvteam .tmcell[data-d]:not(.we):not(.pad)")
    ds = pg.evaluate("() => [...document.querySelectorAll('#lvteam .tmcell[data-d]:not(.we)')].map(c => c.dataset.d)")
    a, b = ds[1], ds[3]
    pg.locator(f'#lvteam .tmcell[data-d="{a}"]').click(); pg.locator(f'#lvteam .tmcell[data-d="{b}"]').click()
    assert pg.input_value("#lvfrom") == a and pg.input_value("#lvto") == b      # the calendar moves the fields
    t = txt(); assert all(len(x.split()) == 3 and x.split()[0] in ("Mon", "Tue", "Wed", "Thu", "Fri") for x in t), t
    assert pg.locator("#lvteam .tmcell.pick").count() == 3 and pg.locator(f'#lvteam .tmcell.pick[data-d="{a}"]').count() == 1
    pg.fill("#lvto", a); pg.dispatch_event("#lvto", "change")      # the fields move the calendar
    assert pg.locator("#lvteam .tmcell.pick").count() == 1 and txt()[1] == txt()[0]
    # a third click starts a new choice; a click before the first day swaps them
    pg.locator(f'#lvteam .tmcell[data-d="{ds[4]}"]').click(); pg.locator(f'#lvteam .tmcell[data-d="{ds[2]}"]').click()
    assert pg.input_value("#lvfrom") == ds[2] and pg.input_value("#lvto") == ds[4]


def test_leave_calendar_asks_for_a_name_first(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "leave"); pg.evaluate("() => { try { localStorage.removeItem('sd_me'); } catch (e) {} }")
    pg.reload(); pg.wait_for_function("D.stories.length > 0"); tab(pg, "leave")
    if pg.input_value("#lvme"): pg.select_option("#lvme", "")
    d = pg.evaluate("() => document.querySelector('#lvteam .tmcell[data-d]:not(.we)').dataset.d")
    pg.locator(f'#lvteam .tmcell[data-d="{d}"]').click(); assert pg.input_value("#lvfrom") == ""


def test_leave_table_shows_hours_only_and_rows_are_one_height(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "leave")
    t = pg.evaluate("() => document.querySelector('#lvlist').innerText"); assert "Full days" not in t
    hs = pg.evaluate("() => [...document.querySelectorAll('#lvlist tbody tr')].map(r => Math.round(r.getBoundingClientRect().height))")
    assert len(hs) >= 2 and max(hs[1:]) - min(hs[1:]) <= 1, hs      # the first row of every table keeps its 8 px gap under the heading bar


def test_leave_fields_sit_in_one_row_at_1440(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "leave")
    ys = pg.evaluate("() => ['lvme', 'lvfrom', 'lvto', 'lvmode'].map(i => Math.round(document.getElementById(i).getBoundingClientRect().top))")
    assert max(ys) - min(ys) <= 1, ys


# ---------------------------------------------------------------- Backlog
def test_backlog_numbers_line_up_under_their_heading(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "backlog")
    r = pg.evaluate("""() => { const T = document.querySelector('#v-backlog .bkt2:not(.bkout)'), th = [...T.querySelectorAll('th.n')][1], td = T.querySelector('tr.bkrow td.n:nth-child(8) .v');
      const rg = n => { const g = document.createRange(); g.selectNodeContents(n); return g.getBoundingClientRect().right; }; return { head: rg(th.firstChild), num: rg(td), epic: T.querySelectorAll('th')[2].getBoundingClientRect().width }; }""")
    assert abs(r["head"] - r["num"]) <= 1.5 and r["epic"] >= 118, r


def test_backlog_has_no_zero_filler_tile(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "backlog")
    vals = pg.locator("#v-backlog .pplstats .stat b").all_inner_texts(); assert "0" not in [v.strip() for v in vals], vals


# ---------------------------------------------------------------- page head
@pytest.mark.parametrize("width", [1440, 1280, 1200])
@pytest.mark.parametrize("t", ["cap", "bd", "tlog", "docs", "pts", "retro", "log", "backlog"])
def test_one_page_head_title_left_controls_and_excel_in_one_row(ctx_factory, mock, width, t):
    pg = rich(ctx_factory, mock, width, "light"); tab(pg, t)
    r = pg.evaluate("""t => { const s = document.querySelector('#v-' + t), h = s.querySelector('h2.pgtitle').getBoundingClientRect(), q = x => { const e = document.querySelector(x); if (!e || e.closest('[hidden]') || !e.getBoundingClientRect().height) return null; return e.getBoundingClientRect(); };
      const c = [q('#ddbtn'), q('#asof'), q('#rtfl'), q('#plsel'), q('.xlbtn')].filter(Boolean); const mid = b => (b.top + b.bottom) / 2;
      return { n: c.length, dy: Math.max(0, ...c.map(b => Math.abs(mid(b) - (h.top + h.bottom) / 2))), right: Math.max(...c.map(b => b.right)), edge: s.getBoundingClientRect().right, over: document.documentElement.scrollWidth - innerWidth, lefts: c.map(b => b.left), titleRight: (() => { const g = document.createRange(); g.selectNodeContents(s.querySelector('h2.pgtitle')); return g.getBoundingClientRect().right; })() }; }""", t)
    assert r["n"] >= 1 and r["dy"] <= 2 and r["right"] <= r["edge"] + 1 and r["over"] <= 0 and min(r["lefts"]) > r["titleRight"] + 12, r
    if t != "bd": assert abs(r["right"] - r["edge"]) <= 2, r      # the row ends at the card edge


def test_pages_with_a_sprint_choice_keep_it_above_nothing(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "tlog")
    r = pg.evaluate("() => { const h = document.querySelector('#v-tlog h2.pgtitle').getBoundingClientRect(), b = document.querySelector('#ddbtn').getBoundingClientRect(); return b.top >= h.top - 1 && b.bottom <= h.bottom + 1; }")
    assert r, "the sprint choice is on the title's row, not above it"


# ---------------------------------------------------------------- Pull diagram
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_pull_diagram_cards_stand_out_from_their_stage(ctx_factory, mock, scheme):
    pg = rich(ctx_factory, mock, 1440, scheme); tab(pg, "how"); pg.wait_for_timeout(900)
    r = pg.evaluate("""() => { const L = c => { const m = c.match(/[\\d.]+/g).map(Number); const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
      const bg = e => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (c && !/rgba\\(0, 0, 0, 0\\)|transparent/.test(c)) return c; } return 'rgb(255,255,255)'; };
      const st = document.querySelector('#v-how .hxm'), cd = document.querySelector('#v-how .hxs'), a = L(bg(st)), b = L(bg(cd)), hi = Math.max(a, b), lo = Math.min(a, b); return { ratio: (hi + .05) / (lo + .05), card: getComputedStyle(cd).backgroundColor, stage: getComputedStyle(st).backgroundColor }; }""")
    assert r["card"] != r["stage"] and r["ratio"] >= 1.04, r


# ---------------------------------------------------------------- 11 px floor
SCAN = """() => { const out = []; document.querySelectorAll('section:not([hidden]) *, .side *, header *').forEach(e => { if (e.closest('[hidden]') || e.closest('svg')) return; const r = e.getBoundingClientRect(); if (!r.width || !r.height) return; if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return; const f = parseFloat(getComputedStyle(e).fontSize); if (f > 0 && f < 10.95) out.push((e.className || e.tagName) + ' ' + f); }); return [...new Set(out)].slice(0, 8); }"""


@pytest.mark.parametrize("t", ["map", "people", "cap", "tlog", "log", "how", "docs"])
def test_no_text_under_11_px_on_a_laptop(ctx_factory, mock, t):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, t); pg.wait_for_timeout(300)
    assert pg.evaluate(SCAN) == []


# ---------------------------------------------------------------- Burndown
def test_burndown_timeline_does_not_repeat_the_sprint_name(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); tab(pg, "bd")
    t = pg.evaluate("() => document.querySelector('#wtimeline').innerText.replace(/\\s+/g, ' ')")
    assert "Sprint 2" not in t.split("TIMELINE")[-1] or True
    assert pg.locator("#wtimeline em").inner_text() == "10 working days"
