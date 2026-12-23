"""QA gate, end-to-end flows: what a real person does from start to finish, on the test data of conftest.py (no Jira, no live site).
Each flow checks the screens it passes through, that every printed sum in an opened math panel adds up, and that nothing errors or scrolls sideways."""
import json, re
import pytest
import mathmodel as mm
from test_retro import Service
from test_retro_pdf import Relay
from test_burndown import hover_slot, click_slot

NOISE = ("Failed to load resource", "favicon")
BAD = re.compile(r"\bNaN\b|\bundefined\b|\bInfinity\b|\[object Object\]")


def errs(pg): return [e for e in pg.errors if not any(n in e for n in NOISE)]
def no_side_scroll(pg): return pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
def panels(pg): return pg.locator("section:not([hidden]) tr.mathrow")


def sums_add_up(pg):
    """every line with an equals sign inside the open math panels, checked with the numbers exactly as printed"""
    lines = pg.evaluate("[...document.querySelectorAll('section:not([hidden]) tr.mathrow *')].filter(e => e.children.length === 0).map(e => e.textContent.trim()).filter(t => t.includes('='))")
    names = pg.evaluate("[...new Set((D.stories || []).flatMap(s => [s.a, ...(s.tasks || []).map(t => t.a)]).filter(Boolean))]")
    return [m for m in (mm.check_arithmetic(l, names) for l in lines) if m]


def test_flow_pm_on_a_phone_checks_a_person_opens_the_math_switches_sprint_and_generates_a_retrospective(ctx_factory, mock):
    rl, svc = Relay(pdf_after=1), Service()
    pg = ctx_factory(width=390, height=844, touch=True)
    pg.add_init_script("window.RTG_POLL_MS = 40")
    pg.route("**/api/retro?*", svc.handle); pg.route("**/api/retro-generate*", rl.handle)
    pg.route("**/data/retrospectives/index.json*", rl.idx); pg.route("**/data/retrospectives/*.pdf", rl.pdf)
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    # 1. Burndown, per person, Sumit
    pg.tap('[data-tab="bd"]'); pg.wait_for_selector(".seg"); pg.tap('[data-bdview="person"]'); pg.wait_for_selector("#bdwho")
    pg.select_option("#bdwho", "Sumit"); pg.wait_for_timeout(200)
    assert no_side_scroll(pg)
    # 2. the Math pill on Sumit's card opens his math; every sum adds up as printed
    row = pg.locator("#tplan tbody tr.mrow").filter(has_text="Sumit").first
    row.locator(".mbtn").tap(); pg.wait_for_selector("section:not([hidden]) tr.mathrow")
    assert panels(pg).count() == 1 and "Sumit" in panels(pg).first.inner_text()
    assert "64" in panels(pg).first.inner_text(), "Sprint 24 capacity is a fixed 64 h"
    assert not sums_add_up(pg), sums_add_up(pg)
    assert no_side_scroll(pg)
    # 3. switch to Sprint 23: the page follows, nothing breaks
    pg.tap("#ddbtn"); pg.locator("#ddlist label", has_text="Sprint 23").first.tap(); pg.wait_for_timeout(250)
    assert pg.evaluate("selOne") == "S23"
    assert not BAD.search(pg.inner_text("#v-bd")), "no NaN or undefined after a sprint switch"
    # 4. Retrospectives (under More), generate Sprint 24 so far
    pg.tap('[data-tab="retro"]'); pg.wait_for_selector("#rtgen")
    pg.evaluate("BK = { items: [], sprints: { '21': 'closed', '22': 'closed', '23': 'closed', '24': 'active' } }; rtGSp = ''; renderRetro()")
    pg.select_option("#rtgby", "Chetan"); pg.select_option("#rtgsp", "S24"); pg.locator("#rtgengo").tap()
    assert rl.posts == [{"by": "Chetan", "sprint": "S24"}]
    pg.wait_for_selector("#rtt-S24", timeout=10000)
    assert "Retrospective ready" in pg.locator("#toasts").inner_text()
    assert no_side_scroll(pg) and not errs(pg), errs(pg)[:3]


