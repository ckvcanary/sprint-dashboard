"""Draw the blind 20% label-audit sample from bank.csv (labels removed).

Writes audit/sample_ids.txt and audit/blind_<n>.csv (id, question, context) in 3 chunks.
"""
import csv
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "..", "bank", "bank.csv")
SEED = 1224
CHUNKS = 3


def main(frac=0.2, tag="", chunks=CHUNKS):
    rows = list(csv.DictReader(open(BANK, encoding="utf-8")))
    k = round(frac * len(rows))
    if tag:  # a later round draws only rows that no earlier round has seen
        seen = set()
        for f in os.listdir(HERE):
            if f.startswith("sample_ids") and f != "sample_ids%s.txt" % tag:
                seen |= set(open(os.path.join(HERE, f)).read().split())
        rows = [r for r in rows if r["id"] not in seen]
    rnd = random.Random(SEED + len(tag))
    sample = sorted(rnd.sample(rows, k), key=lambda r: r["id"])
    rnd.shuffle(sample)  # chunks are not ordered by category
    open(os.path.join(HERE, "sample_ids%s.txt" % tag), "w").write("\n".join(r["id"] for r in sample) + "\n")
    for c in range(chunks):
        part = sample[c::chunks]
        with open(os.path.join(HERE, "blind%s_%d.csv" % (tag, c + 1)), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "question", "context"])
            for r in part:
                w.writerow([r["id"], r["question"], r["context"]])
    print(k, "rows sampled into", chunks, "chunks")


if __name__ == "__main__":
    main(frac=float(sys.argv[2]) if len(sys.argv) > 2 else 0.2, tag=sys.argv[1] if len(sys.argv) > 1 else "",
         chunks=int(sys.argv[3]) if len(sys.argv) > 3 else CHUNKS)
