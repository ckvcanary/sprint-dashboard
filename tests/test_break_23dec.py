"""Adversarial tests of 23 Dec 2026: each test encodes one expected behaviour from CLAUDE.md and FAILS while the bug it names is in the code.
Run:  DASH_PASSWORD=x python3 -m pytest -q tests/test_break_23dec.py
No test talks to Jira or the live site. Page tests use the mock server of conftest.py and inject data into the page's own globals."""
import json, re
import pytest

BAD_TEXT = re.compile(r"\bNaN\b|\bundefined\b|Infinity|\[object Object\]|function \w*\(|\[native code\]")


def visible(pg, sel="body"):
    return pg.inner_text(sel)


def go_backlog(pg, bm):
    """the Backlog page with a board memory file of our own"""
    pg.evaluate("""bm => { BMEM = bm && bm.meta ? bm : null; BK = { items: [], sprints: {} }; BKN = {}; tab = 'backlog'; show(); }""", bm)


# ---------------------------------------------------------------- Backlog board check (boardCheck)

def test_board_check_kind_named_like_a_builtin_is_not_printed_as_javascript(page):
    """a discrepancy kind outside the fixed set must print as plain text, never the source of a JavaScript function"""
    bm = {"meta": {"rows": 3, "compared_at": "2026-12-23T13:47:17+00:00"}, "discrepancies": [{"kind": "constructor", "key": "PROD-1", "sprint": "S25", "detail": "x"}, {"kind": "toString", "key": "PROD-2", "sprint": "S25", "detail": "y"}]}
    go_backlog(page, bm); t = visible(page, "#v-backlog")
    assert not BAD_TEXT.search(t), t[:400]
    assert not page.errors, page.errors


def test_board_check_survives_a_sprint_that_is_not_text(page):
    """a discrepancy whose sprint is a number (or null) must not stop the Backlog page from drawing"""
    bm = {"meta": {"rows": 3, "compared_at": "2026-12-23T13:47:17+00:00"}, "discrepancies": [{"kind": "silent_move", "key": "PROD-1", "sprint": 25, "detail": "moved"}]}
    try: go_backlog(page, bm)
    except Exception as e: page.errors.append(str(e))
    assert not page.errors, page.errors
    assert "left a sprint unfinished" in page.evaluate("() => document.querySelector('#v-backlog').textContent")      # 28 Dec: the facts head the (closed) Filter popover


def test_board_check_with_an_unreadable_compared_at_prints_no_nan(page):
    """compared_at that is not a date: say nothing about the time rather than 'NaN undefined, NaN:NaN AM IST'"""
    for bad in ("not a date", "2026-13-45T99:99", ""):
        go_backlog(page, {"meta": {"rows": 1, "compared_at": bad}, "discrepancies": []})
        t = visible(page, "#v-backlog"); assert not BAD_TEXT.search(t), (bad, t[:300])
    assert not page.errors, page.errors


# ---------------------------------------------------------------- Scrum open-items filter (scF)

def scrum_open(pg, who="Everyone"):
    pg.evaluate("w => { selOne = 'S24'; pplWho = w; pplLost = ''; pplView = 'tree'; tab = 'people'; show(); }", who)
    pg.wait_for_selector("#v-people .stbtn")


def test_scrum_owner_filter_is_cleared_when_the_person_changes(page):
    """the owner filter of the open-items panel must not stay set to someone the drop-down no longer lists:
    the select then shows 'All owners' while the list is empty (a hidden filter)"""
    scrum_open(page)
    page.click('#v-people [data-scopen="scTask"]'); page.wait_for_selector("#scopen")
    owners = page.eval_on_selector_all("#scow option", "o => o.map(x => x.value)")
    assert "Sumit" in owners
    page.select_option("#scow", "Sumit")
    page.evaluate("() => { pplWho = 'Nikita'; renderPeople(); }")      # same as choosing Nikita in the Person drop-down
    if not page.locator("#scopen").count(): return                      # the panel closed: nothing hidden
    shown = page.eval_on_selector("#scow", "s => s.value")
    n_rows = page.locator("#scbody tr").count(); n_btn = int(re.match(r"\d+", page.inner_text("#v-people .stbtn.on")).group())
    assert shown == page.evaluate("scF.scow"), f"the drop-down shows {shown!r} but the list is filtered by {page.evaluate('scF.scow')!r}"
    assert n_rows == n_btn or shown != "All", (n_rows, n_btn)


