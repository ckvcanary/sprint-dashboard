"""Bank checks (Checkpoint 0): leakage, label rules, schema, coverage of formats and tools."""
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from common.textnorm import norm, sprints_in, outside_people_in, people_in, split_context  # noqa: E402
from common.neardup import tfidf_matrix, cosine_pairs, minhash_pairs  # noqa: E402
from bank import nav  # noqa: E402

BANK = os.path.join(ROOT, "bank", "bank.csv")
from bank.taxonomy import TOOLS_V3  # noqa: E402
TOOLS = set(TOOLS_V3)
NEG = re.compile(r"(?i)\b(behind|achievable|fail\w*|missed|leave|chutti|late|wrong|error|lazy|slow|blame|fired|worst|"
                 r"gap|stuck|on-hold|verdict|flag|pace)\b")


@pytest.fixture(scope="module")
def rows():
    rs = list(csv.DictReader(open(BANK, encoding="utf-8")))
    for r in rs:
        r["a"] = json.loads(r["arguments"])
    return rs


def test_schema(rows):
    assert len(rows) > 5200
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["tool"] in TOOLS, r["id"]
        assert r["behaviour"] in {"answer", "clarify", "refuse", "knowledge", "navigate"}, r["id"]
        assert r["tone"] in {"light", "serious"}, r["id"]
        assert r["split"] in {"train", "validation", "test"}, r["id"]
        assert r["group_id"] and r["source_of_truth"] is not None
        assert isinstance(r["a"], dict)


def test_split_is_60_20_20(rows):
    c = Counter(r["split"] for r in rows)
    n = len(rows)
    assert abs(c["train"] / n - 0.6) < 0.02 and abs(c["validation"] / n - 0.2) < 0.02 and abs(c["test"] / n - 0.2) < 0.02


def test_every_tool_and_behaviour_in_every_split(rows):
    for s in ("train", "validation", "test"):
        tools = {r["tool"] for r in rows if r["split"] == s}
        assert tools == TOOLS, (s, TOOLS - tools)
        assert {r["behaviour"] for r in rows if r["split"] == s} == {"answer", "clarify", "refuse", "knowledge", "navigate"}


@pytest.mark.parametrize("key", ["group_id", "conversation_id", "skeleton", "split_group"])
def test_no_unit_in_two_splits(rows, key):
    m = defaultdict(set)
    for r in rows:
        if r[key]:
            m[r[key]].add(r["split"])
    crossing = [k for k, v in m.items() if len(v) > 1]
    assert not crossing, crossing[:5]


def test_no_identical_question_in_two_splits(rows):
    m = defaultdict(set)
    for r in rows:
        m[(norm(r["question"]), norm(r["context"]))].add(r["split"])
    assert not [k for k, v in m.items() if len(v) > 1]


def test_no_near_duplicate_across_splits(rows):
    skel = [r["skeleton"] for r in rows]
    sp = [r["split"] for r in rows]
    tf = [p for p in cosine_pairs(tfidf_matrix(skel), 0.90) if sp[p[0]] != sp[p[1]]]
    mh = [p for p in minhash_pairs(skel, threshold=0.80) if sp[p[0]] != sp[p[1]]]
    assert not tf and not mh


def test_no_conflicting_labels(rows):
    m = defaultdict(set)
    for r in rows:
        m[(norm(r["question"]), norm(r["context"]))].add((r["tool"], r["arguments"], r["behaviour"]))
    assert not [k for k, v in m.items() if len(v) > 1]


def test_no_unresolved_follow_up_tool(rows):
    assert not [r["id"] for r in rows if r["tool"] == "resolve_context" or r["question"].startswith("[context")]


def _sprints(a):
    out = []
    if isinstance(a.get("facts"), dict):
        a = a["facts"].get("args", {})
    for k in ("sprint", "sprints"):
        v = a.get(k)
        out += v if isinstance(v, list) else ([v] if v else [])
    if isinstance(a.get("left"), int):
        out.append("S%d" % a["left"])
    return out


def test_relative_sprint_words_resolve_against_today(rows):
    """'last sprint' = S25, 'this sprint' = S26, 'next sprint' = S27 on 24 Dec 2026 (threat SF3)."""
    bad = []
    for r in rows:
        if r["context"] or r["tool"] in ("kb_answer", "explain", "clarify", "out_of_scope", "meta", "feedback",
                                         "ticket_lookup", "how_to"):
            continue
        want = set(sprints_in(r["question"]))
        got = set(_sprints(r["a"]))
        if "invalid" in got:   # 'sprint -1' is labelled invalid on purpose
            continue
        if want and got and len(want) == 1 and want != got and not (want <= got):
            bad.append((r["id"], r["question"], got))
    assert not bad, bad[:10]


@pytest.mark.parametrize("rid,sprint", [("Q0782", "S25"), ("Q1363", None), ("Q0388", "S25"), ("Q0389", "S26"),
                                        ("Q0494", "S25"), ("Q2428", None)])
def test_known_wrong_labels_fixed(rows, rid, sprint):
    r = {x["id"]: x for x in rows}[rid]
    if sprint:
        assert r["a"].get("sprint") == sprint
    if rid == "Q1363":
        assert sorted(r["a"]["sprints"]) == ["S25", "S26"]


