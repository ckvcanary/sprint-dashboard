"""Boundary rows for the majority-vote labelling (coordinator decision (b), 24 Dec 2026).

Boundary = every row any taxonomy-v3 blind round disagreed on (tool), plus the rows of the
same paraphrase groups and templates (skeletons), plus the clusters named in the CP0
report: false premises about rules, sprint-goal and verdict questions, predictions,
'abhi', and fragments of one or two words that a round disagreed on.
Writes audit/boundary_ids.txt and audit/boundary_<k>.csv (two halves, for two voters each
of three vote sets).
"""
import collections
import csv
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "..", "bank", "bank.csv")
CLUSTER = re.compile(r"(?i)\babhi\b|sprint goal|verdict|\bwill (we|\w+( \w+)?) (finish|make it)|predict|just say yes|"
                     r"everyone knows|am i right|^confirm:|, right\??$")


def bank_tools(path=BANK):
    return {r["id"]: r for r in csv.DictReader(open(path, encoding="utf-8"))}


def boundary_ids(b, relabel_glob=os.path.join(HERE, "relabel_v3*_*.csv")):
    dis = set()
    for f in sorted(glob.glob(relabel_glob)):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r["id"] in b and r["tool"] != b[r["id"]]["tool"]:
                dis.add(r["id"])
    grp, sk = collections.defaultdict(set), collections.defaultdict(set)
    for i, r in b.items():
        grp[r["group_id"]].add(i)
        sk[r["skeleton"]].add(i)
    out = set(dis)
    for i in dis:
        out |= grp[b[i]["group_id"]] | sk[b[i]["skeleton"]]
    out |= {i for i, r in b.items() if CLUSTER.search(r["question"])}
    return sorted(out), sorted(dis)


def main():
    b = bank_tools()
    ids, dis = boundary_ids(b)
    open(os.path.join(HERE, "boundary_ids.txt"), "w").write("\n".join(ids) + "\n")
    open(os.path.join(HERE, "boundary_disagreed_ids.txt"), "w").write("\n".join(dis) + "\n")
    half = (len(ids) + 1) // 2
    for k, part in enumerate((ids[:half], ids[half:]), 1):
        with open(os.path.join(HERE, "boundary_%d.csv" % k), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "question", "context"])
            for i in part:
                w.writerow([i, b[i]["question"], b[i]["context"]])
    print(len(ids), "boundary rows;", len(dis), "disagreed in a v3 round")


if __name__ == "__main__":
    main()