def test_scrum_status_filter_is_cleared_when_the_sprint_changes(page):
    """a status chosen in one sprint must not silently filter the next sprint's list"""
    scrum_open(page)
    page.click('#v-people [data-scopen="scTask"]'); page.wait_for_selector("#scopen")
    page.evaluate("() => { scF.scst = 'A status that only Sprint 24 has'; }")
    page.evaluate("() => { selOne = 'S23'; show(); }")
    if not page.locator("#scopen").count(): return
    shown = page.eval_on_selector("#scst", "s => s.value")
    assert shown == page.evaluate("scF.scst"), f"the drop-down shows {shown!r} but the list is filtered by {page.evaluate('scF.scst')!r}"


# ---------------------------------------------------------------- Technical documents, Story points, Time logging

def cov_page(pg, stories, epics, tab):
    sp = pg.evaluate("selOne")
    pg.evaluate("c => { COV = c; covSt.q = ''; covSt.who = 'Everyone'; covSt.f = { docs: 'All', pts: 'All', tlog: 'All' }; }", {"asOf": "x", "bands": [], "sprints": {sp: {"stories": stories, "epics": epics}}})
    pg.evaluate("t => { tab = t; show(); }", tab)


def st(k, **o):
    r = {"k": k, "t": "Story " + k, "ty": "Story", "ep": "PROD-9001", "a": "Nikita", "s": "Backlog", "own": 0, "nt": 2, "est": 10.0, "logged": 4.0, "has_estimate": True, "has_tasks": True,
         "points": 3, "points_from_hours": 3, "gap": "none", "time_logged_zero": False, "doc": "exists", "doc_where": ["attachment"], "doc_names": []}
    r.update(o); return r


def ep(k, **o):
    r = {"k": k, "t": "Epic " + k, "ty": "Epic", "a": "Nikita", "s": "Backlog", "stories": 1, "nt": 2, "est": 10.0, "logged": 4.0, "has_estimate": True, "has_tasks": True, "points": 3,
         "points_from_hours": None, "gap": "none", "stories_zero_logged": 0, "time_logged_zero": False, "doc": "exists", "doc_where": [], "doc_names": []}
    r.update(o); return r


def table_rows(pg, level):
    return pg.evaluate("""l => { const s = [...document.querySelectorAll('#covbody .cvsec')].find(x => x.querySelector('h3').innerText.startsWith(l)); return s ? [...s.querySelectorAll('tbody tr')].map(r => r.dataset.covi) : []; }""", level)


def tile_vals(pg):
    return pg.evaluate("Object.fromEntries([...document.querySelectorAll('#covtiles .cvtile')].map(t => [t.querySelector('.fl').textContent.replace(/i$/, '').trim(), t.querySelector('b').textContent.trim()]))")


def test_story_points_need_attention_tile_counts_what_its_filter_lists(page):
    """the 'Need attention' tile says N; pressing it must list N items. refresh.py writes gap 'no_estimate' on an epic with no estimate,
    so the filter (gap != none) lists that epic as well while the tile counts user stories only"""
    stories = [st("PROD-1", gap="points_differ", points=5, points_from_hours=3), st("PROD-2"), st("PROD-3", ep="PROD-9002", est=0, has_estimate=False, points=None, points_from_hours=None, gap="no_estimate")]
    epics = [ep("PROD-9001"), ep("PROD-9002", est=0, has_estimate=False, gap="no_estimate", points=None)]
    cov_page(page, stories, epics, "pts")
    n = int(tile_vals(page)["Need attention"])
    page.click('#covtiles [data-covf="attn"]')
    listed = table_rows(page, "Epics") + table_rows(page, "User stories")
    assert n == len(listed), f"tile says {n}, the list holds {listed}"