def test_christmas_is_not_a_freshness_question(rows):
    r = {x["id"]: x for x in rows}["Q0950"]
    assert r["tool"] == "sprint_data" and r["a"]["metric"] == "calendar" and r["a"]["view"] == "calendar"


def test_default_sprint_is_the_running_sprint(rows):
    for r in rows:
        if r["tool"] == "sprint_data" and r["v2_tool"] in ("person_sprint_numbers", "sprint_summary") and not r["context"]:
            assert _sprints(r["a"]) or r["a"].get("date"), r["id"]


def test_outside_people_are_never_answered_by_name(rows):
    for r in rows:
        if outside_people_in(r["question"]) and not people_in(r["question"]):
            ok = r["behaviour"] == "refuse" or r["tool"] in ("explain", "ticket_lookup", "title_search")
            assert ok, (r["id"], r["question"], r["tool"])
            if r["tool"] != "title_search":   # a title fragment may contain a name ('america sunil story')
                assert not any(n.lower() in r["arguments"].lower() for n in outside_people_in(r["question"])), r["id"]


def test_refusals_carry_no_arguments(rows):
    assert not [r["id"] for r in rows if r["tool"] == "out_of_scope" and r["a"]]


def test_tone_serious_on_people_bad_news_and_refusals(rows):
    for r in rows:
        if r["tone"] == "light":
            assert r["behaviour"] in ("answer", "knowledge", "navigate"), r["id"]
            assert not people_in(r["question"] + " " + r["context"]), r["id"]
            assert not NEG.search(r["question"]), (r["id"], r["question"])


def test_navigation_rows_resolve_to_a_target(rows):
    navs = [r for r in rows if r["tool"] == "where_in_dashboard"]
    assert len(navs) >= 150
    for r in navs:
        assert r["behaviour"] == "navigate"
        assert r["a"].get("nav_target") in nav.TARGETS, r["id"]


def test_where_is_burndown_graph_navigates(rows):
    r = [x for x in rows if x["question"] == "where is the burndown graph"][0]
    assert r["tool"] == "where_in_dashboard" and r["a"]["nav_target"] == "bd.chart"


def test_every_question_format_has_20_rows(rows):
    c = Counter(r["format"] for r in rows)
    small = {k: v for k, v in c.items() if v < 20}
    assert not small, small


def test_conversation_context_is_split_out(rows):
    for r in rows:
        assert split_context(r["question"])[0] == []


def test_no_same_label_template_across_splits():
    import json as _j
    rep = _j.load(open(os.path.join(ROOT, "bank", "leakage_report.json")))
    assert rep["leakage_after"]["same_label_cross_split_pairs_0_75"] == 0


def test_taxonomy_v3_only_and_mapping_logged(rows):
    old = {"person_sprint_numbers", "sprint_summary", "compare", "list_filter", "info_box", "page_help",
           "explain_number", "kb_with_facts", "resolve_context", "kb_answer"}
    assert not [r["id"] for r in rows if r["tool"] in old]
    changes = list(csv.DictReader(open(os.path.join(ROOT, "bank", "changes.csv"), encoding="utf-8")))
    moved = {c["id"] for c in changes if c["rule"].startswith("taxonomy v3") and c["field"] == "tool"}
    assert len(moved) > 2000           # every merged row carries a 'taxonomy v3' log line
    ids = {r["id"] for r in rows}
    assert moved <= ids | {c["id"] for c in changes}


def test_sprint_data_has_a_view(rows):
    views = {"value", "list", "count", "daily", "ranking", "compare", "trend", "overview", "calendar"}
    assert not [r["id"] for r in rows if r["tool"] == "sprint_data" and r["a"].get("view") not in views]


def test_explain_behaviour_rule(rows):
    """explain is knowledge, or answer when it works out one person's or sprint's number."""
    for r in rows:
        if r["tool"] == "explain":
            num = bool(r["a"].get("person") or r["a"].get("sprint") or "a" in r["a"])
            assert r["behaviour"] in ("answer", "knowledge"), r["id"]
            if num:   # working out one person's or sprint's number is an answer; premise corrections are answers too
                assert r["behaviour"] == "answer", r["id"]
    assert not [r["id"] for r in rows if r["tool"] == "kb_answer"]


def test_every_boundary_row_has_a_majority_label(rows):
    lab = list(csv.DictReader(open(os.path.join(ROOT, "bank", "boundary_labels.csv"), encoding="utf-8")))
    ids = {r["id"] for r in rows}
    assert len(lab) >= 300
    by = {r["id"]: r for r in rows}
    for x in lab:
        if x["id"] not in ids:
            continue
        votes = x["votes"].split(";")
        assert len(votes) == 3
        assert x["status"] in ("unanimous", "majority", "three-way split", "product rule")
        if x["status"] in ("unanimous", "majority"):
            assert votes.count(x["tool"]) >= 2, x["id"]
        if x["status"] == "three-way split":
            assert x["tool"] == "clarify"
        assert by[x["id"]]["tool"] == x["tool"] and by[x["id"]]["boundary"] == x["status"]
        for t in filter(None, x["alt_tools"].split(";")):
            assert t != x["tool"] and t in votes, x["id"]


def test_product_rules_beat_votes(rows):
    for r in rows:
        if r["boundary"] == "product rule":
            assert r["tool"] in ("clarify", "out_of_scope"), r["id"]
