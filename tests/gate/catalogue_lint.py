"""Catalogue lint (stage 0): duplicate Case IDs, test references that do not exist, cases with no Automated test and no 'manual' note, orphan tests (warning).
A reference is a test id (file::test or file::test[param]), a whole file (file.py), or 'manual...'. Uses one `pytest --collect-only` (about a second)."""
import collections, csv, os, pathlib, subprocess, sys

TESTS = pathlib.Path(__file__).resolve().parents[1]
CASES = TESTS / "qa_gate" / "cases.csv"


def collected():
    env = dict(os.environ); env.setdefault("DASH_PASSWORD", "x"); env["DASH_REAL"] = "1"
    p = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "."], cwd=TESTS, env=env, capture_output=True, text=True)
    return {l.strip() for l in p.stdout.splitlines() if "::" in l and not l.startswith(("ERROR", "FAILED"))}


def lint(rows=None, nodes=None):
    rows = rows if rows is not None else list(csv.DictReader(open(CASES, newline="")))
    nodes = nodes if nodes is not None else collected()
    funcs = {n.split("[")[0] for n in nodes}; files = {n.split("::")[0] for n in nodes}
    errors, warns = [], []
    for k, n in collections.Counter(r["Case ID"] for r in rows).items():
        if n > 1: errors.append(f"duplicate case id {k} ({n} rows)")
    named = set()
    for r in rows:
        t = (r.get("Automated test") or "").strip()
        if not t: errors.append(f"{r['Case ID']}: no automated test and no 'manual' note"); continue
        if t.lower().startswith("manual"): continue
        for x in (y.strip() for y in t.split(";") if y.strip()):
            named.add(x)
            if x not in nodes and x not in funcs and x not in files: errors.append(f"{r['Case ID']}: test not found: {x}")
    refd_files = {x.split("::")[0] for x in named}
    for f in sorted(files - refd_files):
        if f.startswith(("gate/", "qa_gate/")): continue
        warns.append(f"orphan test file (no case names it): {f}")
    return errors, warns


if __name__ == "__main__":
    e, w = lint()
    for x in e: print("ERROR", x)
    print(f"{len(w)} warning(s) (orphan test files){'' if not w else ': ' + ', '.join(w[:4]) + ' ...'}")
    sys.exit(1 if e else 0)
