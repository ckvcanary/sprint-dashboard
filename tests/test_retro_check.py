"""The report checker (scripts/retro_check.py) must catch every planted defect and pass a clean report. Reports are built with PyMuPDF at the real page size."""
import pathlib, sys
import pytest
fitz = pytest.importorskip("fitz")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import retro_check as RC

W, H = 841.92, 594.96
STAMP = "25 Dec 2026, 1:55 PM IST"


def page(doc, lines, n, footer_date="25 Dec 2026", bottom=None, filler=True):
    p = doc.new_page(width=W, height=H); y = 60
    for l in lines: p.insert_text((60, y), l, fontsize=11); y += 22
    if filler and n > 2: p.insert_text((60, 300), "A body of text that is long enough to count as real content on this page.", fontsize=11)      # a real page has a body; the near-empty rule needs 8 words between the header and the footer
    if n > 1:
        p.insert_text((60, H - 30), f"Source: Jira (PROD), {footer_date}", fontsize=8); p.insert_text((400, H - 30), "Sprint 25 Retrospective | Engineering, India", fontsize=8); p.insert_text((W - 60, H - 30), str(n), fontsize=8)
    if bottom: p.insert_text((60, H - 4), bottom, fontsize=9)
    return p


def build(tmp, **kw):
    d = fitz.open(); c = kw.get("closed", 66); o = kw.get("open", 3); com = kw.get("committed", c + o)
    page(d, ["SPRINT 25", "Sprint Retrospective", "PERIOD", "30 Nov to 11 Dec 2026", f"Based on the Jira pull of {kw.get('stamp', STAMP)}"], 1)
    page(d, ["CONTENTS", "Contents", "SECTION", "TITLE", "PAGE", "1", "Executive summary", str(kw.get("toc1", 3)), "2", "Capacity and time logged", "4", "3", "Verdict", "5"], 2)
    page(d, ["1", "EXECUTIVE SUMMARY", "11 user stories delivered; 1 not delivered", "11", "User stories delivered", "1", "User stories not delivered", f"{c}", "Tasks closed", f"{o}", "Tasks open", kw.get("extra", "All good.")], 3, footer_date=kw.get("fd", "25 Dec 2026"), bottom=kw.get("bottom"))
    page(d, ["2", "CAPACITY AND TIME LOGGED", "The team logged 20 hours against 144 hours of capacity and 30 hours", "of original estimate", "Capacity after leave", "Original estimate", "Time logged", "All values in hours",
             "Nikita", "72", "10", "8", "Sumit", "72", kw.get("sumest", "20"), "12", "144", "hours of capacity after leave (72 per", "30", "hours of original estimate", "20", "hours logged (14% of capacity)"], 4)
    word = kw.get("word", "missed" if c < com else "met")
    page(d, ["3", "VERDICT", f"Sprint 25 {word} the 100% bar: {c} of {com} committed tasks closed", f"Tasks committed in Sprint 25", f"{com}", "Tasks closed", f"{c}", "Tasks not closed", f"{com - c}"], 5)
    out = tmp / "r.pdf"; d.save(str(out)); return out


def errs(tmp, **kw): return RC.run(build(tmp, **kw))["errors"]


def test_a_clean_report_passes(tmp_path): assert errs(tmp_path) == []
def test_closed_and_open_must_add_up_to_committed(tmp_path): assert any("committed" in e for e in errs(tmp_path, committed=75))
def test_verdict_word_must_match_the_bar(tmp_path): assert any("verdict says met" in e for e in errs(tmp_path, word="met"))
def test_verdict_word_met_at_full_marks_is_fine(tmp_path): assert errs(tmp_path, closed=69, open=0) == []
def test_contents_must_point_at_the_right_page(tmp_path): assert any("contents says section 1" in e for e in errs(tmp_path, toc1=4))
def test_hours_headline_must_equal_the_people_rows(tmp_path): assert any("original estimate" in e for e in errs(tmp_path, sumest="25"))
def test_cover_stamp_must_equal_the_real_pull(tmp_path):
    r = RC.run(build(tmp_path), pull="2026-12-25T09:30:00Z"); assert any("data was pulled" in e for e in r["errors"]), r
    assert RC.run(build(tmp_path), pull="2026-12-25T08:25:00Z")["errors"] == []      # 8:25 UTC is 1:55 PM IST
