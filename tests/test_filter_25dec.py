"""The single Filter button on Technical documents, Story points and Time logging (25 Dec 2026). Cases come from the review agent that attacked the plan."""
import pytest
from test_coverage_views import cov, go, rows, tiles   # noqa: F401  (the fixture and helpers of the coverage tests)


def badge(pg): return pg.evaluate("(() => { const b = document.querySelector('#cvfb .cvfn'); return b && !b.hidden ? +b.textContent : 0; })()")
def chips(pg): return pg.evaluate("[...document.querySelectorAll('#cvchips .cvchip')].map(c => c.innerText.replace(/\\s+/g, ' ').trim())")
def opened(pg): return pg.evaluate("!document.getElementById('cvpop').hidden")
def uid(pg, sel): return pg.evaluate("s => document.querySelector(s) && document.querySelector(s).id", sel)


def test_one_button_replaces_the_four_selects_and_opens_a_dialog(cov):
    go(cov, "docs")
    assert cov.locator("#cvfb").count() == 1 and not opened(cov) and cov.locator("#cvfb").get_attribute("aria-haspopup") == "dialog" and cov.locator("#cvfb").get_attribute("aria-expanded") == "false"
    assert cov.evaluate("['cvwho','cvlvl','cvst','cvf','cvform'].every(i => { const e = document.getElementById(i); return e && !e.offsetParent; })"), "the selects live inside the closed dialog"
    cov.click("#cvfb"); assert opened(cov) and cov.locator("#cvpop").get_attribute("role") == "dialog" and cov.locator("#cvpop").get_attribute("aria-label") == "Filters" and cov.locator("#cvfb").get_attribute("aria-expanded") == "true"


def test_the_filter_button_has_the_same_height_as_the_search_box(cov):
    go(cov, "docs"); h = cov.evaluate("[document.querySelector('#cvq').getBoundingClientRect().height, document.querySelector('#cvfb').getBoundingClientRect().height]"); assert abs(h[0] - h[1]) < 1.5, h


