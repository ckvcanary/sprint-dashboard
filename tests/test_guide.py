"""Guided tour (24 Dec 2026): a start menu of short tours (Getting around, Map and Scrum, Backlog, Capacity and Burndown, Time logging and Leave,
Documents and Retrospectives, System), each with its own progress, plus Tour everything. Finished tours are remembered; leaving returns the user to where they were."""
import pytest

pytestmark = pytest.mark.guard
SECS = ["Getting around", "Map and Scrum", "Backlog", "Capacity and Burndown", "Time logging and Leave", "Documents and Retrospectives", "System"]


def start(page):
    page.wait_for_function("D.stories.length > 0"); page.click("#guidebtn"); page.wait_for_selector("#gd #gdp .gdsecs")


def step(page): return page.locator("#gdp .gdn").text_content().replace("\n", " ")


def counts(page): return page.evaluate("Object.fromEntries(GSEC.map(s => [s[0], gSteps(s[0]).length]))")


def test_guide_opens_a_menu_of_short_tours(page):
    assert page.locator("#guidebtn").inner_text() == "Guide"; start(page)
    assert page.locator("#gdp h4").inner_text() == "What would you like to see?"
    names = [t.split("\n")[0] for t in page.locator("#gdp .gdsec .gdst b").all_inner_texts()]; assert names == SECS
    n = counts(page); assert all(2 <= v <= 7 for v in n.values()), n
    assert sum(n.values()) == page.evaluate("GUIDE.length"), "every step belongs to exactly one tour"
    assert page.locator("#gdp [data-gd=all]").inner_text() == "Tour everything" and page.locator("#gdp [data-gd=leave]").is_visible()


@pytest.mark.parametrize("sec", ["nav", "work", "bk", "prog", "time", "docs", "sys"])
def test_each_tour_has_its_own_progress_highlights_and_returns_to_the_menu(page, sec):
    start(page); n = counts(page)[sec]; page.click(f'[data-gdsec="{sec}"]')
    for i in range(n):
        page.wait_for_timeout(160); assert f"Step {i + 1} of {n}" in step(page), (sec, i, step(page))
        card = page.locator("#gdp").bounding_box(); assert card["x"] >= 0 and card["y"] >= 0 and card["x"] + card["width"] <= 1440 and card["y"] + card["height"] <= 900, (sec, i, card)
        h = page.locator("#gdh").bounding_box(); assert h["width"] > 20 and h["height"] > 20, (sec, i, h)
        assert len(page.locator("#gdp p").inner_text()) <= 140, "one or two short lines per step"
        assert page.locator("#gdp .gdd i").count() == n
        page.click("#gdp [data-gd=next]")
    page.wait_for_selector("#gdp .gdsecs"); assert page.locator("#gdp .gdsec .gdsn svg").count() == 0, "no tick marks: a tour can always be taken again"
    assert page.evaluate("localStorage.getItem('sd_guide_done')") is None; assert not page.errors


def test_tour_everything_walks_every_step_once(page):
    start(page); page.click("#gdp [data-gd=all]"); total = page.evaluate("GUIDE.length"); seen = []
    for i in range(total):
        page.wait_for_timeout(120); assert f"Step {i + 1} of {total}" in step(page); seen.append(page.locator("#gdp h4").inner_text())
        if i < total - 1: page.click("#gdp [data-gd=next]")
    assert len(set(seen)) == total and page.locator("#gdp [data-gd=next]").inner_text() == "Done"
    page.click("#gdp [data-gd=next]"); page.wait_for_selector("#gdp .gdsecs"); assert page.locator("#gdp .gdsec").count() == 7 and page.locator("#gdp .gdsec svg").count() == 0


def test_finished_tours_are_not_ticked_and_can_be_taken_again_after_a_reload(page):
    start(page); page.click('[data-gdsec="bk"]')
    for _ in range(3): page.wait_for_timeout(120); page.click("#gdp [data-gd=next]")
    page.wait_for_selector("#gdp .gdsecs"); page.click("#gdp [data-gd=leave]"); page.reload(); start(page)
    assert page.locator("#gdp .gdsec svg").count() == 0 and page.locator('[data-gdsec="bk"]').count() == 1
    page.click('[data-gdsec="bk"]'); page.wait_for_timeout(150); assert "Step 1 of" in step(page)