def test_time_logging_tile_for_stories_does_not_also_switch_on_the_epic_tile(page):
    """two tiles (stories with no time logged, epics with no time logged) share one filter: pressing one lights both and lists both levels"""
    stories = [st("PROD-1", logged=0, time_logged_zero=True), st("PROD-2")]
    epics = [ep("PROD-9001", logged=0, time_logged_zero=True)]
    cov_page(page, stories, epics, "tlog")
    page.locator('#covtiles .cvtile', has_text="Stories with no time logged").click()
    on = page.eval_on_selector_all("#covtiles .cvtile.on", "t => t.map(x => x.querySelector('.fl').textContent.replace(/i$/, '').trim())")
    assert on == ["Stories with no time logged"], on


def test_coverage_tiles_follow_the_search(page):
    """the tiles are drawn again on every key press, but they count the whole sprint: with a search, the Missing tile says 2 and the list shows 1"""
    stories = [st("PROD-1", doc="missing", t="Alpha login"), st("PROD-2", doc="missing", t="Beta export")]
    cov_page(page, stories, [ep("PROD-9001")], "docs")
    page.fill("#cvq", "alpha")
    n = int(tile_vals(page)["No document"]); page.click('#covtiles [data-covf="missing"]')
    listed = table_rows(page, "Epics") + table_rows(page, "User stories")
    assert n == len(listed), f"Missing tile {n}, list {listed}"


def test_coverage_doc_or_gap_named_like_a_builtin_prints_no_javascript(page):
    stories = [st("PROD-1", doc="constructor", gap="toString"), st("PROD-2", doc="__proto__", gap="valueOf")]
    for t in ("docs", "pts"):
        cov_page(page, stories, [ep("PROD-9001", doc="hasOwnProperty")], t)
        txt = visible(page, "#v-" + t); assert not BAD_TEXT.search(txt), (t, txt[:500])
        chips = page.eval_on_selector_all(f"#v-{t} #covbody .cvc", "c => c.map(x => x.textContent.trim())")
        assert all(chips), f"{t}: empty status chips {chips}"
    assert not page.errors, page.errors


def test_coverage_numbers_given_as_text_are_added_not_glued(page):
    """'4' and '6' hours logged add up to 10 h, never '046 h'"""
    stories = [st("PROD-1", logged="4", est="10"), st("PROD-2", logged="6", est="10")]
    cov_page(page, stories, [ep("PROD-9001")], "tlog")
    v = tile_vals(page)
    assert v["Logged"] == "10 h" and v["Original estimate"] == "20 h", v


def test_coverage_page_survives_a_sprint_without_epics_list(page):
    sp = page.evaluate("selOne")
    page.evaluate("c => { COV = c; }", {"asOf": "x", "sprints": {sp: {"stories": [st("PROD-1")]}}})
    for t in ("docs", "pts", "tlog"):
        try: page.evaluate("t => { tab = t; show(); }", t)
        except Exception as e: page.errors.append(str(e))
    assert not page.errors, page.errors


def test_coverage_search_with_regex_characters(page):
    stories = [st("PROD-1", t="Fix (login) [beta] a\\b *star* +plus? ^caret$ |pipe| {x}")]
    cov_page(page, stories, [ep("PROD-9001")], "docs")
    for q in ("(", "[", "\\", "*", "+", "?", "(login)", "[beta]", "a\\b", "{x}", "|pipe|", ".*"):
        page.fill("#cvq", q)
        assert not page.errors, (q, page.errors)
        got = table_rows(page, "User stories")
        assert got == (["PROD-1"] if q != ".*" else []), (q, got)


# ---------------------------------------------------------------- hostile data files loaded the way the page loads them (fetch of data/*.json)
TABS = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]


def pristine(mock, name):
    return json.loads((mock.pristine / name).read_text()) if hasattr(mock, "pristine") else json.loads((mock.site / "data" / name).read_text())


