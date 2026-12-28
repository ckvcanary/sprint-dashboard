"""28 Dec 2026, fixes for the QA 6 functional findings (state/qa6-functional-28dec.md), second batch.
 - Excel: hour and day columns are numbers (totals add up), 'No estimate' sits in a note column, days are real Excel dates, over/under capacity is one signed number,
   a pull log cell never runs two sentences together, a cell is cut at 32,000 characters, and a page that is not about one sprint names its own scope
 - Leave form: dates outside the allowed range and weekend-only selections give a plain reason and disable Save and Remove
 - phone: the small buttons keep a 44 px touch area
 - Guide on a laptop: the card never sits on the highlighted part
 - Burndown: the Everyone verdict agrees with the person rows
 - Refresh: a refused (403) answer does not say "try again"
 - Pull log: no sideways page scroll at tablet width"""
import datetime, json, pathlib, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_excel_download_28dec import rich, visit, download, read_xlsx, body
from test_ui_roles_25dec import go
from test_alignment import open_all


def serial(y, m, d): return (datetime.date(y, m, d) - datetime.date(1899, 12, 30)).days


# ---------------------------------------------------------------- Excel
def test_leave_hours_are_numbers_and_the_total_adds_up(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "leave")
    _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    h = heads.index("Hours"); people = [r for r in rest if r[0] != "Total"]
    assert all(isinstance(r[h], float) for r in people), people
    assert rest[-1][0] == "Total" and rest[-1][h] == sum(r[h] for r in people) > 0 and rest[-1][heads.index("Days")] == sum(r[heads.index("Days")] for r in people)
    assert "Hours note" not in heads      # full-day rows carry no note, so no note column


def test_backlog_remaining_is_numeric_with_a_separate_note(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "backlog")
    r = pg.evaluate("""() => { const t = document.createElement('table'); t.innerHTML = '<thead><tr><th>Ticket</th><th>Remaining (h)</th></tr></thead><tbody><tr><td>A</td><td>24<span class="vsm nw">2 without estimate</span></td></tr><tr><td>B</td><td><span class="bknoe">No estimate</span></td></tr><tr><td>C</td><td>6</td></tr></tbody>'; const g = xlMerge([xlTable(t)]); return g; }""")
    assert r["heads"] == ["Ticket", "Remaining (h)", "Remaining note"]
    assert [x[1] for x in r["rows"]] == [24, None, 6] and [x[2] for x in r["rows"]] == ["2 without estimate", "No estimate", None]
    _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    c = heads.index("Remaining (h)"); assert all(x[c] is None or isinstance(x[c], float) for x in rest) and rest[-1][c] == sum(x[c] or 0 for x in rest[:-1])


def test_days_are_real_excel_dates(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "backlog")
    assert pg.evaluate("xlDateSerial('Thu 17 Dec 2026')") == serial(2026, 12, 17) and pg.evaluate("xlDateSerial('Tue 27 Oct 2026')") == serial(2026, 10, 27)
    assert pg.evaluate("xlDateSerial('Fri 17 Dec 2026')") is None      # the weekday must fit the date
    assert pg.evaluate("xlDateSerial('31 Feb')") is None and pg.evaluate("xlDateSerial('PROD-1')") is None
    _, data = download(pg); rows, sh, z = read_xlsx(data); heads, rest = body(rows)
    for col in ("Moved out", "Reported"):
        c = heads.index(col); assert all(isinstance(x[c], float) and x[c] > 40000 for x in rest[:-1]), col
    assert b'formatCode="ddd d mmm yyyy"' in z.read("xl/styles.xml")
    xml = z.read("xl/worksheets/sheet1.xml").decode(); assert 't="inlineStr"><is><t xml:space="preserve">Fri 6 Nov' not in xml
    visit(pg, "log"); _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    assert all(isinstance(x[heads.index("Date")], float) for x in rest)


