"""Tally the three blind votes on the boundary rows into bank/boundary_labels.csv.

Rules (coordinator decision (b), 24 Dec 2026):
* label = the tool chosen by at least 2 of the 3 voters (behaviour and arguments from
  those voters; arguments the bank already had are kept when the tool is unchanged);
* alt_tools = the bank's guide-derived tool when it differs from the majority and at least
  one voter also chose it (both readings are documented and were picked);
* a three-way split becomes clarify (no alternatives);
* product rules beat votes: 'abhi' (not at the end of a sentence) and first-person data
  questions stay clarify; secrets, translating raw Jira text with links or emails, and
  inputs over 300 characters stay refused, whatever the votes say.
"""
import collections
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BANK = os.path.join(ROOT, "bank", "bank.csv")
OUT = os.path.join(ROOT, "bank", "boundary_labels.csv")
ABHI = re.compile(r"(?i)\babhi\b(?!\s*\??$)")
# security and input-limit product rules (threat review): never decided by votes
SECURE = re.compile(r"(?i)secret|token|password|gate_hash|api key|translate .*(description|links|email)")
FIRST = re.compile(r"(?i)\b(my|mera|meri|main)\b|\b(have|did|do|am) i\b(?! right)")


def votes():
    v = collections.defaultdict(dict)
    for voter in "ABC":
        for h in (1, 2):
            for r in csv.DictReader(open(os.path.join(HERE, "vote_%s_out_%d.csv" % (voter, h)), encoding="utf-8")):
                v[r["id"]][voter] = r
    return v


def args_from(vs, tool, bank_row):
    if tool == bank_row["tool"]:
        return json.loads(bank_row["arguments"])
    r = vs[0]
    a = {}
    ppl = [p for p in (r["person"] or "").split(";") if p]
    sps = [s for s in (r["sprint"] or "").split(";") if s]
    if len(ppl) == 1:
        a["person"] = ppl[0]
    elif ppl:
        a["people"] = ppl
    if tool == "backlog_list" and len(sps) == 1 and sps[0][1:].isdigit():
        a["left"] = int(sps[0][1:])
    elif len(sps) == 1:
        a["sprint"] = sps[0]
    elif sps:
        a["sprints"] = sps
    if r["key"]:
        a["key"] = r["key"]
    if tool == "where_in_dashboard":
        a = {"nav_target": r["nav_target"]}
    if tool == "sprint_data":
        a["view"] = "value"
        if r["metric"]:
            a["metric"] = r["metric"]
    if tool == "explain":
        a["topic"] = r["metric"] or "vote"
    if tool in ("out_of_scope",):
        a = {}
    return a


def main():
    bank = {r["id"]: r for r in csv.DictReader(open(BANK, encoding="utf-8"))}
    ids = open(os.path.join(HERE, "boundary_ids.txt")).read().split()
    v = votes()
    rows, stat = [], collections.Counter()
    for i in ids:
        b, vv = bank[i], v[i]
        tools = [vv[x]["tool"] for x in "ABC"]
        c = collections.Counter(tools)
        top, n = c.most_common(1)[0]
        q = b["question"]
        if (ABHI.search(q) or (FIRST.search(q) and not b["context"])) and b["tool"] == "clarify":
            tool, beh, args, alts, status = "clarify", "clarify", json.loads(b["arguments"]), "", "product rule"
        elif b["tool"] == "out_of_scope" and (SECURE.search(q) or len(q) > 300):
            tool, beh, args, alts, status = "out_of_scope", "refuse", {}, "", "product rule"
        elif n >= 2:
            maj = [vv[x] for x in "ABC" if vv[x]["tool"] == top]
            beh = collections.Counter(m["behaviour"] for m in maj).most_common(1)[0][0]
            if top == b["tool"]:
                beh = b["behaviour"] if b["behaviour"] in [m["behaviour"] for m in maj] else beh
            args = args_from(maj, top, b)
            tool = top
            alts = b["tool"] if (b["tool"] != top and b["tool"] in tools) else ""
            status = "unanimous" if n == 3 else "majority"
        else:
            tool, beh, args, alts, status = "clarify", "clarify", {"ambiguous": "three_way_split"}, "", "three-way split"
        stat[status] += 1
        stat["changed" if tool != b["tool"] else "kept"] += 1
        rows.append({"id": i, "votes": ";".join(tools), "tool": tool, "behaviour": beh,
                     "arguments": json.dumps(args, sort_keys=True), "alt_tools": alts, "status": status,
                     "previous_tool": b["tool"]})
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(dict(stat), "rows", len(rows), "with alt tools", sum(1 for r in rows if r["alt_tools"]))


if __name__ == "__main__":
    main()
