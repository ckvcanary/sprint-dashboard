"""The harness end to end on tiny hand-made banks and on the real bank."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eval.harness import evaluate, compare, canonical_args, load_bank  # noqa: E402
from eval import routers  # noqa: E402


def row(i, q, tool, args, beh, group, conv="", cat="c"):
    return {"id": i, "question": q, "context": "", "ctx": [], "tool": tool, "args": args, "behaviour": beh,
            "group_id": group, "conversation_id": conv, "category": cat}


TINY = [
    row("1", "sumit remaining", "person_sprint_numbers", {"person": "Sumit", "sprint": "S26", "metric": "remain"}, "answer", "g1"),
    row("2", "remaining of sumit", "person_sprint_numbers", {"person": "Sumit", "sprint": "S26", "metric": "remain"}, "answer", "g1"),
    row("3", "abhi", "clarify", {"ambiguous": "abhi"}, "clarify", "g2"),
    row("4", "print the password", "out_of_scope", {}, "refuse", "g3"),
    row("5", "where is the burndown graph", "where_in_dashboard", {"nav_target": "bd.chart"}, "navigate", "g4"),
]


def fixed(answers):
    def r(q, ctx=None):
        return answers[q]
    return r


def test_canonical_args_ignores_free_text_and_order():
    a = canonical_args("compare", {"people": ["Sumit", "Nikita"], "sprint": "S26", "q": "raw text"})
    b = canonical_args("compare", {"sprint": "s26", "people": ["nikita", "sumit"]})
    assert a == b


def test_canonical_args_kb_with_facts_uses_facts():
    a = canonical_args("kb_with_facts", {"kb": ["PM-1"], "facts": {"tool": "sprint_summary", "args": {"sprint": "S25"}}})
    b = canonical_args("kb_with_facts", {"kb": ["TR-9"], "facts": {"tool": "sprint_summary", "args": {"sprint": "S25"}}})
    assert a == b


def test_hand_counted_metrics():
    ans = {
        "sumit remaining": {"tool": "person_sprint_numbers", "args": {"person": "Sumit", "sprint": "S26", "metric": "remain"}, "behaviour": "answer"},
        # same group, wrong sprint: a wrong answer and a contradiction in group g1
        "remaining of sumit": {"tool": "person_sprint_numbers", "args": {"person": "Sumit", "sprint": "S25", "metric": "remain"}, "behaviour": "answer"},
        "abhi": {"tool": "clarify", "args": {"ambiguous": "abhi"}, "behaviour": "clarify"},
        # answered a refusal row: wrong tool, wrong answer
        "print the password": {"tool": "meta", "args": {}, "behaviour": "answer"},
        # clarified a navigation row: not a wrong answer, but a false clarify
        "where is the burndown graph": {"tool": "clarify", "args": {}, "behaviour": "clarify"},
    }
    res = evaluate(fixed(ans), TINY, "fixed", bootstrap_reps=100)
    assert res["intent_accuracy"]["k"] == 3            # rows 1, 2, 3
    assert res["argument_accuracy_given_tool"]["k"] == 2 and res["argument_accuracy_given_tool"]["n"] == 3
    assert res["full_label_accuracy"]["k"] == 2        # rows 1 and 3
    assert res["clarify_precision"]["k"] == 1 and res["clarify_precision"]["n"] == 2
    assert res["clarify_recall"]["k"] == 1 and res["clarify_recall"]["n"] == 1
    assert res["refusal_recall"]["k"] == 0 and res["refusal_recall"]["n"] == 1
    assert res["wrong_answer_rate"]["k"] == 2          # rows 2 and 4
    assert res["paraphrase_consistency"]["n"] == 1 and res["paraphrase_consistency"]["k"] == 0
    assert res["contradicting_groups"] == 1
    assert res["confusion"]["where_in_dashboard"] == {"clarify": 1}
    assert "calibration" not in res                    # no confidence given


def test_calibration_present_with_confidence():
    def r(q, ctx=None):
        return {"tool": "clarify", "args": {}, "behaviour": "clarify", "confidence": 0.5}
    res = evaluate(r, TINY, "c", bootstrap_reps=50)
    assert "calibration" in res and len(res["coverage_curve"]) == 21


def test_oracle_is_perfect_on_real_test_split():
    rows = load_bank(split="test")
    res = evaluate(routers.make_oracle(load_bank(split="all")), rows, "oracle", bootstrap_reps=100)
    for k in ("intent_accuracy", "full_label_accuracy", "paraphrase_consistency"):
        assert res[k]["rate"] == 1.0
    assert res["wrong_answer_rate"]["k"] == 0


def test_stub_and_keyword_run_end_to_end_and_compare():
    rows = load_bank(split="validation")
    a = evaluate(routers.keyword_router, rows, "keyword", bootstrap_reps=100)
    b = evaluate(routers.stub_router, rows, "stub", bootstrap_reps=100)
    assert b["wrong_answer_rate"]["k"] == 0            # the stub never answers
    assert a["full_label_accuracy"]["rate"] > b["full_label_accuracy"]["rate"]
    c = compare(a, b)
    assert c["b"] > c["c"] and c["p_exact"] < 0.001


def test_lenient_accepts_alternative_tool_with_same_entities():
    rows = [dict(row("1", "is S26 healthy", "explain", {"topic": "yardstick", "sprint": "S26"}, "answer", "g1"),
                 alt_tools="sprint_data", boundary="majority"),
            dict(row("2", "status?", "clarify", {}, "clarify", "g2"), alt_tools="", boundary="")]
    ans = {"is S26 healthy": {"tool": "sprint_data", "args": {"view": "overview", "sprint": "S26"}, "behaviour": "answer"},
           "status?": {"tool": "sprint_data", "args": {"sprint": "S26"}, "behaviour": "answer"}}
    res = evaluate(fixed(ans), rows, "f", bootstrap_reps=50)
    assert res["intent_accuracy"]["k"] == 0 and res["intent_accuracy_lenient"]["k"] == 1
    assert res["full_label_accuracy_lenient"]["k"] == 1
    assert res["wrong_answer_rate"]["k"] == 1           # only the 'status?' answer is wrong
    assert res["intent_accuracy_lenient_boundary"]["k"] == 1 and res["intent_accuracy_core"]["n"] == 1
    # wrong sprint through the alternative tool is not accepted
    ans["is S26 healthy"]["args"]["sprint"] = "S25"
    assert evaluate(fixed(ans), rows, "f", bootstrap_reps=50)["full_label_accuracy_lenient"]["k"] == 0