def test_capacity_over_or_under_is_one_signed_number(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "cap")
    _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    o = heads.index("Over (+) or under (−) capacity (h)"); e = heads.index("Original estimate (h)"); c = heads.index("Capacity (h)")
    for r in rest: assert isinstance(r[o], float) and abs(r[o] - (r[e] - r[c])) < .06, r
    assert "Result" in heads


def test_pull_log_cell_never_glues_sentences_together(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "log")
    _, data = download(pg); rows, _, _ = read_xlsx(data); _, rest = body(rows)
    cells = [x for r in rest for x in r if isinstance(x, str) and "Started by" in x]
    assert cells and all("Pulled · " in x and " · Started by" in x and "AMStarted" not in x and "PMStarted" not in x for x in cells), cells


def test_a_cell_over_the_excel_limit_is_cut(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs")
    data = bytes(pg.evaluate("""() => Array.from(xlBuild({ page: 'Big', title: 'x'.repeat(40000), sprint: 'S', asof: '', filters: 'none', heads: ['K'], rows: [['y'.repeat(33000)]] }))"""))
    rows, _, _ = read_xlsx(data)
    assert len(rows[1][0]) <= 32000 and rows[1][0].endswith("…") and len(rows[6][0]) <= 32000


def test_map_with_several_sprints_names_the_range_and_other_pages_name_their_scope(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "map")
    pg.evaluate("() => { selMap = SP.map(s => s.id); }")
    m = pg.evaluate("() => { const m = xlModel('map'); return { file: m.file, sprint: m.sprint, ids: selMap.length }; }")
    assert m["ids"] > 1 and "_Map_" in m["file"] and m["file"].startswith("Canary_Sprints_") and "_to_" in m["file"] and m["sprint"].startswith("Sprints ") and " to " in m["sprint"], m
    pg.evaluate("() => { selMap = [selOne]; }"); one = pg.evaluate("xlModel('map').file"); assert one.startswith("Canary_Sprint_") and "_to_" not in one, one
    for t, word in (("backlog", "Backlog_All"), ("retro", "Retrospectives_All")):
        visit(pg, t); f = pg.evaluate("t => xlModel(t).file", t); assert word in f and "Sprint_2" not in f, f
    visit(pg, "leave"); f = pg.evaluate("xlModel('leave').file"); assert f.startswith("Canary_Leave_") and "Sprint" not in f, f


# ---------------------------------------------------------------- Leave form
def _form(pg, who="Aditi", frm="", to=""):
    pg.evaluate("([w, a, b]) => { lvMe = w; lvFrom = a; lvTo = b || a; lvBits(); }", [who, frm, to])


def test_leave_dates_outside_the_range_are_refused_with_a_reason(ctx_factory, mock):
    pg = rich(ctx_factory, mock); go(pg, "leave"); pg.wait_for_selector("#lvsave")
    _form(pg, frm="2020-01-06")
    assert pg.evaluate("lvProblem()").startswith("Choose days from") and pg.evaluate("lvCheck(false)") is False
    pg.wait_for_selector(".tst.error"); assert "Choose days from" in pg.inner_text(".tst.error")
    assert pg.is_disabled("#lvsave") and pg.is_disabled("#lvremove") and pg.inner_text("#lvsum").startswith("Choose days from")
    _form(pg, frm="2031-01-06"); assert pg.evaluate("lvProblem()") and pg.is_disabled("#lvsave")


def test_weekend_only_and_backwards_selections_disable_save_and_remove(ctx_factory, mock):
    pg = rich(ctx_factory, mock); go(pg, "leave"); pg.wait_for_selector("#lvsave")
    sat = pg.evaluate("() => { let d = todayIST(); while (new Date(dUTC(d)).getUTCDay() !== 6) d = dStr(dUTC(d) + 864e5); return d; }")
    sun = (datetime.date.fromisoformat(sat) + datetime.timedelta(days=1)).isoformat()
    _form(pg, frm=sat, to=sun); assert pg.is_disabled("#lvsave") and pg.is_disabled("#lvremove") and "No working days" in pg.inner_text("#lvsum")
    _form(pg, frm=sun, to=sat); assert pg.is_disabled("#lvsave") and "To is before From" in pg.inner_text("#lvsum")
    mon = (datetime.date.fromisoformat(sat) + datetime.timedelta(days=2)).isoformat()
    _form(pg, frm=mon); assert pg.evaluate("lvProblem()") == "" and not pg.is_disabled("#lvsave")
    assert pg.is_disabled("#lvremove") and pg.get_attribute("#lvremove", "title") == "No saved leave on these days"      # 28 Dec (QA8 P3-6): nothing saved on that day, so Remove is off with its reason


# ---------------------------------------------------------------- phone taps
HIT = """() => { const out = [], hit = (e, x, y) => { const t = document.elementFromPoint(x, y); return !!t && (t === e || e.contains(t)); };
  document.querySelectorAll(SEL).forEach(e => { const r0 = e.getBoundingClientRect(); if (!r0.width || e.closest('[hidden]')) return; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const bad = [[-21, 0], [21, 0], [0, -21], [0, 21]].filter(([dx, dy]) => !hit(e, cx + dx, cy + dy)); if (bad.length) out.push([e.className, (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 30), bad.length]); });
  return out; }"""


@pytest.mark.parametrize("t,sel", [("log", "#v-log .ibtn"), ("cap", "#v-cap .mbtn"), ("how", "#v-how .ibtn")])
def test_small_phone_buttons_keep_a_44_px_touch_area(ctx_factory, mock, t, sel):
    pg = rich(ctx_factory, mock, width=390); go(pg, t); pg.wait_for_timeout(400)
    assert pg.evaluate(HIT.replace("SEL", json.dumps(sel))) == []


def test_leave_day_cells_are_44_px_wide_on_a_phone(ctx_factory, mock):
    pg = rich(ctx_factory, mock, width=390); go(pg, "leave"); pg.wait_for_selector(".tmgrid .tmcell")
    w = pg.evaluate("[...document.querySelectorAll('.tmgrid .tmcell:not(.pad)')].map(e => e.getBoundingClientRect().width).filter(x => x > 0)")
    assert w and min(w) >= 43.9, min(w)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")


# ---------------------------------------------------------------- Guide card on a laptop
@pytest.mark.parametrize("w,h", [(1440, 900), (1280, 800)])
def test_guide_card_never_covers_the_highlight(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h, scheme="light"); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs"); pg.wait_for_function("D.stories.length > 0")
    pg.click("#guidebtn"); pg.wait_for_selector("#gd #gdp .gdsecs"); pg.click("[data-gd=all]")
    n = pg.evaluate("GD.list.length"); bad = []
    for i in range(n):
        pg.evaluate("i => guideGo(i, 1)", i); pg.wait_for_timeout(420)
        r = pg.evaluate("""() => { const p = $('#gdp').getBoundingClientRect(), h = $('#gdh').getBoundingClientRect(); if ($('#gdp').classList.contains('mid') || !h.width) return null;
          return { ov: p.left < h.right && p.right > h.left && p.top < h.bottom && p.bottom > h.top, off: p.top < 0 || p.bottom > innerHeight + 1 || p.left < 0 || p.right > innerWidth + 1 }; }""")
        if r and (r["ov"] or r["off"]): bad.append((i, r))
    assert not bad, bad


# ---------------------------------------------------------------- Burndown Everyone, refresh 403, pull log scroll
def test_everyone_verdict_agrees_with_the_person_rows(ctx_factory, mock):
    pg = rich(ctx_factory, mock); go(pg, "bd"); pg.wait_for_timeout(300)
    ids = pg.evaluate("Object.keys(BD).filter(k => /^S\\d+$/.test(k))"); checked = 0
    for sid in ids:
        pg.evaluate("s => { selOne = s; tab = 'bd'; bdView = 'person'; show(); }", sid); pg.wait_for_timeout(250)
        rows = pg.evaluate("""() => [...document.querySelectorAll('#tplan tbody tr')].map(r => ({ n: r.cells[0].innerText.trim(), v: (r.querySelector('.tag') || {}).innerText || '' })).filter(x => x.v)""")
        ev = [r for r in rows if r["n"].startswith("Everyone")]; ppl = [r for r in rows if not r["n"].startswith("Everyone")]
        if not ev or not ppl: continue
        checked += 1; word = ev[0]["v"].strip()
        if any(r["v"].strip() in ("Not completed", "Not achievable") for r in ppl): assert word in ("Not completed", "Not achievable"), (sid, rows)
        if word in ("Completed", "Achievable"): assert not any(r["v"].strip() in ("Not completed", "Not achievable") for r in ppl), (sid, rows)
    assert checked >= 1


def test_a_refused_refresh_does_not_say_try_again(ctx_factory, mock):
    pg = ctx_factory(width=1440, height=900, scheme="light")
    pg.route("**/api/refresh*", lambda r: r.fulfill(status=403, body="{}", content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs"); pg.wait_for_function("D.stories.length > 0")
    pg.click("#rfbtn"); t = pg.locator(".tst.error"); t.wait_for(timeout=8000); txt = t.inner_text().lower()
    assert "refused" in txt and "try again in a minute" not in txt and "403" not in txt


@pytest.mark.parametrize("w", [768, 820, 900])
def test_pull_log_has_no_sideways_page_scroll(ctx_factory, mock, w):
    pg = rich(ctx_factory, mock, width=w); go(pg, "log"); pg.wait_for_timeout(400)
    for v in pg.evaluate("[...document.querySelectorAll('#plsel option')].map(o => o.value)"):
        pg.select_option("#plsel", v); pg.wait_for_timeout(200)
        assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), (w, v)


# real data (run by tests/predeploy.sh, or DASH_REAL=1): the Sprint 24 case QA 6 found
import os
from test_predeploy_realdata import site, open_page      # noqa: E402,F401  (the real-data fixture)


@pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data check")
def test_everyone_verdict_agrees_with_every_person_row_on_real_data(browser, site):
    c, pg, errs = open_page(browser, site, theme="light"); bad = []
    for sid in pg.evaluate("Object.keys(BD).filter(k => /^S\\d+$/.test(k))"):
        pg.evaluate("s => { selOne = s; tab = 'bd'; bdView = 'person'; show(); }", sid); pg.wait_for_timeout(250)
        rows = pg.evaluate("""() => [...document.querySelectorAll('#tplan tbody tr')].map(r => ({ n: r.cells[0].innerText.trim(), v: ((r.querySelector('.tag') || {}).innerText || '').trim(), t: ((r.querySelector('.vsm') || {}).title || ''), c: [...r.cells].slice(1, 5).map(c => parseFloat(c.innerText)) })).filter(x => x.v)""")
        ev = [r for r in rows if r["n"].startswith("Everyone")]; ppl = [r for r in rows if not r["n"].startswith("Everyone")]
        if not ev: continue
        # RULE (Fixer Q, 28 Dec 2026): after the sprint ends Everyone mirrors the person rows (any Not completed -> Not completed). While it runs Everyone follows the team
        # totals (team remaining estimate against team time left): Not achievable exactly when remaining > time left, and when a person row says Not achievable
        # but the team fits, the Everyone row must carry the note that names it.
        w, rem, left = ev[0]["v"], ev[0]["c"][2], ev[0]["c"][3]
        if any(r["v"] == "Not completed" for r in ppl) and w != "Not completed": bad.append((sid, "late", rows))
        if w in ("Achievable", "Not achievable"):
            if (w == "Not achievable") != (rem > left + .05): bad.append((sid, "team totals", rows))
            if w == "Achievable" and any(r["v"] == "Not achievable" for r in ppl) and "short of time on their own tasks" not in ev[0]["t"]: bad.append((sid, "note missing", rows))
    assert not bad, bad
    c.close()
