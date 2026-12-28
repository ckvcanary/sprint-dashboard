"""Rules sweep of 23 Dec 2026 (state/rules-sweep-20261223.md, R1 to R13) plus the first-closed done date: one small check per fix"""
import importlib.util, json, pathlib, re
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "template.html").read_text()
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
spec2 = importlib.util.spec_from_file_location("retro_pdf", ROOT / "scripts" / "retro_pdf.py"); P = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(P)


def tips(page):
    return page.evaluate("() => Object.fromEntries(Object.keys(TT).map(k => [k, ttHtml(TT[k])]))")


# ---------- done date: the first time the ticket reached a closed status
def issue(kind, status, sub, hist):
    f = {"issuetype": {"name": kind, "subtask": sub}, "status": {"name": status}, "updated": "2026-12-17T12:00:00.000+0530", "statuscategorychangedate": "2026-12-17T12:00:00.000+0530"}
    return {"fields": f, "changelog": {"histories": [{"created": w, "items": [{"field": "status", "toString": s}]} for w, s in hist]}}


def test_done_date_is_the_first_closed_date_when_the_ticket_is_closed_now():
    h = [("2026-12-01T10:00:00.000+0530", "In Progress"), ("2026-12-10T15:00:00.000+0530", "Done"), ("2026-12-17T11:00:00.000+0530", "Backlog"),
         ("2026-12-17T11:05:00.000+0530", "In Documentation"), ("2026-12-17T11:10:00.000+0530", "DEPLOYED TO TEST")]
    assert R.done_date(R.fix_status(issue("Story sub-task", "DEPLOYED TO TEST", True, h))) == "2026-12-10"


def test_done_date_never_closed_before_is_the_last_closing_date():
    h = [("2026-12-01T10:00:00.000+0530", "In Progress"), ("2026-12-17T11:10:00.000+0530", "Deployed to Test")]
    assert R.done_date(issue("Sub-task", "Deployed to Test", True, h)) == "2026-12-17"


def test_done_date_is_none_while_open_even_after_an_earlier_close():
    h = [("2026-12-10T15:00:00.000+0530", "Done"), ("2026-12-17T11:00:00.000+0530", "In Progress")]
    assert R.done_date(issue("Sub-task", "In Progress", True, h)) is None


def test_done_date_first_close_uses_the_closed_list_of_the_type():
    h = [("2026-12-09T10:00:00.000+0530", "Technical Review"), ("2026-12-10T10:00:00.000+0530", "Fixed"), ("2026-12-17T10:00:00.000+0530", "Deployed to UAT")]
    assert R.done_date(issue("Story", "Deployed to UAT", False, h)) == "2026-12-17", "Fixed does not close a user story"
    assert R.done_date(issue("Bug sub-task", "Deployed to UAT", True, h)) == "2026-12-10"


# ---------- R6: the ended-sprint note only for sprints Jira no longer lists as active
def test_r6_note_only_for_ended_sprints():
    src = (ROOT / "scripts" / "refresh.py").read_text()
    assert 'and sid not in ACTIVE: bd[sk]["note"] = "This sprint has ended.' in src and "Shows only work still attached" not in src


# ---------- R7: a story closed since the sprint ended is not said to move to the backlog
def test_r7_reason_for_a_story_closed_after_the_end():
    M = {"notes": {}, "sprint": "S25", "n": 25, "so_far": False, "titles": {}}
    s = {"key": "PROD-1", "n": 7, "c": 0, "s": "Deployed to Test"}
    assert P.reason(M, s).endswith("the story reached Deployed to Test after the sprint ended.") and "backlog" not in P.reason(M, s)
    s2 = {"key": "PROD-2", "n": 3, "c": 1, "s": "In Progress", "moved": True, "now": ["S26"], "leftOn": "2026-12-16"}
    assert P.reason(M, s2).endswith("they continue in Sprint 26.")
    s3 = {"key": "PROD-3", "n": 1, "c": 0, "s": "Backlog"}
    assert P.reason(M, s3).endswith("it is moving to the backlog.")


# ---------- R8: backlog reasons say moved and write the key first
def test_r8_backlog_notes_wording():
    t = (ROOT / "data" / "backlog_notes.json").read_text(); json.loads(t)
    assert "carried over" not in t.lower() and "Care Advantage" not in t and t.count("PROD-3981 (CADC)") == 4      # the client is CADC, never Care Advantage (24 Dec 2026, D27)


