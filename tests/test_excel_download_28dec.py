"""28 Dec 2026: Download Excel on every list page (dependency-free .xlsx writer inside the page).
 - the file is a valid zip (CRC32 checked) and a valid workbook (read back by hand, and with openpyxl when installed)
 - it holds exactly the rows the page shows under its current filters, with title block, frozen header, auto filter, no gridlines, landscape print
 - the button sits at the right end of each page toolbar, as tall as its neighbours (44 px on a phone), in both themes
 - states before, during and after a click: popover open and close, Escape, outside click, repeated clicks, no rows, a failure"""
import io, json, pathlib, re, sys, zipfile, zlib
import xml.etree.ElementTree as ET
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_alignment import open_all
from test_ui_roles_25dec import go
from test_coverage_views import cov_for
from test_table_shell_26dec import RT_FILES

ROOT = pathlib.Path(__file__).resolve().parent.parent
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
TABS = ["map", "people", "backlog", "cap", "tlog", "leave", "docs", "pts", "retro", "log"]
NAME = {"map": "Map", "people": "Scrum", "backlog": "Backlog", "cap": "Capacity", "tlog": "Time_logging", "leave": "Leave", "docs": "Technical_documents", "pts": "Story_points", "retro": "Retrospectives", "log": "Pull_log"}


def rich(ctx_factory, mock, width=1440, scheme="light"):
    pg = open_all(ctx_factory, mock, width, scheme); pg.evaluate(RT_FILES); c, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", c); return pg


def visit(pg, t):
    go(pg, t)
    if t == "retro": pg.evaluate("() => { RT.loaded = true; RT.err = ''; renderRetro(); }")
    pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(250)


def download(pg):
    with pg.expect_download() as d: pg.evaluate("document.querySelector('.xlbtn').click()")
    return d.value.suggested_filename, pathlib.Path(d.value.path()).read_bytes()