def test_footer_dates_must_agree(tmp_path): assert any("footers carry different dates" in e for e in errs(tmp_path, fd="24 Dec 2026"))
def test_text_in_the_bottom_edge_is_an_error(tmp_path): assert any("bottom edge" in e for e in errs(tmp_path, bottom="spill"))
def test_unfinished_text_is_an_error(tmp_path):
    for bad in ("NaN h left", "undefined", "{{count}}", "None of the tasks"): assert any("unfinished text" in e for e in errs(tmp_path, extra=bad)), bad
def test_plural_and_decimal_rules(tmp_path):
    assert any("plural after 1" in e for e in errs(tmp_path, extra="1 tasks open")); assert any("more than one decimal" in e for e in errs(tmp_path, extra="12.25 h"))
def test_a_ticket_jira_no_longer_has_is_an_error(tmp_path):
    p = build(tmp_path, extra="PROD-4039 (user story) PROD-1234 (task)")
    r = RC.run(p, live=True, search=lambda keys: [k for k in keys if k != "PROD-4039"]); assert any("PROD-4039" in e and "no longer has" in e for e in r["errors"])
    assert RC.run(p, live=True, search=lambda keys: list(keys))["errors"] == []
def test_unreachable_jira_is_a_warning_not_a_pass_or_a_crash(tmp_path):
    def boom(keys): raise RuntimeError("down")
    r = RC.run(build(tmp_path, extra="PROD-1 (task)"), live=True, search=boom); assert r["errors"] == [] and any("could not ask Jira" in w for w in r["warnings"])
def test_a_blank_page_and_a_repeated_page_are_errors(tmp_path):
    d = fitz.open(); [page(d, ["Same page text here for the test"], i) for i in (1, 2, 3, 4)]; out = tmp_path / "x.pdf"; d.save(str(out))
    assert any("same content" in e for e in RC.run(out)["errors"])
def test_the_approved_report_layout_passes_when_present():
    f = pathlib.Path(__file__).resolve().parent.parent / "data" / "retrospectives"
    for pdf in sorted(f.glob("Sprint*_Retrospective_*.pdf")): assert RC.run(pdf)["errors"] == [], pdf.name


def test_all_committed_tasks_closed_headline_is_cross_checked(tmp_path):
    from fitz import open as fopen
    p = build(tmp_path, closed=69, open=0); assert RC.run(p)["errors"] == []
    d = fitz.open(); page(d, ["SPRINT 25", "Based on the Jira pull of " + STAMP], 1); page(d, ["CONTENTS", "PAGE", "1", "Verdict", "3"], 2)
    page(d, ["1", "EXECUTIVE SUMMARY", "11 user stories delivered; 1 not delivered", "66", "Tasks closed", "3", "Tasks open"], 3)
    page(d, ["2", "VERDICT", "Sprint 25 met the 100% bar: all 69 committed tasks closed", "Tasks committed in Sprint 25", "69", "Tasks closed", "69", "Tasks not closed", "0"], 4)
    out = tmp_path / "y.pdf"; d.save(str(out)); r = RC.run(out); assert any("executive summary says 66 tasks closed" in e for e in r["errors"]), r


def test_a_page_that_only_says_nothing_is_open_is_an_almost_empty_page(tmp_path):
    """26 Dec 2026 (Chetan): 'Every user story reached a closing status / No user story is open.' was a blank page with a header and a footer."""
    pdf = build(tmp_path); d = fitz.open(str(pdf))
    page(d, ["6", "NOT DELIVERED", "Every user story reached a closing status", "No user story is open."], 6, filler=False)
    out = tmp_path / "blank.pdf"; d.save(str(out))
    assert any("almost empty" in e for e in RC.run(out)["errors"])
