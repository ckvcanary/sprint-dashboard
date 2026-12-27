"""Technical documents, Story points and Time logging pages, the grouped menu, the Scrum open-items filter and the Backlog board check."""
import json
import pytest


def cov_for(pg):
    keys = pg.evaluate("D.stories.slice(0, 2).map(s => s.key)"); sp = pg.evaluate("selOne")
    st = lambda k, **o: {"k": k, "t": "Story " + k, "ty": "Story", "ep": "PROD-9001", "a": "Nikita", "s": "Backlog", "own": 0, "nt": 2, "est": 10.0, "logged": 4.0, "has_estimate": True, "has_tasks": True, "points": 3, "points_from_hours": 3,
                         "gap": "none", "time_logged_zero": False, "doc": "exists", "doc_where": ["attachment"], "doc_names": ["a.pdf"]} | o
    stories = [st(keys[0]),
               st(keys[1], a="Sumit", nt=0, own=6.0, est=6.0, logged=0, points=None, points_from_hours=2, gap="no_points", doc="missing", doc_where=[], time_logged_zero=True),
               st("PROD-8101", a="Aditi", nt=0, own=0, est=0, logged=0, has_estimate=False, has_tasks=False, points=None, points_from_hours=None, gap="no_estimate", doc="not_required", doc_where=[]),
               st("PROD-8102", a="Aditi", est=8.0, logged=8.0, points=5, points_from_hours=2, gap="points_differ", doc="via_epic", doc_where=["description link"])]
    epics = [{"k": "PROD-9001", "t": "Epic nine", "ty": "Epic", "a": "Nikita", "s": "Backlog", "stories": 4, "nt": 6, "est": 24.0, "logged": 12.0, "has_estimate": True, "has_tasks": True, "points": None, "points_from_hours": None, "gap": "none",
              "stories_zero_logged": 2, "time_logged_zero": False, "doc": "exists", "doc_where": ["description link"], "doc_names": []},
             {"k": "PROD-9002", "t": "Epic ten", "ty": "Epic", "a": "Aditi", "s": "Backlog", "stories": 0, "nt": 0, "est": 5.0, "logged": 0, "has_estimate": True, "has_tasks": False, "points": None, "points_from_hours": None, "gap": "none",
              "stories_zero_logged": 0, "time_logged_zero": True, "doc": "missing", "doc_where": [], "doc_names": []}]
    return {"asOf": "x", "bands": [], "sprints": {sp: {"stories": stories, "epics": epics}}}, keys


