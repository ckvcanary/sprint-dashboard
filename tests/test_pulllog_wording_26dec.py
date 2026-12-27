"""Pull log wording (26 Dec 2026): every run row says WHO started it and WHERE it ran, once each, and never the confusing 'cron-job.org · ran on GitHub'."""
import re
import pytest

pytestmark = pytest.mark.guard

ROWS = [
    {"at": "2026-12-26T05:21:00Z", "trigger": "schedule", "ok": True, "issues": 400, "sprint": "Sprint 26", "by": "Scheduler", "ev": "workflow_dispatch", "src": "cron-job.org", "run": "51953534493"},
    {"at": "2026-12-26T13:21:00Z", "trigger": "schedule", "ok": True, "issues": 400, "sprint": "Sprint 26", "by": "Scheduler", "ev": "schedule", "src": "github-schedule", "run": "51953534494"},
]


def show(page, rows):
    page.click('[data-tab="log"]'); page.wait_for_selector(".sched3")
    page.evaluate("""rows => { const d = spRange(selOne)[0] > SCHED_START ? spRange(selOne)[0] : SCHED_START; RUNS = rows.map(r => Object.assign({}, r, { at: d + r.at.slice(10) })); renderLog(); }""", rows)
    page.wait_for_selector(".plt")


def test_each_run_shows_one_started_by_and_one_ran_on(page):
    show(page, ROWS)
    cells = [c for c in page.locator(".plt tbody td:has(.psrc)").all()]
    assert cells, "the injected runs must show"
    for c in cells:
        t = c.inner_text(); assert len(re.findall(r"Started by", t)) == 1 and len(re.findall(r"Ran on", t)) == 1, t
        assert "ran on GitHub" not in t and "·  ran" not in t


def test_the_vocabulary_functions_are_exact(page):
    page.click('[data-tab="log"]'); page.wait_for_selector(".sched3")
    f = lambda r: page.evaluate("r => [srcOf(r), ranOf(r)]", r)
    assert f(ROWS[0]) == ["cron-job.org timer", "GitHub Actions"]
    early = {"at": "2026-12-26T13:21:00Z", "trigger": "schedule", "ok": True, "ev": "schedule", "src": "github-schedule", "run": "51953534494"}      # 6:51 PM IST: before the 7:15 PM backup window, so it came from the earlier GitHub schedule
    backup = dict(early, at="2026-12-26T06:00:00Z")      # 11:30 AM IST: inside the backup window (11:15 to 2:30 PM or 7:15 to 10:30 PM IST)
    assert f(early) == ["GitHub timer (earlier schedule)", "GitHub Actions"] and f(backup) == ["GitHub backup timer", "GitHub Actions"]
    assert f(dict(early, at="2026-12-26T14:30:00Z")) == ["GitHub backup timer", "GitHub Actions"] and f(dict(early, at="2026-12-26T17:10:00Z")) == ["GitHub timer (earlier schedule)", "GitHub Actions"]      # 8:00 PM IST in, 10:40 PM IST out
    assert f({"trigger": "manual", "src": "catch-up", "run": "51953534495", "ok": True}) == ["cron-job.org catch-up timer", "GitHub Actions"]
    assert f({"trigger": "manual", "ev": "vercel", "src": "button-vercel", "pull": "vp12261435153162d5d0", "req": "bom1::x", "ok": True}) == ["Refresh button", "Vercel"]


def test_legend_states_the_real_behaviour(page):
    """28 Dec 2026: the blurb under the title is gone (minimal copy); the same facts sit in the (i) of the Runs under tile."""
    page.click('[data-tab="log"]'); page.wait_for_selector(".sched3")
    assert page.locator("#v-log .pllegend").count() == 0
    t = page.evaluate("TT.cron.p + ' ' + TT.cron.rows.map(r => r.join(' ')).join(' ')")
    assert "cron-job.org" in t and "10:50 AM and 6:50 PM IST" in t and "11:20 AM and 7:20 PM" in t and "Vercel" in t and "GitHub Actions" in t
    assert "Whichever fires first" not in t      # wrong: cron-job.org is the main timer and always starts a run; GitHub's timer is the backup


def test_no_page_text_says_github_runs_the_slot_timer_at_10_50(page):
    page.click('[data-tab="how"]'); page.wait_for_selector("#v-how")
    t = page.locator("#v-how").inner_text()
    assert not re.search(r"GitHub Actions timer\s*Every day, 10:50", t) and "Retries 30 and 60" not in t