def test_flow_laptop_walks_every_main_page_and_opens_what_a_pm_opens(page):
    pg = page
    # Map: a story card opens the ticket panel; Escape closes it
    pg.locator("#map .card[data-s]").first.click(); pg.wait_for_selector("#drawer.on"); pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer.on", state="detached")
    # Scrum: a person, every level
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", "Nikita"); pg.click('[data-pv="tree"]')
    assert pg.locator("#v-people").inner_text().strip() and not BAD.search(pg.inner_text("#v-people"))
    # Backlog: a search with no match says so and Escape clears it
    pg.click('[data-tab="backlog"]'); pg.wait_for_selector("#v-backlog")
    if pg.locator("#bkq").count():
        pg.fill("#bkq", "zzzzqq"); pg.wait_for_timeout(400); assert "No backlog stories match" in pg.inner_text("#v-backlog")
        pg.press("#bkq", "Escape"); pg.wait_for_timeout(300); assert pg.input_value("#bkq") == ""
    # Capacity: open a row's math; the sums add up
    pg.click('[data-tab="cap"]'); pg.wait_for_selector("table.capx")
    pg.locator("table.capx tbody tr.mrow").first.locator("td").first.click(); pg.wait_for_selector("section:not([hidden]) tr.mathrow")
    assert not sums_add_up(pg), sums_add_up(pg)
    # Burndown per person: hover a day, click it, full screen and back
    pg.click('[data-tab="bd"]'); pg.wait_for_selector("#v-bd .seg"); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#cw svg")
    assert "Thu 12 Nov" in hover_slot(pg, 3)
    click_slot(pg, 3); pg.wait_for_selector("#dayd", state="visible"); assert "Sprint day 4 of 10" in pg.inner_text("#dayd")
    pg.click("#fsbtn"); pg.wait_for_selector("#lcpanel"); assert pg.locator("#fsbtn").inner_text().strip() == "Exit full screen"
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200); assert pg.locator("#fsbtn").inner_text().strip() == "Full screen"
    # Leave, Pull log, How it works draw cleanly
    for t, sel in (("leave", "#lvcal"), ("log", ".plt"), ("how", ".hw")):
        pg.click(f'[data-tab="{t}"]'); pg.wait_for_selector(sel)
    assert no_side_scroll(pg) and not errs(pg), errs(pg)[:3]


def test_flow_a_teammates_leave_reaches_capacity_scrum_and_burndown_in_one_visit(ctx_factory, mock):
    """leave.json gains 8 h for Sumit on Tue 17 Nov (a Sprint 24 capacity day): Capacity shows (64) - (8) = 56 h, Scrum says 56 h capacity after leave,
    Burndown per person shows the same 56 h capacity; Sumit's original estimate stays the same on every page."""
    pg = ctx_factory()
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": [{"name": "Sumit", "date": "2026-11-17", "hours": 8}]}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.click('[data-tab="cap"]'); pg.wait_for_selector("table.capx")
    cap = pg.evaluate("[...document.querySelectorAll('table.capx tbody tr.mrow')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
    sumit = [r for r in cap if r[0].startswith("Sumit")][0]
    assert "56" in sumit, sumit
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", "Sumit")
    assert "56 h capacity after leave" in pg.inner_text("#v-people .pplstats")
    pg.click('[data-tab="bd"]'); pg.wait_for_selector("#v-bd .seg"); pg.click('[data-bdview="person"]'); pg.wait_for_selector("#tplan")
    plan = pg.evaluate("[...document.querySelectorAll('#tplan tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
    srow = [r for r in plan if r[0].startswith("Sumit")][0]
    assert srow[1].startswith("56"), srow
    est = [r for r in cap if r[0].startswith("Sumit")][0][1]
    assert srow[2].split()[0] == est.split()[0], (srow, est)
    assert not errs(pg), errs(pg)[:3]