# ---------- R13: no ellipsis anywhere in the page source
def test_r13_no_ellipsis_in_page_text():
    assert SRC.count("…") == 1 and "v.slice(0, 31999) + '…'" in SRC, "the only ellipsis is the Excel cell clamp (a cell over 32,000 characters), never page text"      # 28 Dec: Excel export
    for w in ("'Saving'", "Deleting this file<", '"empty">Loading<'): assert w in SRC, w      # 28 Dec: the leave form (wave 2) says only Saving; 'Confirming the saved leave' is gone


# ---------- page checks
def test_r1_late_logs_box_says_they_count(page):
    t = tips(page)["late"]; assert "also after Jira closes the sprint" in t and "count in that later sprint" in t and "sprint is closed in Jira, so" not in t


def test_r2_r3_how_page_shows_generated_retrospectives_and_limits(page):
    page.click('[data-tab="how"]'); page.wait_for_selector("#hwfiles")      # 26 Dec 2026: the simple page again; the retrospective path is one short flow
    f = page.locator("#hwfiles").inner_text(); assert "A PDF is added or generated" in f and "Vercel Blob store" in f
    page.click("summary:has-text('Accounts and renewal')"); assert "Generated retrospectives" in page.locator(".hw").inner_text()
    page.click("summary:has-text('Refresh limits')"); x = page.locator(".hw").inner_text()
    for w in ("5 MB each, 60 adds and deletes a day", "10 a day, 20 deletes a day", "40 a day per person", "Only code changes and generated retrospectives, 100 a day", "2 per pull, 1 per leave save"): assert w in x, w


def test_r4_budget_box_and_guide_name_the_shared_budget(page):
    t = tips(page)["budget"]; assert "Up to 100 pulls in 24 hours" in t and "2,000 writes a month" in t and "same budget" not in t      # 24 Dec 2026: pulls no longer publish the site
    g = page.evaluate("GUIDE.find(s => s.sel === '#rfbtn').x"); assert "up to 95 times a day" in g and "about 30 seconds" in g and len(g) <= 140


def test_r5_capacity_legend_and_boxes_say_planning_is_not_capacity(page):
    page.click('[data-tab="cap"]'); page.wait_for_selector(".keytop")
    k = page.evaluate("() => TT.capleg.rows.map(r => r[2]).join(' | ')"); assert "Planning days are not capacity" in k and re.search(r"(\d+ capacity days\) × \(8 h a day\) − \(leave\) = capacity|\d+ h, fixed for Sprint 24 and earlier)", k), k      # 28 Dec: the legend is a short label, the formula sits under its (i)
    t = tips(page)
    for key in ("capcol", "leave", "left", "cxCP", "scEst"): assert "Sprint Planning days are not capacity. They are pure planning time." in t[key], key


def test_r9_guide_has_the_generate_step_and_the_sprint_list(page):
    g = page.evaluate("GUIDE.map(s => [s.sel || '', s.t, s.x])")
    assert any(s == "#rtgen" and t == "Retrospectives: generate a PDF" for s, t, _ in g)
    x = next(x for s, _, x in g if s == "#fsprint"); assert "Time logging, Technical documents and Story points" in x and len(x) <= 140
    assert all(len(x) <= 140 for _, _, x in g)


def test_r10_timeline_starts_with_sprint_planning(page):
    t = tips(page)["timeline"]; assert "Day 1 (Sprint Planning from Sprint 25" in t and "The next working day belongs to the next sprint." in t and "Monday" not in t


def test_r11_retrospective_sprint_list_starts_at_sprint_20(page):
    ids = page.evaluate("rtSprints()"); assert ids and all(int(i[1:]) >= 20 for i in ids), ids


def test_r12_examples_use_nine_capacity_days_and_the_100_percent_bar(page):
    t = tips(page)
    assert "(54 h) / (9) = 6 h" in t["dgrid"] and "8.5 = 9 − 0.5" in t["expected"] and "(51 h) / (8.5) = 6 h" in t["expected"]
    assert "(85 / 85) × 100 = 100%" in t["success"] and "95.3%" not in t["success"]