def read_xlsx(data):
    """independent of the writer: unzip (CRC checked), parse the sheet xml by hand, return (cells by row number, sheet xml root, zip)"""
    z = zipfile.ZipFile(io.BytesIO(data)); assert z.testzip() is None
    names = set(z.namelist()); assert {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/styles.xml", "xl/worksheets/sheet1.xml"} <= names, names
    for n in names: ET.fromstring(z.read(n))      # every part is well-formed xml
    sh = ET.fromstring(z.read("xl/worksheets/sheet1.xml")); rows = {}
    for r in sh.iter("{%s}row" % NS["m"]):
        cells = []
        for c in r.findall("m:c", NS):
            v = c.find("m:v", NS); i = c.find("m:is/m:t", NS)
            cells.append(i.text if c.get("t") == "inlineStr" and i is not None else float(v.text) if v is not None else None)
        rows[int(r.get("r"))] = cells
    return rows, sh, z


def body(rows):
    return rows[5], [rows[k] for k in sorted(rows) if k > 5]


@pytest.mark.parametrize("t", TABS)
def test_every_page_exports_a_valid_workbook_of_the_rows_it_shows(ctx_factory, mock, t):
    pg = rich(ctx_factory, mock); visit(pg, t)
    name, data = download(pg)
    pat = {"backlog": r"Canary_Backlog_All", "leave": r"Canary_Leave_[A-Z][a-z]{2}_\d{4}", "retro": r"Canary_Retrospectives_All", "map": r"Canary_Sprints?_\d+(_to_\d+)?_Map"}.get(t, r"Canary_Sprint_\d+_%s" % NAME[t])      # 28 Dec 2026: a page that is not about the selected sprint names its own scope
    assert re.fullmatch(pat + r"_\d{4}-\d{2}-\d{2}\.xlsx", name), name
    rows, sh, z = read_xlsx(data); heads, rest = body(rows)
    assert rows[1][0].startswith("Canary sprint dashboard") and rows[2][0] and rows[3][0].startswith("Filters: ")
    if t in ("backlog", "leave", "retro"): assert "Sprint 24" not in rows[2][0], rows[2][0]
    assert sh.find("m:sheetViews/m:sheetView", NS).get("showGridLines") == "0"
    pane = sh.find("m:sheetViews/m:sheetView/m:pane", NS); assert pane.get("state") == "frozen" and pane.get("ySplit") == "5"
    af = sh.find("m:autoFilter", NS); assert af is not None and af.get("ref").startswith("A5:")
    assert sh.find("m:pageSetup", NS).get("orientation") == "landscape"
    w = [float(c.get("width")) for c in sh.iter("{%s}col" % NS["m"])]; assert len(w) == len(heads) and all(8 <= x <= 56 for x in w)
    shown = pg.evaluate("t => xlModel(t).rows.length", t)
    nontotal = [r for r in rest if not (r and isinstance(r[0], str) and r[0].startswith("Total"))]
    assert len(nontotal) == shown and shown >= 1
    assert f"{shown} row" in rows[3][0]
    assert b"FF1F4E78" in z.read("xl/styles.xml")      # navy header fill


def test_rows_equal_what_the_table_on_the_page_shows(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs")
    page_rows = pg.evaluate("[...document.querySelectorAll('#covbody tbody tr')].map(r => r.cells[0].innerText.trim())")
    _, data = download(pg); rows, _, _ = read_xlsx(data); _, rest = body(rows)
    assert [r[1] for r in rest] == page_rows and len(page_rows) == 6


def test_a_filter_narrows_the_export(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs")
    pg.evaluate("document.getElementById('cvfb').click()"); pg.select_option("#cvwho", "Nikita"); pg.wait_for_timeout(300)
    left = pg.evaluate("[...document.querySelectorAll('#covbody tbody tr')].map(r => r.cells[0].innerText.trim())"); assert 0 < len(left) < 6
    _, data = download(pg); rows, _, _ = read_xlsx(data); _, rest = body(rows)
    assert [r[1] for r in rest] == left and "Person: Nikita" in rows[3][0]
    pg.fill("#cvq", "PROD-9101"); pg.wait_for_timeout(900)      # past the 0.7 s pause that stops a double click making two files
    _, data = download(pg); rows, _, _ = read_xlsx(data); _, rest = body(rows)
    assert [r[1] for r in rest] == ["PROD-9101"] and "Search: PROD-9101" in rows[3][0]


def test_numbers_are_numbers_and_the_total_adds_up(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "pts")
    _, data = download(pg); rows, sh, z = read_xlsx(data); heads, rest = body(rows)
    est = heads.index("Estimate (h)"); stories = [r for r in rest if r[0] == "User story"]
    assert all(r[est] is None or isinstance(r[est], float) for r in rest)
    tot = rest[-1]; assert tot[0] == "Total, user stories" and tot[est] == sum(r[est] or 0 for r in stories) == 24.0
    visit(pg, "tlog"); _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    lg = heads.index("Logged (h)"); assert rest[-1][lg] == sum(r[lg] or 0 for r in rest[:-1] if r[0] == "User story") == 12.0


def test_backlog_and_capacity_totals_and_the_team_row(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "backlog")
    _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    assert heads[0] == "Left sprint" and rest[0][0] == "Sprint 23" and rest[-1][0] == "Total" and rest[-1][heads.index("Tasks")] == 1.0
    visit(pg, "cap"); _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    c = heads.index("Capacity (h)"); assert rest[-1][0] == "Team" and rest[-1][c] == sum(r[c] for r in rest[:-1])


def test_scrum_levels_and_context(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "people")
    _, data = download(pg); rows, _, _ = read_xlsx(data); heads, rest = body(rows)
    assert {"Epic", "User story", "Task"} <= {r[0] for r in rest}
    t = next(r for r in rest if r[1] == "PROD-9121")
    assert t[heads.index("User story")].startswith("PROD-9102") and t[heads.index("Owner")] == "Sumit" and t[heads.index("Hours")] == 16.0
    pg.evaluate("document.querySelector('[data-pv=task]').click()"); pg.wait_for_timeout(300)
    _, data = download(pg); rows, _, _ = read_xlsx(data); _, rest = body(rows)
    assert {r[0] for r in rest} == {"Task"} and "View: Tasks" in rows[3][0]


def test_hostile_text_and_big_files_survive(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs")
    assert pg.evaluate("xlCrc(new TextEncoder().encode('hello world'))") == zlib.crc32(b"hello world")
    ms = pg.evaluate("""() => { const t0 = performance.now(), rows = Array.from({length: 20000}, (_, i) => ['PROD-' + i, 'Title ' + i + ' ' + 'x'.repeat(i % 40), i % 7 ? i / 3 : null]);
      xlBuild({ page: 'Big', title: 'Big', sprint: 'S', asof: '', filters: 'none', heads: ['K', 'T', 'N'], rows, total: { label: 'Total', cols: [2] } }); return performance.now() - t0; }""")
    assert ms < 4000
    data = bytes(pg.evaluate("""() => Array.from(xlBuild({ page: 'A/B:C*[x]?', title: 'T <&> "q"', sprint: 'S', asof: '', filters: 'none', heads: ['H<1>', 'n', 'T'],
      rows: [['=1+1 & <b>"x"</b> \\u{1F600}', 1.25, 'a\\nb'], ['\\u00e9', -3, null]], total: { label: 'Total', cols: [1] } }))"""))
    rows, sh, zf = read_xlsx(data)
    assert rows[6][0] == '=1+1 & <b>"x"</b> \U0001F600' and rows[6][1] == 1.25 and rows[8][1] == -1.75
    assert b"A B C" in zf.read("xl/workbook.xml")      # characters Excel forbids in a sheet name are replaced
    try:
        import openpyxl
    except ImportError:
        return
    ws = openpyxl.load_workbook(io.BytesIO(data)).active
    assert ws.freeze_panes == "A6" and ws.auto_filter.ref == "A5:C7" and ws["A6"].data_type == "s"      # text that looks like a formula stays text
    assert ws.sheet_view.showGridLines is False and ws.page_setup.orientation == "landscape" and ws["A5"].fill.fgColor.rgb.endswith("1F4E78")


def test_no_rows_disables_the_button_with_a_plain_reason_and_no_file(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs"); got = []; pg.on("download", lambda d: got.append(d))
    pg.fill("#cvq", "zzzz-nothing"); pg.wait_for_timeout(500)
    b = pg.locator(".xlbtn"); assert b.get_attribute("aria-disabled") == "true" and "No rows match the filters" in b.get_attribute("title")
    b.click(force=True); pg.wait_for_selector(".tst.info"); assert "No Excel file" in pg.locator(".tst.info").inner_text(); pg.wait_for_timeout(500)
    assert not got
    pg.fill("#cvq", ""); pg.wait_for_timeout(400); assert pg.locator(".xlbtn").get_attribute("aria-disabled") == "false"      # t+1: back to ready
    visit(pg, "leave"); pg.evaluate("() => { lvWho = LV_PEOPLE.find(n => !LEAVE_FLAT.some(x => x.name === n && x.date.startsWith(lvMonth))); renderLeave(); }"); pg.wait_for_timeout(400)      # a person with no leave this month
    b = pg.locator(".xlbtn"); assert b.get_attribute("aria-disabled") == "true" and "Nothing to download" in b.get_attribute("title")


def test_a_failure_is_a_toast_not_a_silent_nothing(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs"); got = []; pg.on("download", lambda d: got.append(d))
    pg.evaluate("window.__U = window.xlBuild; window.xlBuild = function () { throw new Error('boom'); }; 0")
    pg.evaluate("document.querySelector('.xlbtn').click()"); pg.wait_for_selector(".tst.error")
    assert "could not be made" in pg.locator(".tst.error").inner_text() and pg.locator(".tst.error").get_attribute("role") == "alert" and not got
    pg.evaluate("window.xlBuild = window.__U; 0"); pg.wait_for_timeout(900); name, _ = download(pg); assert name.endswith(".xlsx")      # t+1: it works again


def test_repeated_clicks_make_one_file_and_one_toast(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs"); got = []; pg.on("download", lambda d: got.append(d))
    for _ in range(4): pg.evaluate("document.querySelector('.xlbtn').click()")
    pg.wait_for_timeout(900); assert len(got) == 1 and pg.locator(".tst.success").count() == 1
    assert pg.locator(".xlbtn").get_attribute("aria-busy") is None      # t+1: free again
    pg.evaluate("document.querySelector('.xlbtn').click()"); pg.wait_for_timeout(700); assert len(got) == 2


def test_popover_states_around_the_button(ctx_factory, mock):
    pg = rich(ctx_factory, mock); visit(pg, "docs"); got = []; pg.on("download", lambda d: got.append(d))
    pop = lambda: pg.evaluate("!document.getElementById('cvpop').hidden")
    pg.click("#cvfb"); assert pop(); pg.keyboard.press("Escape"); assert not pop()      # open, then Escape
    pg.click("#cvfb"); assert pop(); pg.click("#v-docs h2.pgtitle"); assert not pop()      # open, then an outside click
    pg.click("#cvfb"); assert pop(); pg.click(".xlbtn"); pg.wait_for_timeout(800); assert not pop() and len(got) == 1      # open, then the button: the file comes, the popover closes
    pg.focus(".xlbtn"); pg.keyboard.press("Enter"); pg.wait_for_timeout(900)      # keyboard: Enter downloads and focus stays on the button
    assert len(got) == 2 and pg.evaluate("document.activeElement.classList.contains('xlbtn')")


def test_one_button_survives_rerenders_and_tab_changes(ctx_factory, mock):
    pg = rich(ctx_factory, mock)
    for t in ["docs", "pts", "backlog", "cap", "leave", "docs"]:
        visit(pg, t); assert pg.locator(".xlbtn").count() == 1 and pg.evaluate("t => !!document.querySelector('#v-' + t + ' .xlbtn')", t)
    pg.evaluate("document.getElementById('cvfb').click()"); pg.select_option("#cvlvl", "e"); pg.wait_for_timeout(400)
    assert pg.locator(".xlbtn").count() == 1 and "2 rows" in pg.locator(".xlbtn").get_attribute("title")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_button_sits_at_the_right_end_with_the_height_of_its_neighbours(ctx_factory, mock, width, scheme):
    pg = rich(ctx_factory, mock, width, scheme); bad = []
    for t in TABS:
        visit(pg, t)
        r = pg.evaluate("""() => { const b = document.querySelector('.xlbtn'), h = b.parentElement, bb = b.getBoundingClientRect(), hr = h.getBoundingClientRect(), vp = innerWidth, cs = getComputedStyle(b);
          const nb = [...h.querySelectorAll('.ctl, .btn')].filter(x => x !== b && x.getBoundingClientRect().height > 0 && !x.closest('[hidden]')).map(x => Math.round(x.getBoundingClientRect().height));
          return { h: Math.round(bb.height), right: Math.round(bb.right), hostRight: Math.round(hr.right), nb, vp, label: (b.innerText.trim() || b.getAttribute('aria-label') || ''), svg: !!b.querySelector('svg'), over: document.documentElement.scrollWidth > vp, shown: bb.width > 0 && cs.visibility !== 'hidden' }; }""")
        if r["label"] != "Download Excel" or not r["svg"] or not r["shown"] or r["over"]: bad.append((t, "look", r))
        if width > 720 and r["h"] != 40: bad.append((t, "height", r))
        if width <= 720 and r["h"] < 44: bad.append((t, "tap", r))
        if width > 720 and r["nb"] and t in ("docs", "pts", "tlog", "backlog", "retro") and r["h"] != min(r["nb"]): bad.append((t, "neighbour", r))
        if width > 720 and r["hostRight"] - r["right"] > 3 and t != "map": bad.append((t, "right end", r))
        if r["right"] > r["vp"]: bad.append((t, "outside", r))
    assert not bad, bad[:6]


def test_page_security_policy_allows_the_download(ctx_factory, mock):
    csp = json.loads((ROOT / "vercel.json").read_text())["headers"][0]["headers"][0]["value"]
    assert "default-src 'self'" in csp      # a blob download is a navigation to a saved file, not a fetch: no directive blocks it, so none is added
    pg = ctx_factory(width=1440); errs = []
    pg.on("console", lambda m: errs.append(m.text) if "Content Security Policy" in m.text else None)
    def addcsp(route):
        r = route.fetch(); h = dict(r.headers); h["content-security-policy"] = csp; route.fulfill(response=r, headers=h)
    pg.route("**/index.html", addcsp); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs"); pg.wait_for_function("D.stories.length > 0")
    c, _ = cov_for(pg); pg.evaluate("c => { COV = c; }", c); go(pg, "docs"); pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(300)
    name, data = download(pg); assert name.endswith(".xlsx") and data[:2] == b"PK" and not errs, errs


def test_the_page_stays_under_the_size_guard():
    assert (ROOT / "index.html").stat().st_size < 830_000


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_click_states_before_during_after_on_every_page(ctx_factory, mock, width, scheme):
    pg = rich(ctx_factory, mock, width, scheme); bad = []
    for t in TABS:
        visit(pg, t); b = pg.locator(".xlbtn")
        before = (b.get_attribute("aria-disabled"), b.get_attribute("aria-busy"))      # t-1: ready, not busy
        name, data = download(pg)
        shown = pg.locator(".tst.success").count(); toast = pg.locator(".tst.success").first.inner_text() if shown else ""      # t: a success toast with the file name
        pg.wait_for_timeout(900)
        after = (b.get_attribute("aria-busy"), pg.evaluate("document.querySelectorAll('.xlbtn').length"))      # t+1: free again, still one button
        if before != ("false", None) or name not in toast or after != (None, 1) or data[:2] != b"PK": bad.append((t, before, toast[:60], after))
        pg.evaluate("document.querySelectorAll('.tst').forEach(x => x.remove())")
    assert not bad, bad[:5]