def load_with(ctx_factory, mock, files, tz=None):
    """the page with some data files replaced; every tab and both Burndown views drawn; returns (page, problems)"""
    pg = ctx_factory(tz=tz)
    for name, body in files.items():
        pg.route(f"**/data/{name}*", (lambda b: lambda r: r.fulfill(status=200, body=b if isinstance(b, str) else json.dumps(b), content_type="application/json"))(body))
    pg.route("**/api/**", lambda r: r.abort())
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card, #v-map .empty, #loaderr:not([hidden])", state="attached")      # 24 Dec 2026: before the data arrives the page shows a loading card, not an empty Map
    probs = []
    for sp in pg.evaluate("SP.map(s => s.id)"):
        for t in TABS:
            for view in (["overall", "person"] if t == "bd" else [None]):
                try: pg.evaluate("([s, t, v]) => { selOne = s; tab = t; if (v) bdView = v; show(); }", [sp, t, view])
                except Exception as e: probs.append(f"{sp}/{t}/{view}: {str(e)[:200]}"); continue
                txt = pg.inner_text(f"#v-{t}")
                m = BAD_TEXT.search(txt)
                if m: probs.append(f"{sp}/{t}/{view}: prints {m.group(0)!r} near {txt[max(0, m.start() - 60):m.end() + 30]!r}")
    errs = [e for e in pg.errors if "ERR_FAILED" not in e]
    return pg, probs + [f"script error: {e[:240]}" for e in errs[:4]]


def test_fixture_data_draws_cleanly_on_every_tab(ctx_factory, mock):
    """the control: the fixture as it is"""
    _, probs = load_with(ctx_factory, mock, {})
    assert not probs, probs[:6]


def mutate_bd(mock, fn):
    bd = json.loads((mock.site / "data" / "burndown.json").read_text()); fn(bd); return {"burndown.json": bd}


BD_MUTATIONS = {
    "estimate as text": lambda bd: bd["S24"]["people"]["Nikita"].update(E="18"),
    "estimate null": lambda bd: bd["S24"]["people"]["Aditi"].update(E=None),
    "a log of null hours": lambda bd: bd["S24"]["people"]["Sumit"]["logs"].update({"2026-11-11": None}),
    "a log of text hours": lambda bd: bd["S24"]["people"]["Sumit"]["logs"].update({"2026-11-11": "8"}),
    "null log and null estimate together": lambda bd: [bd["S24"]["people"]["Sumit"]["logs"].update({"2026-11-11": None}), bd["S24"]["people"]["Aditi"].update(E=None)],
    "null log, text estimate": lambda bd: [bd["S24"]["people"]["Sumit"]["logs"].update({"2026-11-11": None}), bd["S24"]["people"]["Nikita"].update(E="18")],
    "text estimate, null estimate": lambda bd: [bd["S24"]["people"]["Aditi"].update(E=None), bd["S24"]["people"]["Nikita"].update(E="18")],
    "task estimate as text": lambda bd: bd["S24"]["tasks"][0].update(e="8"),
    "one working day": lambda bd: bd["S23"].update(win=["2026-11-06", "2026-11-06"]),
    "window reversed": lambda bd: bd["S22"].update(win=["2026-10-23", "2026-10-12"]),
    "no start or end": lambda bd: [bd["S22"].pop("start"), bd["S22"].pop("end")],
    "people missing": lambda bd: bd["S23"].pop("people"),
    "window on a weekend only": lambda bd: bd["S23"].update(win=["2026-11-07", "2026-11-08"]),
    "leap day and year end": lambda bd: bd.update(S19={"name": "Sprint 19", "win": ["2027-12-27", "2028-01-07"], "start": "2027-12-27", "end": "2028-01-07", "tasks": [], "people": {"Nikita": {"E": 8.0, "logs": {"2027-12-31": 2.0, "2028-01-03": 2.0}}}}),
}


@pytest.mark.parametrize("what", list(BD_MUTATIONS))
def test_burndown_hostile_values(ctx_factory, mock, what):
    """numbers that arrive as text or null, odd windows (a half-written or hand-edited file): no script error, no NaN on any tab"""
    _, probs = load_with(ctx_factory, mock, mutate_bd(mock, BD_MUTATIONS[what])); assert not probs, probs[:4]


def test_burndown_person_named_like_a_builtin(ctx_factory, mock):
    def f(bd):
        p = bd["S24"]["people"]; p["constructor"] = p.pop("Aditi"); p["toString"] = {"E": 4.0, "logs": {"2026-11-11": 1.0}}
        for t in bd["S24"]["tasks"]:
            if t["a"] == "Aditi": t["a"] = "constructor"
    _, probs = load_with(ctx_factory, mock, mutate_bd(mock, f)); assert not probs, probs[:6]


