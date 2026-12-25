"""Compare the blind re-labels (audit/relabel_*.csv) with bank.csv.

Agreement is measured on: tool, behaviour, entity slots (person, sprint, key, nav_target)
and the full triple. Cohen's kappa for tool and behaviour. Writes audit/disagreements.csv
and audit/audit_report.json.

    python3 chatbot/audit/compare_audit.py [tag]
"""
import csv
import glob
import json
import re
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from eval.metrics import cohen_kappa, wilson  # noqa: E402

BANK = os.environ.get("JB_BANK", os.path.join(HERE, "..", "bank", "bank.csv"))


def entities(tool, args):
    a = dict(args)
    if tool == "kb_with_facts" and isinstance(a.get("facts"), dict):
        a = dict(a["facts"].get("args", {}))
    if tool == "out_of_scope":
        return {"person": "", "sprint": "", "key": "", "nav_target": ""}   # refusals carry no arguments
    people = a.get("people") or ([a["person"]] if a.get("person") else [])
    sprints = a.get("sprints") or ([a["sprint"]] if a.get("sprint") else [])
    if not sprints and isinstance(a.get("left"), int):
        sprints = ["S%d" % a["left"]]                                       # Backlog 'moved out of'
    key = a.get("key") or a.get("epic") or ""
    key = key if re.match(r"^[A-Za-z]+-\d+", str(key)) else ""              # how_to keys are task ids
    return {"person": ";".join(sorted(people)), "sprint": ";".join(sorted(sprints)),
            "key": key, "nav_target": a.get("nav_target", "")}


# Router paths: which kind of answer the question needs. Used for the family-level agreement.
FAMILY = {"info_box": "explain", "page_help": "explain", "kb_answer": "explain", "explain_number": "explain",
          "meta": "meta", "how_to": "howto", "where_in_dashboard": "navigate", "person_sprint_numbers": "data",
          "sprint_summary": "data", "compare": "data", "list_filter": "data", "backlog_list": "data",
          "leave_lookup": "data", "retro_lookup": "data", "data_freshness": "data", "kb_with_facts": "data",
          "ticket_lookup": "ticket", "title_search": "ticket", "what_if": "whatif", "feedback": "feedback",
          "clarify": "clarify", "out_of_scope": "refuse"}


def nav_page(t):
    sys.path.insert(0, os.path.join(HERE, ".."))
    from bank import nav
    route = nav.TARGETS.get(t, ("", t))[1]
    return re.split(r"[/#]", route)[0] if route and not route.startswith("#") else route


def norm_list(s):
    return ";".join(sorted(x.strip() for x in (s or "").split(";") if x.strip()))


def main(tag=""):
    bank = {r["id"]: r for r in csv.DictReader(open(BANK, encoding="utf-8"))}
    rel = {}
    for f in sorted(glob.glob(os.path.join(HERE, "relabel%s_*.csv" % tag))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            rel[r["id"]] = r
    ids = [i for i in open(os.path.join(HERE, "sample_ids%s.txt" % tag)).read().split() if i in bank]
    missing = [i for i in ids if i not in rel]
    ids = [i for i in ids if i in rel]
    rows, dis = [], []
    for i in ids:
        b, r = bank[i], rel[i]
        e = entities(b["tool"], json.loads(b["arguments"]))
        ent_b = (e["person"], e["sprint"], e["key"].upper(), e["nav_target"])
        ent_r = (norm_list(r["person"]), norm_list(r["sprint"]), (r["key"] or "").upper(),
                 (r["nav_target"] or "") if r["tool"] == "where_in_dashboard" else "")
        if b["tool"] == "where_in_dashboard" and r["tool"] == "where_in_dashboard":
            # a navigation target is compared on the page it opens (page.bd and bd.chart both open Burndown)
            ent_b = ent_b[:3] + (nav_page(ent_b[3]),)
            ent_r = ent_r[:3] + (nav_page(ent_r[3]),)
        # the relabeller is asked for entities that matter for the tool; compare those the bank fills
        if r["tool"] == "out_of_scope":
            ent_r = ("", "", "", "")
        # sprint is compared when the bank names one; a sprint the relabeller added to a tool
        # that does not take one (rules, clarify, dates) is not a disagreement
        pairs = list(zip(ent_b, ent_r))
        ent_ok = all(x == y for k, (x, y) in enumerate(pairs) if (x if k == 1 else (x or y)))
        if e["sprint"] == "S22;S23;S24;S25;S26" and not ent_r[1]:
            ent_ok = all(x == y for k, (x, y) in enumerate(pairs) if k != 1 and (x or y))
        tool_ok = b["tool"] == r["tool"]
        tool_len = tool_ok or r["tool"] in (b.get("alt_tools") or "").split(";")
        beh_ok = b["behaviour"] == r["behaviour"]
        rows.append((b["tool"], r["tool"], b["behaviour"], r["behaviour"], tool_ok, beh_ok, ent_ok, tool_len))
        if not (tool_ok and beh_ok and ent_ok):
            dis.append({"id": i, "question": b["question"], "context": b["context"], "bank_tool": b["tool"],
                        "audit_tool": r["tool"], "bank_behaviour": b["behaviour"], "audit_behaviour": r["behaviour"],
                        "bank_entities": "|".join(ent_b), "audit_entities": "|".join(ent_r),
                        "bank_args": b["arguments"], "audit_metric": r.get("metric", ""),
                        "audit_reasoning": r.get("reasoning", ""), "resolution": ""})
    n = len(rows)

    def rate(k):
        p, lo, hi = wilson(k, n)
        return {"k": k, "n": n, "rate": p, "wilson_low": lo, "wilson_high": hi}
    rep = {
        "sample": len(ids), "missing_from_relabel": missing,
        "tool_agreement": rate(sum(x[4] for x in rows)),
        "behaviour_agreement": rate(sum(x[5] for x in rows)),
        "entity_agreement": rate(sum(x[6] for x in rows)),
        "full_agreement": rate(sum(x[4] and x[5] and x[6] for x in rows)),
        "tool_agreement_accepting_alternatives": rate(sum(x[7] for x in rows)),
        "full_agreement_accepting_alternatives": rate(sum(x[7] and (x[5] or {x[2], x[3]} <= {"answer", "knowledge"}) and x[6]
                                                      for x in rows)),
        "family_agreement": rate(sum(FAMILY.get(x[0]) == FAMILY.get(x[1]) for x in rows)),
        "kappa_family": cohen_kappa([FAMILY.get(x[0], x[0]) for x in rows], [FAMILY.get(x[1], x[1]) for x in rows]),
        "kappa_tool": cohen_kappa([x[0] for x in rows], [x[1] for x in rows]),
        "kappa_behaviour": cohen_kappa([x[2] for x in rows], [x[3] for x in rows]),
        "disagreements": len(dis),
    }
    with open(os.path.join(HERE, "disagreements%s.csv" % (tag + os.environ.get("JB_REPORT_TAG", ""))), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(dis[0].keys()) if dis else ["id"])
        w.writeheader()
        w.writerows(dis)
    out_tag = tag + os.environ.get("JB_REPORT_TAG", "")
    json.dump(rep, open(os.path.join(HERE, "audit_report%s.json" % out_tag), "w"), indent=1)
    print(json.dumps(rep, indent=1))
    return rep


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