def test_the_popover_stays_open_and_keeps_focus_across_changes(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvwho", "Aditi"); assert opened(cov)
    cov.focus("#cvst"); cov.select_option("#cvst", "Backlog"); assert opened(cov) and uid(cov, ":focus") == "cvst", "focus stays on the control that was changed"
    assert [r[0] for r in rows(cov, "User stories")] == ["PROD-8101", "PROD-8102"]


def test_badge_counts_only_non_default_filters_and_chips_name_them(cov):
    go(cov, "docs"); assert badge(cov) == 0 and chips(cov) == []
    cov.click("#cvfb"); cov.select_option("#cvwho", "Aditi"); cov.select_option("#cvf", "missing"); assert badge(cov) == 2
    assert any(c.startswith("Person: Aditi") for c in chips(cov)) and any(c.startswith("Document: No document") for c in chips(cov)), chips(cov)
    cov.click('#cvchips [data-cvx="who"]'); assert badge(cov) == 1 and cov.evaluate("document.getElementById('cvwho').value") == "Everyone"
    cov.click("#cvpop [data-cvclear]"); assert badge(cov) == 0 and chips(cov) == [] and len(rows(cov, "User stories")) == 4


def test_a_person_filter_follows_across_pages_and_a_page_filter_does_not(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvwho", "Aditi"); cov.select_option("#cvf", "missing"); assert badge(cov) == 2
    go(cov, "pts"); assert badge(cov) == 1 and any(c.startswith("Person: Aditi") for c in chips(cov)), chips(cov)


def test_the_form_filter_exists_on_documents_only_and_matches_where_the_document_was_found(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvform", "attachment")
    assert [r[0] for r in rows(cov, "User stories")] == [cov.keys[0], cov.keys[1]] or [r[0] for r in rows(cov, "User stories")] == [cov.keys[0]], rows(cov, "User stories")
    assert all("PROD-8102" != r[0] for r in rows(cov, "User stories")), "a story whose document is a description link is not an attachment"
    cov.select_option("#cvform", "description"); assert [r[0] for r in rows(cov, "User stories")] == ["PROD-8102"]
    cov.select_option("#cvform", "All")
    go(cov, "pts"); assert cov.locator("#cvform").count() == 0 and badge(cov) == 0


def test_a_story_with_no_where_list_does_not_break_the_form_filter(cov):
    cov.evaluate("COV.sprints[selOne].stories[0].doc_where = null"); go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvform", "remote"); assert not cov.evaluate("window.__err || false")


def test_an_impossible_combination_says_so_and_clearing_restores_the_list(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvwho", "Aditi"); cov.select_option("#cvf", "exists")
    assert "No items match" in cov.inner_text("#covbody") and sum(int(x[1]) for x in tiles(cov)) > 0, "the tiles still count the whole pool"
    cov.click("#cvdone"); cov.click("#covbody [data-cvclear]"); assert len(rows(cov, "User stories")) == 4 and "No items match" not in cov.inner_text("#covbody")


def test_escape_closes_only_the_filter_and_returns_focus(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.focus("#cvwho"); cov.keyboard.press("Escape")
    assert not opened(cov) and uid(cov, ":focus") == "cvfb" and cov.locator("#cvfb").get_attribute("aria-expanded") == "false"


def test_a_click_outside_a_page_switch_and_a_ticket_open_each_close_it(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.click("#v-docs .pgtitle"); assert not opened(cov)
    cov.click("#cvfb"); go(cov, "pts"); assert not opened(cov)
    go(cov, "docs"); cov.click("#cvfb"); cov.click("#covbody tbody tr >> nth=0"); assert not opened(cov)


def test_a_saved_person_not_in_the_sprint_resets_without_a_ghost_chip(cov):
    cov.evaluate("covSt.who = 'Rushikesh'; covSt.lvl = 't'"); go(cov, "docs")
    assert cov.evaluate("covSt.who") == "Everyone" and badge(cov) == 0 and chips(cov) == []


def test_typing_in_search_does_not_rebuild_the_bar_or_close_the_popover(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.focus("#cvq"); assert not opened(cov)      # 28 Dec 2026 (QA7): a popover closes when keyboard focus leaves it, so moving into the search closes it
    bar = cov.evaluate("(() => { window.__bar = document.querySelector('.cvbar'); return 1; })()"); cov.fill("#cvq", "epic")
    assert cov.evaluate("document.activeElement.id") == "cvq" and cov.evaluate("document.querySelector('.cvbar') === window.__bar"), "typing keeps focus and never rebuilds the bar"
    cov.click("#cvfb"); assert opened(cov); cov.keyboard.type("x"); cov.focus("#cvfb"); assert opened(cov)      # typing while the Filter is open and focus inside it keeps it open


def test_the_popover_sits_inside_the_screen_above_sticky_headers(cov):
    go(cov, "docs"); cov.click("#cvfb"); box = cov.evaluate("(() => { const r = document.getElementById('cvpop').getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom, vw: innerWidth, vh: innerHeight, top: document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#cvpop') !== null }; })()")
    assert box["l"] >= 0 and box["r"] <= box["vw"] and box["top"], box


def test_phone_sheet_is_above_the_tab_bar_with_big_targets(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_function("D.stories.length > 0")
    from test_coverage_views import cov_for
    c, keys = cov_for(pg); pg.evaluate("c => { COV = c; }", c); pg.evaluate("() => { tab = 'docs'; show(); }"); pg.wait_for_selector("#v-docs .cvt"); pg.tap("#cvfb"); pg.wait_for_timeout(250)
    g = pg.evaluate("(() => { const p = document.getElementById('cvpop').getBoundingClientRect(), t = document.getElementById('tabs').getBoundingClientRect(); return { pb: p.bottom, tt: t.top, ph: p.height, vh: innerHeight, small: [...document.querySelectorAll('#cvpop select:not(.lbsel), #cvpop button')].filter(x => x.getBoundingClientRect().height < 43.5).length, fb: document.getElementById('cvfb').getBoundingClientRect().height }; })()")
    assert g["pb"] <= g["tt"] + 1 and g["ph"] <= g["vh"] * .75 and g["small"] == 0 and g["fb"] >= 43.5, g
