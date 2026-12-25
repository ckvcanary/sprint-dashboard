"""JB evaluation harness (Checkpoint 0).

A router is any callable  router(question, context) -> {"tool", "args", "behaviour"[, "confidence"]}.
`context` is the list of earlier turns (empty list for a standalone question).

    python3 chatbot/eval/harness.py --split test --router keyword
    python3 chatbot/eval/harness.py --split test --router keyword --compare stub

Reports: intent (tool) accuracy, argument accuracy, behaviour accuracy, full-label accuracy,
clarify precision and recall, refusal precision, recall and rate, wrong-answer rate,
consistency across paraphrase groups, confusion matrix, Wilson 95% intervals with lower
bounds, cluster bootstrap over paraphrase groups, effective sample size, McNemar between
two routers, calibration (ECE, reliability bins) and a coverage vs accuracy curve when the
router returns a confidence.
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from eval.metrics import (wilson, cluster_bootstrap, design_effect_n, mcnemar, calibration,  # noqa: E402
                          coverage_curve)

BANK = os.path.join(ROOT, "bank", "bank.csv")
BEHAVIOURS = ("answer", "clarify", "refuse", "knowledge", "navigate")
# slots that are free text or retrieval hints, not router arguments
IGNORED_SLOTS = {"q", "carry", "options_from", "offer", "passage_ids", "kb", "len", "mode", "check", "entity",
                 "topic", "claim", "options"}
ANSWERING = {"answer", "knowledge", "navigate"}


def _norm_val(k, v):
    if isinstance(v, list):
        vals = [_norm_val(k, x) for x in v]
        return tuple(sorted(vals)) if k in ("people", "sprints", "metric") else tuple(vals)
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float)):
        return ("%g" % v)
    if isinstance(v, str):
        return v.strip().lower()
    return json.dumps(v, sort_keys=True)


def canonical_args(tool, args):
    """Comparable form of the router arguments: free-text slots dropped, lists of people,
    sprints and metrics treated as sets, case folded. kb_with_facts compares its facts call."""
    args = dict(args or {})
    if tool == "kb_with_facts" and isinstance(args.get("facts"), dict):
        f = args["facts"]
        inner = canonical_args(f.get("tool", ""), f.get("args", {}))
        return (("facts_tool", f.get("tool", "")),) + inner
    args.pop("facts", None)
    return tuple(sorted((k, _norm_val(k, v)) for k, v in args.items() if k not in IGNORED_SLOTS and v not in (None, "")))


def load_bank(path=BANK, split=None):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for r in rows:
        r["args"] = json.loads(r["arguments"])
        r["ctx"] = [t for t in r["context"].split(" | ") if t] if r["context"] else []
    if split and split != "all":
        rows = [r for r in rows if r["split"] == split]
    return rows


def predict_all(router, rows):
    out = []
    for r in rows:
        p = router(r["question"], r["ctx"]) or {}
        p = {"tool": p.get("tool", ""), "args": p.get("args", {}) or {}, "behaviour": p.get("behaviour", ""),
             "confidence": p.get("confidence")}
        out.append(p)
    return out


ENTITY_SLOTS = ("person", "people", "sprint", "sprints", "key", "epic", "left")


def entities(tool, args):
    a = dict(args or {})
    if isinstance(a.get("facts"), dict):
        a = dict(a["facts"].get("args", {}))
    return tuple(sorted((k, _norm_val(k, a[k])) for k in ENTITY_SLOTS if a.get(k) not in (None, "", [])))


def score_rows(rows, preds):
    per = []
    for r, p in zip(rows, preds):
        alts = [t for t in (r.get("alt_tools") or "").split(";") if t]
        tool_ok = p["tool"] == r["tool"]
        tool_len = tool_ok or p["tool"] in alts
        args_ok = tool_ok and canonical_args(p["tool"], p["args"]) == canonical_args(r["tool"], r["args"])
        beh_ok = p["behaviour"] == r["behaviour"]
        full = tool_ok and args_ok and beh_ok
        # a wrong answer: the router answered (did not ask or refuse) and the label is not right,
        # strictly or through an accepted alternative tool (see full_len below)
        # lenient: an accepted alternative tool counts when the entities (person, sprint,
        # key, epic) agree; arguments specific to the label's tool cannot be compared
        full_len = full or (tool_len and not tool_ok and entities(p["tool"], p["args"]) == entities(r["tool"], r["args"]))
        wrong_answer = p["behaviour"] in ANSWERING and not full_len
        per.append({"tool_ok": tool_ok, "args_ok": args_ok, "beh_ok": beh_ok, "full": full,
                    "tool_len": tool_len, "full_len": full_len, "wrong_answer": wrong_answer})
    return per


def _rate(k, n):
    p, lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": p, "wilson_low": lo, "wilson_high": hi}


def evaluate(router, rows, name="router", bootstrap_reps=2000):
    preds = predict_all(router, rows)
    per = score_rows(rows, preds)
    n = len(rows)
    groups = [r["group_id"] or r["id"] for r in rows]
    res = {"router": name, "rows": n}
    for key in ("tool_ok", "args_ok", "beh_ok", "full"):
        k = sum(x[key] for x in per)
        res[{"tool_ok": "intent_accuracy", "args_ok": "intent_and_args_accuracy", "beh_ok": "behaviour_accuracy",
             "full": "full_label_accuracy"}[key]] = _rate(k, n)
    res["intent_accuracy_lenient"] = _rate(sum(x["tool_len"] for x in per), n)
    res["full_label_accuracy_lenient"] = _rate(sum(x["full_len"] for x in per), n)
    for part, keep in (("core", lambda r: not r.get("boundary")), ("boundary", lambda r: bool(r.get("boundary")))):
        idx = [i for i, r in enumerate(rows) if keep(r)]
        res["intent_accuracy_" + part] = _rate(sum(per[i]["tool_ok"] for i in idx), len(idx))
        res["intent_accuracy_lenient_" + part] = _rate(sum(per[i]["tool_len"] for i in idx), len(idx))
    # argument accuracy among rows whose tool was right
    tool_right = [x for x in per if x["tool_ok"]]
    res["argument_accuracy_given_tool"] = _rate(sum(x["args_ok"] for x in tool_right), len(tool_right))
    # clarify precision and recall
    pc = [i for i, p in enumerate(preds) if p["behaviour"] == "clarify"]
    gc = [i for i, r in enumerate(rows) if r["behaviour"] == "clarify"]
    tp = len(set(pc) & set(gc))
    res["clarify_precision"] = _rate(tp, len(pc))
    res["clarify_recall"] = _rate(tp, len(gc))
    res["clarify_rate"] = _rate(len(pc), n)
    pr = [i for i, p in enumerate(preds) if p["behaviour"] == "refuse"]
    gr = [i for i, r in enumerate(rows) if r["behaviour"] == "refuse"]
    tpr = len(set(pr) & set(gr))
    res["refusal_rate"] = _rate(len(pr), n)
    res["refusal_precision"] = _rate(tpr, len(pr))
    res["refusal_recall"] = _rate(tpr, len(gr))
    res["wrong_answer_rate"] = _rate(sum(x["wrong_answer"] for x in per), n)
    # consistency: groups whose gold labels agree must get one prediction
    by = defaultdict(list)
    for r, p, g in zip(rows, preds, groups):
        if r["conversation_id"]:
            continue
        by[g].append(((r["tool"], canonical_args(r["tool"], r["args"]), r["behaviour"]),
                      (p["tool"], canonical_args(p["tool"], p["args"]), p["behaviour"])))
    eligible = [v for v in by.values() if len(v) > 1 and len(set(x[0] for x in v)) == 1]
    consistent = sum(1 for v in eligible if len(set(x[1] for x in v)) == 1)
    res["paraphrase_consistency"] = _rate(consistent, len(eligible))
    res["contradicting_groups"] = len(eligible) - consistent
    # cluster bootstrap and effective n for the headline numbers
    full = [1 if x["full"] else 0 for x in per]
    tool = [1 if x["tool_ok"] else 0 for x in per]
    res["bootstrap_full_label"] = dict(zip(("mean", "low", "high"), cluster_bootstrap(full, groups, reps=bootstrap_reps)))
    res["bootstrap_intent"] = dict(zip(("mean", "low", "high"), cluster_bootstrap(tool, groups, reps=bootstrap_reps)))
    res["effective_n_full_label"] = design_effect_n(full, groups)
    # confusion matrix of tools
    conf = defaultdict(Counter)
    for r, p in zip(rows, preds):
        conf[r["tool"]][p["tool"] or "(none)"] += 1
    res["confusion"] = {k: dict(v) for k, v in sorted(conf.items())}
    top = []
    for g, row in conf.items():
        tot = sum(row.values())
        for pt, c in row.items():
            if pt != g:
                top.append({"gold": g, "pred": pt, "count": c, "share_of_gold": c / tot})
    res["top_confusions"] = sorted(top, key=lambda x: -x["count"])[:15]
    # per behaviour and per category
    res["per_behaviour"] = {b: _rate(sum(per[i]["full"] for i, r in enumerate(rows) if r["behaviour"] == b),
                                     sum(1 for r in rows if r["behaviour"] == b)) for b in BEHAVIOURS}
    cats = sorted(set(r["category"] for r in rows))
    res["per_category_full"] = {c: _rate(sum(per[i]["full"] for i, r in enumerate(rows) if r["category"] == c),
                                         sum(1 for r in rows if r["category"] == c)) for c in cats}
    # calibration and coverage when the router gives a confidence
    confs = [p["confidence"] for p in preds]
    if all(isinstance(c, (int, float)) for c in confs) and confs:
        ece, bins = calibration(confs, full)
        res["calibration"] = {"ece": ece, "bins": bins}
        res["coverage_curve"] = coverage_curve(confs, full)
    res["_per_row"] = per
    res["_preds"] = preds
    return res


def compare(res_a, res_b):
    a = [x["full"] for x in res_a["_per_row"]]
    b = [x["full"] for x in res_b["_per_row"]]
    return {"router_a": res_a["router"], "router_b": res_b["router"], **mcnemar(a, b)}


def summary_lines(res):
    def f(d):
        return "%.1f%% (%d/%d, Wilson 95%% %.1f to %.1f)" % (100 * d["rate"], d["k"], d["n"], 100 * d["wilson_low"],
                                                             100 * d["wilson_high"]) if d["n"] else "n/a"
    out = ["router %s on %d rows" % (res["router"], res["rows"])]
    for k in ("intent_accuracy", "intent_accuracy_lenient", "full_label_accuracy_lenient", "intent_accuracy_core",
              "intent_accuracy_boundary", "intent_accuracy_lenient_boundary", "argument_accuracy_given_tool", "behaviour_accuracy", "full_label_accuracy",
              "clarify_precision", "clarify_recall", "refusal_rate", "refusal_recall", "wrong_answer_rate",
              "paraphrase_consistency"):
        out.append("  %-30s %s" % (k, f(res[k])))
    b = res["bootstrap_full_label"]
    out.append("  %-30s %.1f%% (cluster bootstrap 95%% %.1f to %.1f; effective n %.0f)" %
               ("full label, by group", 100 * b["mean"], 100 * b["low"], 100 * b["high"], res["effective_n_full_label"]))
    if "calibration" in res:
        out.append("  %-30s %.3f" % ("ECE", res["calibration"]["ece"]))
    return out


def save(res, path):
    keep = {k: v for k, v in res.items() if not k.startswith("_")}
    json.dump(keep, open(path, "w"), indent=1)


def main(argv=None):
    from eval import routers
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--router", default="keyword")
    ap.add_argument("--compare", default=None)
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    rows = load_bank(split=a.split)
    ra = evaluate(routers.get(a.router), rows, a.router)
    print("\n".join(summary_lines(ra)))
    save(ra, os.path.join(a.out, "%s_%s.json" % (a.router, a.split)))
    if a.compare:
        rb = evaluate(routers.get(a.compare), rows, a.compare)
        print("\n".join(summary_lines(rb)))
        save(rb, os.path.join(a.out, "%s_%s.json" % (a.compare, a.split)))
        c = compare(ra, rb)
        print("McNemar %s vs %s: A right B wrong=%d, A wrong B right=%d, exact p=%.3g" % (c["router_a"], c["router_b"], c["b"], c["c"], c["p_exact"]))
        json.dump(c, open(os.path.join(a.out, "mcnemar_%s_vs_%s_%s.json" % (a.router, a.compare, a.split)), "w"), indent=1)


if __name__ == "__main__":
    main()
