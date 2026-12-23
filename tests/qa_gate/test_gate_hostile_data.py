"""QA gate, data hostility: each optional data file arrives in a shape the page does not expect (null, a list, text, a number, wrong field types).
Expected (CLAUDE.md: a broken pull must never leave a blank page): the dashboard still opens, every page draws, no script error, and no
NaN, undefined, Infinity or [object Object] is shown to the reader. Realistic odd values inside map.json (no assignee, no estimate, no points,
an unknown status) must also read cleanly."""
import json, re
import pytest

pytestmark = pytest.mark.guard
BAD = re.compile(r"\bNaN\b|\bundefined\b|\bInfinity\b|\[object Object\]")
NOISE = ("Failed to load resource", "favicon")
TABS = ["map", "people", "backlog", "cap", "bd", "leave", "docs", "pts", "tlog", "retro", "log", "how"]
FILES = ["burndown", "runs", "leave", "backlog", "backlog_notes", "board_memory", "story_coverage"]
BODIES = {"null": "null", "list": "[]", "text": '"text"', "number": "42",
          "wrong_fields": json.dumps({"S24": None, "S99": "x", "items": "x", "sprints": 5, "_all": "x", "meta": 3, "discrepancies": "x", "asOf": 7})}


def walk(pg):
    """every page, the Burndown per person view and the Scrum all-levels view; returns problems seen"""
    problems = []
    for t in TABS:
        e = pg.evaluate(f"(() => {{ try {{ tab = '{t}'; show(); return null; }} catch (e) {{ return String(e && e.stack || e).split('\\n').slice(0, 2).join(' '); }} }})()"); pg.wait_for_timeout(120)
        if e: problems.append((t, "script error: " + e)); continue
        if t == "bd":
            e = pg.evaluate("(() => { try { const b = document.querySelector('[data-bdview=\"person\"]'); b && b.click(); return null; } catch (e) { return String(e); } })()"); pg.wait_for_timeout(120)
            if e: problems.append((t, "script error: " + e))
        if t == "people":
            pg.evaluate("document.querySelector('[data-pv=\"tree\"]') && document.querySelector('[data-pv=\"tree\"]').click()"); pg.wait_for_timeout(80)
        txt = pg.evaluate("(() => { const s = [...document.querySelectorAll('main section, section')].find(x => !x.hidden && x.offsetParent !== null); return s ? s.innerText : document.body.innerText; })()")
        m = BAD.search(txt)
        if m: problems.append((t, txt[max(0, m.start() - 60): m.end() + 40]))
    return problems


def errs(pg): return [e for e in pg.errors if not any(n in e for n in NOISE)]


@pytest.mark.parametrize("body", list(BODIES), ids=list(BODIES))
@pytest.mark.parametrize("name", FILES)
def test_an_optional_data_file_in_a_bad_shape_never_breaks_a_page(ctx_factory, mock, name, body):
    pg = ctx_factory()
    pg.route(f"**/data/{name}.json*", lambda r: r.fulfill(status=200, body=BODIES[body], content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("typeof D !== 'undefined' && D && D.stories && D.stories.length > 0")
    assert not pg.locator("#loaderr").is_visible(), "an optional file must not stop the dashboard"
    problems = walk(pg)
    assert not problems, problems
    assert not errs(pg), errs(pg)[:3]


def test_realistic_odd_values_inside_the_map_read_cleanly(ctx_factory, mock):
    """an unassigned story, a story with no points, a task with no estimate, a status no list knows"""
    pg = ctx_factory()
    def odd(route):
        r = route.fetch(); d = r.json()
        for i, s in enumerate(d["stories"]):
            if i == 0: s["a"] = None; s["sp"] = None
            if i == 1: s["s"] = "Waiting for Vendor"
            for t in s.get("tasks", [])[:1]: t["h"] = None; t["a"] = None
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/map.json*", odd)
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("typeof D !== 'undefined' && D && D.stories && D.stories.length > 0")
    problems = walk(pg)
    assert not problems, problems
    assert not errs(pg), errs(pg)[:3]


def test_burndown_people_with_text_and_null_numbers_read_cleanly(ctx_factory, mock):
    """hours given as text or null in burndown.json (a half-written pull) must not print NaN on Burndown or Capacity"""
    pg = ctx_factory()
    def odd(route):
        r = route.fetch(); d = r.json(); ppl = d["S24"].get("people", {})
        for i, (n, p) in enumerate(ppl.items()):
            if i == 0: p["E"] = "18"
            if i == 1: p["logs"] = None; p["burn"] = None
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/burndown.json*", odd)
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("typeof D !== 'undefined' && D && D.stories && D.stories.length > 0")
    problems = walk(pg)
    assert not problems, problems
    assert not errs(pg), errs(pg)[:3]