def test_map_person_named_like_a_builtin(ctx_factory, mock):
    m = json.loads((mock.site / "data" / "map.json").read_text())
    for s in m["stories"]:
        for t in s["tasks"]:
            if t["a"] == "Aditi": t["a"] = "constructor"
        if s["a"] == "Aditi": s["a"] = "toString"
    _, probs = load_with(ctx_factory, mock, {"map.json": m}); assert not probs, probs[:6]


def test_backlog_person_named_like_a_builtin(ctx_factory, mock):
    bk = {"asOf": "x", "from": 20, "sprints": {"24": "active"}, "items": [{"k": "PROD-7001", "t": "Story", "ty": "Story", "ep": None, "epT": "", "a": "Nikita", "sp": None, "s": "Backlog", "cr": "2026-11-01", "lab": [],
          "left": 23, "leftOn": "2026-11-06", "now": [], "tasks": [{"k": "PROD-7002", "t": "T", "a": "constructor", "s": "Backlog", "h": 4.0, "l": 0, "r": 4.0}], "nt": 1, "eo": 4.0, "lg": 0, "rem": 4.0}]}
    pg, probs = load_with(ctx_factory, mock, {"backlog.json": bk})
    pg.evaluate("() => { tab = 'backlog'; bkWho = 'constructor'; show(); }")
    t = pg.inner_text("#v-backlog"); m = BAD_TEXT.search(t)
    assert not probs and not m, (probs[:4], m and t[max(0, m.start() - 80):m.end() + 40])


def test_backlog_items_with_missing_lists(ctx_factory, mock):
    """an item with tasks or now missing (null), left given as text: the Backlog page still draws"""
    bk = {"asOf": "x", "from": 20, "sprints": {}, "items": [{"k": "PROD-7001", "t": "Story", "a": "Nikita", "s": "Backlog", "left": "23", "now": None, "tasks": None, "nt": 0, "eo": 2, "rem": 2}]}
    _, probs = load_with(ctx_factory, mock, {"backlog.json": bk}); assert not probs, probs[:6]


def test_meta_and_runs_with_bad_dates(ctx_factory, mock):
    """a runs.json row whose time is not a date (usage() -> asOfIST throws RangeError). Order-sensitive: fails when run on its own (-k meta_and_runs)."""
    meta = json.loads((mock.site / "data" / "meta.json").read_text()); meta["refreshedAt"] = "not a date"
    runs = [{"at": "garbage", "trigger": "schedule", "ok": True}, {"at": None, "trigger": "manual", "ok": False}, "x", None]
    _, probs = load_with(ctx_factory, mock, {"meta.json": meta, "runs.json": runs}); assert not probs, probs[:6]


def test_retrospective_index_with_bad_rows(ctx_factory, mock):
    idx = {"files": [None, "x", {"id": None}, {"name": "<img src=x onerror=window.__x=1>", "sprint": "S25", "at": "nope", "size": "big"}]}
    pg, probs = load_with(ctx_factory, mock, {"retrospectives/index.json": idx})
    assert not probs and not pg.evaluate("window.__x"), probs[:6]


@pytest.mark.parametrize("tz", ["America/Los_Angeles", "Pacific/Kiritimati"])
def test_every_tab_prints_the_same_in_any_time_zone(ctx_factory, mock, tz):
    """dates are IST and the page must never use the browser's own zone: every tab's text is the same in Kolkata and far away"""
    def texts(tzid):
        pg = ctx_factory(tz=tzid); pg.route("**/api/**", lambda r: r.abort()); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
        out = {}
        for sp in pg.evaluate("SP.map(s => s.id)"):
            for t in TABS:
                if t in ("log", "how", "retro"): continue
                pg.evaluate("([s, t]) => { selOne = s; tab = t; bdView = 'person'; show(); }", [sp, t]); out[(sp, t)] = pg.inner_text(f"#v-{t}")
        return out
    a, b = texts("Asia/Kolkata"), texts(tz)
    diff = [k for k in a if a[k] != b[k]]
    assert not diff, [(k, next((x, y) for x, y in zip(a[k].splitlines(), b[k].splitlines()) if x != y)) for k in diff[:4]]