def test_back_goes_to_the_earlier_step_and_page(page):
    start(page); page.click('[data-gdsec="work"]'); page.wait_for_timeout(150)
    assert page.locator('[data-tab="map"]').get_attribute("aria-selected") == "true"
    page.click("#gdp [data-gd=next]"); page.wait_for_timeout(150); assert page.locator('[data-tab="people"]').get_attribute("aria-selected") == "true"
    page.click("#gdp [data-gd=back]"); page.wait_for_timeout(150); assert "Step 1 of" in step(page) and page.locator('[data-tab="map"]').get_attribute("aria-selected") == "true"


def test_leaving_returns_to_the_page_the_view_and_the_person(page):
    page.click('[data-tab="bd"]'); page.click('[data-bdview="person"]'); page.wait_for_selector("#tlog"); page.select_option("#bdwho", "Nikita"); start(page)
    page.click('[data-gdsec="time"]')
    for _ in range(4): page.wait_for_timeout(120); page.click("#gdp [data-gd=next]")
    assert page.locator('[data-tab="leave"]').get_attribute("aria-selected") == "true"
    page.click("#gdp [data-gd=leave]"); page.wait_for_timeout(250)
    assert page.locator("#gd").count() == 0 and page.locator('[data-tab="bd"]').get_attribute("aria-selected") == "true" and page.locator('[data-bdview="person"]').get_attribute("aria-selected") == "true"
    assert page.locator("#bdwho").input_value() == "Nikita"


def test_escape_and_arrow_keys(page):
    start(page); page.keyboard.press("ArrowRight"); assert page.locator("#gdp .gdsecs").count() == 1, "arrows do nothing on the menu"
    page.click('[data-gdsec="sys"]'); page.wait_for_timeout(120); page.keyboard.press("ArrowRight"); page.wait_for_timeout(120); assert "Step 2 of" in step(page)
    page.keyboard.press("ArrowLeft"); page.wait_for_timeout(120); assert "Step 1 of" in step(page)
    page.keyboard.press("Escape"); page.wait_for_timeout(150); assert page.locator("#gd").count() == 0 and page.locator('[data-tab="map"]').get_attribute("aria-selected") == "true"


def test_the_page_behind_the_guide_cannot_be_clicked(page):
    start(page); assert page.evaluate("(() => { const e = document.elementFromPoint(300, 60); return !!e.closest('#gd') })()")
    page.click("#gdp [data-gd=leave]")


def test_the_guide_on_a_phone_is_a_sheet_with_big_buttons(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs"); pg.wait_for_function("D.stories.length > 0")
    b = pg.locator("#guidebtn").bounding_box(); assert b["width"] >= 44 and b["height"] >= 44 and b["x"] + b["width"] <= 390
    pg.click("#guidebtn"); pg.wait_for_selector("#gdp .gdsecs")
    c = pg.locator("#gdp").bounding_box(); assert c["x"] >= 0 and c["x"] + c["width"] <= 390 and c["y"] >= 0 and c["y"] + c["height"] <= 844, c
    for s in pg.locator("#gdp .gdsec").all(): assert s.bounding_box()["height"] >= 44
    pg.click('[data-gdsec="prog"]'); n = pg.evaluate("gSteps('prog').length")
    for i in range(n):
        pg.wait_for_timeout(150); c = pg.locator("#gdp").bounding_box(); assert c["x"] >= 0 and c["x"] + c["width"] <= 390 and c["y"] + c["height"] <= 844 and c["y"] >= 0, (i, c)
        for btn in pg.locator("#gdp .btn").all():
            if btn.is_visible(): assert btn.bounding_box()["height"] >= 36, (i, btn.inner_text())
        assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, i
        if i < n - 1: pg.click("#gdp [data-gd=next]")
    pg.click("#gdp [data-gd=leave]"); pg.wait_for_timeout(200); assert pg.locator("#gd").count() == 0


def test_scrum_steps_show_all_levels_and_leaving_puts_the_view_back(page):
    page.click('[data-tab="people"]'); page.wait_for_selector("#pplwho"); page.click('[data-pv="task"]'); start(page); page.click('[data-gdsec="work"]')
    for _ in range(2): page.wait_for_timeout(120); page.click("#gdp [data-gd=next]")
    assert page.locator('[data-pv="tree"]').get_attribute("aria-selected") == "true" and page.locator(".pfold").is_visible()
    page.click("#gdp [data-gd=leave]"); page.wait_for_timeout(250)
    page.click('[data-tab="people"]'); page.wait_for_selector("#pplwho"); assert page.locator('[data-pv="task"]').get_attribute("aria-selected") == "true"
