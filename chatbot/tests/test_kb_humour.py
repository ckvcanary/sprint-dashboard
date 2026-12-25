"""Knowledge base and humour set checks (Checkpoint 0)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kb import review_kb  # noqa: E402
from humour import review_humour  # noqa: E402


def test_kb_has_no_volatile_numbers_and_every_passage_has_a_source():
    p = review_kb.main()
    assert p["volatile_numbers"] == {}
    assert p["no_source"] == [] and p["scrum_guide_without_attribution"] == []
    assert p["superseded_not_marked"] == {}
    assert p["bank_cites_missing_passage"] == []


def test_kb_volatile_scanner_catches_pull_numbers():
    for t in ["Sprint 26 success is 64%.", "Nikita has 12 h left.", "37 of 92 tasks closed.",
              "The team closed 14 stories.", "Day 10 is 29 Dec."]:
        assert review_kb.volatile_hits(t), t
    for t in ["Capacity is 9 capacity days x 8 h = 72 h.", "The success bar is 100% of committed tasks.",
              "Up to 4 h is 1 point, up to 16 h 3.", "The Daily Scrum is a 15-minute event."]:
        assert not review_kb.volatile_hits(t), t


def test_kb_fixed_passages_lost_their_current_dates():
    kb = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "kb", "kb.json")))["passages"]}
    assert "29 Dec" not in kb["TR-046"]["text"] and "Christmas" in kb["TR-046"]["text"]
    assert "Sprint 27" not in kb["DB-032"]["text"]
    assert "out of date" in kb["TR-007"]["text"]


def test_kb_closing_rules_match_status_vocabulary():
    kb = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "kb", "kb.json")))["passages"]}
    t3, t4 = kb["TR-003"]["text"], kb["TR-004"]["text"]
    for s in ("Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"):
        assert s in t3 and s in t4
    assert "Technical Review" in t3 and "never" in t3
    assert "never close" in t4


def test_humour_lines_pass_every_rule_and_never_use_lines_are_caught():
    rep = review_humour.main()
    assert rep["rejected"] == []
    assert rep["never_use_caught_by_line_filter"] == rep["never_use_examples"] == 20
    for line in json.load(open(os.path.join(ROOT, "humour", "humour.json"))):
        found = [f for f in line["auto_findings"] if f != "rewritten"]
        assert not found or line["id"] in review_humour.ALLOW or line["id"] in review_humour.REVIEWED_OK \
            or line["status"].startswith("rewritten"), line
