"""Merge two copies of data/runs.json (the pull log) after two pulls saved at nearly the same time (25 Dec 2026).
Usage: merge_runs.py <target runs.json (main's copy, overwritten)> <other runs.json (this pull's copy)>
Every row from both copies is kept once (same time, trigger and run id = the same row), sorted by time. A row that exists in both keeps the version with more fields
(for example one that a backfill gave a run id)."""
import json, sys


def key(r):
    return (r.get("at"), r.get("trigger"), r.get("run"))


def merge(a, b):
    out = {}
    for r in list(a) + list(b):
        if not isinstance(r, dict) or not r.get("at"): continue
        k = key(r)
        if k not in out or len(r) > len(out[k]): out[k] = r
    return sorted(out.values(), key=lambda r: r["at"])


if __name__ == "__main__":
    tgt, other = sys.argv[1], sys.argv[2]
    with open(tgt) as f: a = json.load(f)
    with open(other) as f: b = json.load(f)
    with open(tgt, "w") as f: json.dump(merge(a, b), f, indent=1)