@pytest.fixture
def cov(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    c, keys = cov_for(pg); pg.evaluate("c => { COV = c; }", c); pg.keys = keys; return pg


def go(pg, tab):
    pg.evaluate("t => { tab = t; show(); }", tab); pg.wait_for_selector(f"#v-{tab} .cvt")


def rows(pg, level):
    return pg.evaluate("""l => { const s = [...document.querySelectorAll('#covbody .cvsec')].find(x => x.querySelector('h3').innerText.startsWith(l)); return s ? [...s.querySelectorAll('tbody tr')].map(r => [...r.children].map(c => c.innerText.trim())) : []; }""", level)


def tiles(pg):
    return pg.evaluate("[...document.querySelectorAll('#covtiles .cvtile')].map(t => [t.querySelector('.fl').textContent.replace(/i$/, '').trim(), t.querySelector('b').textContent.trim()])")


def test_documents_counts_every_state_and_filters(cov):
    go(cov, "docs")
    assert [(a.lower(), b) for a, b in tiles(cov)] == [("story has a document", "1"), ("epic has a document", "2"), ("not required", "1"), ("no document", "2")]
    cov.click('#covtiles [data-covf="missing"]'); assert [r[0] for r in rows(cov, "User stories")] == [cov.keys[1]] and [r[0] for r in rows(cov, "Epics")] == ["PROD-9002"]
    cov.click('#covtiles [data-covf="missing"]'); assert len(rows(cov, "User stories")) == 4      # a second press clears the filter
    cov.select_option("#cvf", "exists"); assert sorted(r[0] for r in rows(cov, "User stories")) == sorted([cov.keys[0]])
    cov.select_option("#cvf", "via_epic"); assert sorted(r[0] for r in rows(cov, "User stories")) == ["PROD-8102"]
    cov.select_option("#cvf", "All"); cov.select_option("#cvwho", "Aditi"); assert sorted(r[0] for r in rows(cov, "User stories")) == ["PROD-8101", "PROD-8102"] and [r[0] for r in rows(cov, "Epics")] == ["PROD-9002"]
    cov.select_option("#cvwho", "Everyone"); cov.fill("#cvq", "epic nine"); assert len(rows(cov, "User stories")) == 4 and len(rows(cov, "Epics")) == 1
    cov.fill("#cvq", "zzzz"); assert rows(cov, "User stories") == [] and "No user story matches" in cov.inner_text("#covbody")


def test_a_story_marked_not_required_but_with_a_link_is_shown_as_it_arrives(cov):
    go(cov, "docs"); r = {x[0]: x for x in rows(cov, "User stories")}
    assert r["PROD-8101"][4] == "Not required" and r["PROD-8102"][4] == "Epic has a document" and "In the description" in r["PROD-8102"][5] and r["PROD-8102"][3] == "Backlog"      # sentence case (D30) and r[cov.keys[0]][3] == "Exists"


def test_story_points_checks_each_gap_and_adds_the_epic_up(cov):
    go(cov, "pts"); r = {x[0]: x for x in rows(cov, "User stories")}
    assert r[cov.keys[0]][6] == "OK" and r[cov.keys[1]][6] == "No points" and r["PROD-8101"][6] == "No estimate" and r["PROD-8102"][6] == "Differs from hours"
    assert r["PROD-8101"][3] == "–" and r[cov.keys[1]][3] == "6"      # a story with no sub-tasks shows its own estimate
    e = {x[0]: x for x in rows(cov, "Epics")}; assert e["PROD-9001"][4] == "8" and e["PROD-9001"][5] == "7"      # 3 + 5 in Jira, 3 + 2 from hours (points_from_hours of the four stories: 3 + 2 + none + 2 = 7 is wrong for the epic row only if stories differ)
    assert dict(tiles(cov))["Need attention"] == "3"
    cov.click('#covtiles [data-covf="attn"]'); assert len(rows(cov, "User stories")) == 3


def test_time_logging_names_the_stories_and_epics_with_nothing_logged(cov):
    go(cov, "tlog"); r = {x[0]: x for x in rows(cov, "User stories")}
    assert r[cov.keys[0]][6] == "Partly logged" and r[cov.keys[1]][6] == "No time logged" and r["PROD-8101"][6] == "No estimate" and r["PROD-8102"][6] == "Fully logged"
    t = dict(tiles(cov)); assert t["Stories with no time logged"] == "1" and t["Epics with no time logged"] == "1"
    cov.click('#covtiles [data-covf="none"]'); assert [x[0] for x in rows(cov, "User stories")] == [cov.keys[1]]


def test_a_row_opens_the_ticket_panel_by_click_and_by_keyboard(cov):
    go(cov, "docs"); cov.click(f'#covbody tr[data-covi="{cov.keys[0]}"]'); cov.wait_for_selector("#drawer.open, .drawer.open, #drawer:not([hidden])")
    assert cov.keys[0] in cov.inner_text("body")
    cov.keyboard.press("Escape")


def test_pages_say_so_when_a_sprint_has_no_coverage(cov):
    cov.evaluate("COV = { asOf: 'x', sprints: {} }; tab = 'pts'; show();"); assert "No user stories are recorded" in cov.inner_text("#v-pts")
    cov.evaluate("COV = null; tab = 'docs'; show();"); assert "not in the data yet" in cov.inner_text("#v-docs")


def test_the_menu_is_grouped_and_the_new_pages_are_on_the_phone_more_sheet(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    assert pg.evaluate("[...document.querySelectorAll('#tabs .tabgrp')].map(x => x.textContent.trim())") == ["Work", "Progress", "Documents", "System"]
    assert pg.evaluate("[...document.querySelectorAll('#tabs .tab[data-tab]')].map(x => x.dataset.tab)") == ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]
    ph = ctx_factory(width=390, height=800, touch=True); ph.goto(mock.url + "/index.html"); ph.wait_for_selector("#tabmore", state="attached")
    assert ph.evaluate("[...document.querySelectorAll('#tabs .tabgrp')].every(x => getComputedStyle(x).display === 'none')")
    ph.evaluate("document.querySelector('#tabmore').click()"); assert ph.evaluate("[...document.querySelectorAll('#moresheet [data-mt]')].map(x => x.dataset.mt).includes('docs')")


def test_scrum_open_items_filter_search_and_open_a_row(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click('[data-tab="people"]'); pg.wait_for_selector(".stbtn")
    pg.evaluate("document.querySelector('.stbtn[data-scopen=scAll]').click()"); pg.wait_for_selector("#scbody tr.scrow")
    n = pg.locator("#scbody tr.scrow").count(); assert n > 0 and pg.inner_text("#scoh").endswith(str(n))
    pg.fill("#scq", "zzzzqq"); assert pg.locator("#scbody tr.scrow").count() == 0 and pg.is_visible("#scnone")
    pg.fill("#scq", ""); assert pg.locator("#scbody tr.scrow").count() == n and not pg.is_visible("#scnone")
    opts = pg.evaluate("[...document.querySelectorAll('#scty option')].map(o => o.value)"); assert opts[0] == "All" and len(opts) > 1
    pg.select_option("#scty", opts[1]); assert 0 < pg.locator("#scbody tr.scrow").count() <= n and pg.inner_text("#scoh").startswith("Open items ·")
    first = pg.locator("#scbody tr.scrow").first; key = first.get_attribute("data-scoi"); first.hover(); first.click(); pg.wait_for_function("k => document.body.innerText.includes(k)", arg=key)


def test_backlog_board_check_states_what_this_pull_read_and_compares_nothing(ctx_factory, mock):
    """25 Dec 2026 (Chetan): no comparison with an earlier pull. The strip says what the latest read of Jira's change log found."""
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    bk = {"asOf": "2026-12-25T08:25:00Z", "from": 20, "sprints": {"26": "active"}, "items": [{"k": "PROD-1", "t": "S", "ty": "Story", "ep": None, "epT": "", "a": "Nikita", "sp": None, "s": "Backlog", "cr": "2026-12-20", "lab": [], "left": 26, "leftOn": "2026-12-20", "now": [], "nt": 2, "eo": 4, "lg": 0, "rem": 4,
          "tasks": [{"k": "PROD-2", "t": "T", "a": "Nikita", "s": "Backlog", "h": 2, "l": 0, "r": 2, "mv": {"from": "PROD-9", "on": "2026-12-20"}}, {"k": "PROD-3", "t": "T2", "a": "Nikita", "s": "Backlog", "h": 2, "l": 0, "r": 2}]}]}
    pg.evaluate("b => { BK = b; tab = 'backlog'; show(); }", bk)
    t = pg.text_content("#bchk"); assert "left a sprint unfinished" in t and "1 task was moved in from another story" in t and "Updated" in t and "difference" not in t.lower() and "remembered" not in t.lower(), t
    pg.evaluate("document.querySelector('[data-bko=\"PROD-1\"]').click()"); assert "Moved here from PROD-9 on Sun 20 Dec" in pg.inner_text("#v-backlog")


def test_only_tiles_that_filter_the_list_have_a_hover_effect(cov):
    """26 Dec 2026 (Chetan): a plain total is a quiet card; only a tile that filters the list below is a button that reacts to the pointer."""
    for tab in ("pts", "docs", "tlog"):
        go(cov, tab); seen = {"static": 0, "button": 0}
        for el in cov.query_selector_all("#covtiles .cvtile"):
            el.hover(); cov.wait_for_timeout(220)
            static = "static" in (el.get_attribute("class") or "")
            tag, border, tr, cur = el.evaluate("e => { const s = getComputedStyle(e); return [e.tagName, s.borderLeftColor, s.transform, s.cursor]; }")
            rest = el.evaluate("e => { e.blur(); return getComputedStyle(e).borderLeftColor; }")
            if static: assert tag == "DIV" and tr in ("none", "matrix(1, 0, 0, 1, 0, 0)") and cur == "default" and border == rest, (tab, tag, tr, cur)
            else: assert tag == "DIV" and el.get_attribute("role") == "button" and cur == "pointer", (tab, tag, cur)
            seen["static" if static else "button"] += 1
        assert seen["static"] + seen["button"] == 4, (tab, seen)
        assert (seen["button"] == 0) == (tab == "none"), seen


def test_time_logging_shows_the_day_grid_first_then_the_search_and_filter_that_control_the_lists(cov):
    """26 Dec 2026 (Chetan): the grid is not filtered by the search or the Filter button, so it sits above them; the controls sit directly above the lists they act on."""
    go(cov, "tlog"); cov.wait_for_selector("#dgrid2")
    y = cov.evaluate("() => { const t = s => document.querySelector(s).getBoundingClientRect().top; return { grid: t('#dgrid2'), tiles: t('#covtiles'), search: t('#cvq'), body: t('#covbody') }; }")
    assert y["grid"] < y["tiles"] < y["search"] < y["body"], y
