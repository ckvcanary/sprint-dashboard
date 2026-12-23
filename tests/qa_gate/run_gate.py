#!/usr/bin/env python3
"""QA testing gate for the sprint dashboard.

Reads tests/qa_gate/cases.csv (the catalogue of test cases, the source of truth), runs every automated test the selected cases name in ONE pytest
invocation (results collected with --junitxml), fills a Status per case, writes tests/qa_gate/results.csv, refreshes the Excel matrix and prints
GATE PASSED or GATE FAILED.

  python3 tests/qa_gate/run_gate.py                 every case
  python3 tests/qa_gate/run_gate.py --quick         P0 cases only
  python3 tests/qa_gate/run_gate.py --area CAP      one area, by case prefix (CAP) or by area name ("Capacity"); repeat or comma-separate for more
  python3 tests/qa_gate/run_gate.py --no-run        only check the catalogue (every test id exists) and rewrite the outputs from the last run

Status per case: PASS, FAIL, SKIPPED, NOT RUN, MANUAL (and NOT PRESENT for an optional test file another agent has not written yet).
The gate FAILS when any selected P0 or P1 case is FAIL or NOT RUN, or when any test id named in the catalogue does not exist.
Tests that need the real team password are reported as SKIPPED (never as passed) unless DASH_PASSWORD holds the real password.
No test in the gate talks to Jira or the live site; test_live_site.py is never referenced."""
import argparse, ast, collections, csv, datetime as dt, os, pathlib, re, subprocess, sys, xml.etree.ElementTree as ET

GATE = pathlib.Path(__file__).resolve().parent
TESTS = GATE.parent
ROOT = TESTS.parent
CASES = GATE / "cases.csv"
RESULTS = GATE / "results.csv"
JUNIT = GATE / "results.xml"
LOG = GATE / "last_run.log"
EXCEL = ROOT.parent / "reports" / "Audits_and_Checks" / "QA_Gate_Test_Matrix.xlsx"
STATUSES = ["PASS", "FAIL", "SKIPPED", "NOT RUN", "MANUAL", "NOT PRESENT"]
BLOCKING = ("P0", "P1")


# ---------------------------------------------------------------- catalogue
def load_cases(path=CASES):
    with open(path, newline="") as f: rows = list(csv.DictReader(f))
    ids = [r["Case ID"] for r in rows]
    dup = [k for k, n in collections.Counter(ids).items() if n > 1]
    if dup: sys.exit(f"cases.csv has duplicate Case IDs: {dup}")
    return rows


def refs(case):
    t = (case.get("Automated test") or "").strip()
    if not t or t.lower().startswith("manual"): return []
    return [x.strip() for x in t.split(";") if x.strip()]


def selected(case, args):
    if args.quick and case["Priority"] != "P0": return False
    if args.area:
        want = {a.strip().lower() for x in args.area for a in x.split(",") if a.strip()}
        return case["Case ID"].split("-")[0].lower() in want or case["Area"].lower() in want
    return True


# ---------------------------------------------------------------- what pytest knows
def env_for_run():
    env = dict(os.environ)
    env.setdefault("DASH_PASSWORD", "x")
    env["DASH_REAL"] = "1"            # the real-data checks of tests/predeploy.sh are part of the gate
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def collect():
    """every collected node id (with parameters) and the function-level ids, from one --collect-only run"""
    p = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "."], cwd=TESTS, env=env_for_run(), capture_output=True, text=True)
    full = {l.strip() for l in p.stdout.splitlines() if "::" in l and not l.startswith(("ERROR", "FAILED"))}
    errors = [l for l in p.stdout.splitlines() if l.startswith("ERROR")]
    return full, {x.split("[")[0] for x in full}, errors


def needs_password():
    """test functions that type the real team password (directly or through a helper in the same file)"""
    out = set()
    for f in list(TESTS.glob("test_*.py")) + list(GATE.glob("test_*.py")):
        try: tree = ast.parse(f.read_text())
        except SyntaxError: continue
        rel = f.relative_to(TESTS).as_posix()
        uses = lambda node: any(isinstance(n, ast.Name) and n.id == "PASSWORD" for n in ast.walk(node))
        helpers = {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("test_") and uses(n)}
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                calls = {c.func.id for c in ast.walk(n) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
                if uses(n) or calls & helpers: out.add(f"{rel}::{n.name}")
    return out


def real_password():
    pw = os.environ.get("DASH_PASSWORD")
    return bool(pw) and pw != "x"


# ---------------------------------------------------------------- junit
def parse_junit(path=JUNIT):
    res = {}
    if not path.exists(): return res
    for tc in ET.parse(path).getroot().iter("testcase"):
        cls, name = tc.get("classname", ""), tc.get("name", "")
        key = cls.replace(".", "/") + ".py::" + name
        st, msg = "PASS", ""
        for child in tc:
            if child.tag in ("failure", "error"): st, msg = "FAIL", (child.get("message") or child.text or "").strip()
            elif child.tag == "skipped" and st != "FAIL": st, msg = "SKIPPED", (child.get("message") or "").strip()
        if key in res and res[key][0] == "FAIL": continue          # setup error and call failure of one test: keep the failure
        res[key] = (st, one_line(msg))
    return res


def one_line(msg):
    m = re.sub(r"\s+", " ", msg or "").strip()
    m = re.sub(r"^(AssertionError|assert)\s*:?\s*", "", m)
    return m[:220]


def outcomes_for(ref, res):
    if "[" in ref: return [res[ref]] if ref in res else []
    return [v for k, v in res.items() if k == ref or k.startswith(ref + "[")]


# ---------------------------------------------------------------- the run
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="P0 cases only")
    ap.add_argument("--area", action="append", default=[], help="case prefix (CAP) or area name; repeat or comma-separate")
    ap.add_argument("--no-run", action="store_true", help="do not run pytest; check ids and rebuild the outputs from the last results.xml")
    ap.add_argument("--excel", default=str(EXCEL), help="where to write the Excel matrix")
    args = ap.parse_args(argv)

    cases = load_cases()
    full, funcs, coll_err = collect()
    pw_tests = set() if real_password() else needs_password()

    # optional files written by other agents: a bare file name stands for every test in it
    for c in cases:
        r = refs(c)
        if len(r) == 1 and "::" not in r[0]:
            c["_optional"] = r[0]
            c["_refs"] = sorted(x for x in funcs if x.startswith(r[0] + "::")) if (TESTS / r[0]).exists() else None
        else:
            c["_refs"] = r

    sel = [c for c in cases if selected(c, args)]
    missing = collections.defaultdict(list)
    to_run = []
    for c in sel:
        for ref in (c["_refs"] or []):
            fn = ref.split("[")[0]
            if (ref not in full) if "[" in ref else (fn not in funcs): missing[c["Case ID"]].append(ref); continue
            if fn in pw_tests: continue
            to_run.append(fn)
    to_run = sorted(set(to_run))

    started = dt.datetime.now()
    if not args.no_run and to_run:
        if JUNIT.exists(): JUNIT.unlink()
        print(f"Running {len(to_run)} test functions for {len(sel)} cases (one pytest run). Log: {LOG}")
        cmd = [sys.executable, "-m", "pytest", *to_run, "-q", "--tb=line", "-rN", "-p", "no:cacheprovider", f"--junitxml={JUNIT}", "-o", "junit_family=xunit1"]
        with open(LOG, "w") as log:
            p = subprocess.run(cmd, cwd=TESTS, env=env_for_run(), stdout=log, stderr=subprocess.STDOUT)
        tail = LOG.read_text().strip().splitlines()[-1:] if LOG.exists() else []
        print("pytest:", tail[0] if tail else f"exit code {p.returncode}")
    res = parse_junit()

    # ---------------------------------------------------------------- status per case
    for c in cases:
        c["Status"], c["Reason"] = "NOT RUN", "not selected in this run" if c not in sel else ""
        if c not in sel: continue
        if not refs(c): c["Status"], c["Reason"] = "MANUAL", "manual steps in the Steps column"; continue
        if c.get("_optional") and c["_refs"] is None: c["Status"], c["Reason"] = "NOT PRESENT", f"{c['_optional']} does not exist yet"; continue
        if c["Case ID"] in missing: c["Status"], c["Reason"] = "FAIL", "test id not found: " + "; ".join(missing[c["Case ID"]]); continue
        if c.get("_optional") and not c["_refs"]: c["Status"], c["Reason"] = "FAIL", f"{c['_optional']} has no tests"; continue
        sts, why, pw_skip = [], [], False
        for ref in c["_refs"]:
            if ref.split("[")[0] in pw_tests: sts.append("SKIPPED"); pw_skip = True; continue
            got = outcomes_for(ref, res)
            if not got: sts.append("NOT RUN"); why.append(f"{ref}: no result"); continue
            for st, msg in got:
                sts.append(st)
                if st == "FAIL": why.append(f"{ref.split('::')[-1]}: {msg}")
        if "FAIL" in sts: c["Status"] = "FAIL"
        elif "NOT RUN" in sts: c["Status"] = "NOT RUN"
        elif pw_skip: c["Status"], why = "SKIPPED", ["needs the real team password (set DASH_PASSWORD)"]
        elif all(s == "SKIPPED" for s in sts): c["Status"] = "SKIPPED"; why = [m for r_ in c["_refs"] for s, m in outcomes_for(r_, res) if s == "SKIPPED"][:1]
        else:
            c["Status"] = "PASS"
            n = sts.count("SKIPPED")
            if n: why = [f"{n} of {len(sts)} test runs skipped"]
        c["Reason"] = " | ".join(why)[:400]

    write_results(cases)
    try: write_excel(cases, pathlib.Path(args.excel), started, args)
    except Exception as e: print(f"Excel not written: {e}")

    # ---------------------------------------------------------------- summary
    fails = [c for c in sel if c["Status"] == "FAIL"]
    blocking = [c for c in sel if c["Priority"] in BLOCKING and c["Status"] in ("FAIL", "NOT RUN")]
    print_summary(sel, coll_err)
    if missing: print(f"\nTest ids named in the catalogue that do not exist: {sum(len(v) for v in missing.values())} (cases {', '.join(sorted(missing))})")
    if fails:
        print(f"\nFAIL ({len(fails)}):")
        for c in fails: print(f"  {c['Case ID']:<9} {c['Priority']}  {c['Title'][:70]}\n            {c['Reason'][:300]}")
    ok = not blocking and not missing
    print("\nGATE PASSED" if ok else f"\nGATE FAILED: {len(blocking)} P0/P1 case(s) failed or did not run" + (", and some test ids do not exist" if missing else ""))
    return 0 if ok else 1


def write_results(cases):
    head = [k for k in cases[0].keys() if not k.startswith("_") and k not in ("Status", "Reason")]
    head = head[:head.index("Notes")] + ["Status", "Reason", "Notes"] if "Notes" in head else head + ["Status", "Reason"]
    with open(RESULTS, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, extrasaction="ignore"); w.writeheader(); w.writerows(cases)


def print_summary(sel, coll_err):
    cols = ["PASS", "FAIL", "SKIPPED", "NOT RUN", "MANUAL", "NOT PRESENT"]
    by = collections.defaultdict(collections.Counter)
    for c in sel: by[c["Area"]][c["Status"]] += 1
    w = max(len(a) for a in by) + 2
    print("\n" + "Area".ljust(w) + "".join(x.rjust(9) for x in ["Cases"] + ["Pass", "Fail", "Skip", "NotRun", "Manual", "NoFile"]))
    tot = collections.Counter()
    for a in sorted(by):
        n = sum(by[a].values()); tot.update(by[a])
        print(a.ljust(w) + str(n).rjust(9) + "".join(str(by[a][s]).rjust(9) for s in cols))
    print("Total".ljust(w) + str(sum(tot.values())).rjust(9) + "".join(str(tot[s]).rjust(9) for s in cols))
    pr = collections.defaultdict(collections.Counter)
    for c in sel: pr[c["Priority"]][c["Status"]] += 1
    print("\n" + "Priority".ljust(w) + "".join(x.rjust(9) for x in ["Cases", "Pass", "Fail", "Skip", "NotRun", "Manual", "NoFile"]))
    for p in sorted(pr): print(p.ljust(w) + str(sum(pr[p].values())).rjust(9) + "".join(str(pr[p][s]).rjust(9) for s in cols))
    auto = sum(1 for c in sel if refs(c)); print(f"\nAutomated: {auto} of {len(sel)} cases ({auto / max(1, len(sel)) * 100:.1f}%); manual: {len(sel) - auto}")
    if coll_err: print("Collection errors (a test file could not be imported):\n  " + "\n  ".join(coll_err[:10]))


# ---------------------------------------------------------------- Excel (CLAUDE.md section 9 conventions)
def write_excel(cases, path, started, args):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    path.parent.mkdir(parents=True, exist_ok=True)
    NAVY, GREY = "1F4E78", "BFBFBF"
    FILL = {"PASS": "D8E4BC", "FAIL": "F2B8B5", "SKIPPED": "E7E6E6", "NOT RUN": "D9D9D9", "MANUAL": "EDEDED", "NOT PRESENT": "EDEDED"}
    thin = Side(style="thin", color=GREY); border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hfont, bfont = Font(name="Arial", size=10, bold=True, color="FFFFFF"), Font(name="Arial", size=9, color="1F2E3D")
    hfill = PatternFill("solid", fgColor=NAVY)
    top = Alignment(vertical="top", wrap_text=True); center = Alignment(vertical="top", horizontal="center", wrap_text=True)
    head = ["Case ID", "Area", "Feature", "Level", "Priority", "Title", "Preconditions and data", "Steps", "Expected result",
            "Laptop light", "Laptop dark", "Phone light", "Phone dark", "Tablet", "Automated test", "Status", "Reason", "Notes"]
    CAP = {"Case ID": 10, "Area": 20, "Feature": 18, "Level": 13, "Priority": 8, "Title": 44, "Preconditions and data": 34, "Steps": 30, "Expected result": 50,
           "Laptop light": 8, "Laptop dark": 8, "Phone light": 8, "Phone dark": 8, "Tablet": 8, "Automated test": 52, "Status": 11, "Reason": 40, "Notes": 30}

    wb = Workbook(); ws = wb.active; ws.title = "Matrix"; ws.sheet_view.showGridLines = False
    ws.append(head)
    for c in cases:
        auto = c.get("Automated test", "")
        ws.append([c.get(h, "") if h != "Automated test" else auto.replace("; ", ";\n") for h in head])
    widths = {}
    for i, h in enumerate(head, 1):
        longest = max([len(h)] + [max((len(x) for x in str(ws.cell(r, i).value or "").split("\n")), default=0) for r in range(2, ws.max_row + 1)])
        widths[h] = max(len(h) * 0.9 + 2, min(CAP[h], longest + 2))
        ws.column_dimensions[get_column_letter(i)].width = widths[h]
    for cell in ws[1]: cell.font, cell.fill, cell.alignment, cell.border = hfont, hfill, center, border
    ws.row_dimensions[1].height = 2 * 13 + 4
    status_col = head.index("Status") + 1
    for r in range(2, ws.max_row + 1):
        lines = 1
        for i, h in enumerate(head, 1):
            cell = ws.cell(r, i); cell.font, cell.border = bfont, border
            cell.alignment = center if h in ("Priority", "Laptop light", "Laptop dark", "Phone light", "Phone dark", "Tablet", "Status", "Level") else top
            v = str(cell.value or "")
            per = max(1, int(widths[h] * 1.05))           # characters per line at Arial 9 in this width, rounded down to stay safe
            lines = max(lines, sum(max(1, -(-len(seg) // per)) for seg in v.split("\n")))
            if h in ("Laptop light", "Laptop dark", "Phone light", "Phone dark", "Tablet") and v == "Y": cell.fill = PatternFill("solid", fgColor="DCE6F1")
        st = ws.cell(r, status_col).value
        if st in FILL: ws.cell(r, status_col).fill = PatternFill("solid", fgColor=FILL[st])
        ws.row_dimensions[r].height = min(409, lines * 12 + 4)
    ws.freeze_panes = "B2"; ws.auto_filter.ref = ws.dimensions

    # Summary: live COUNTIFS on the Matrix sheet
    sm = wb.create_sheet("Summary", 0); sm.sheet_view.showGridLines = False
    n = ws.max_row; AREA, PRIO, LEVEL, STAT = (f"Matrix!${get_column_letter(head.index(h) + 1)}$2:${get_column_letter(head.index(h) + 1)}${n}" for h in ("Area", "Priority", "Level", "Status"))
    sel_note = "all cases" if not (args.quick or args.area) else ("P0 cases" if args.quick else "") + (" in " + ", ".join(args.area) if args.area else "")
    sm["A1"] = "QA gate: sprint dashboard"; sm["A1"].font = Font(name="Arial", size=13, bold=True, color=NAVY)
    sm["A2"] = f"Run {started:%d %b %Y, %H:%M} (local time), {sel_note}. Counts below are live formulas on the Matrix sheet."; sm["A2"].font = Font(name="Arial", size=9, color="4A5B6C")
    blocking = sum(1 for c in cases if c["Priority"] in BLOCKING and c["Status"] in ("FAIL", "NOT RUN") and c.get("Reason") != "not selected in this run")
    sm["A3"] = "GATE PASSED" if blocking == 0 and not any(c["Reason"].startswith("test id not found") for c in cases) else "GATE FAILED"
    sm["A3"].font = Font(name="Arial", size=11, bold=True, color="FFFFFF"); sm["A3"].fill = PatternFill("solid", fgColor="4F7A28" if sm["A3"].value == "GATE PASSED" else "9C2B23")
    cols = STATUSES

    def block(r0, title, rng, keys):
        sm.cell(r0, 1, title)
        for j, h in enumerate(["Cases"] + cols, 2): sm.cell(r0, j, h)
        for j in range(1, len(cols) + 3):
            c = sm.cell(r0, j); c.font, c.fill, c.alignment, c.border = hfont, hfill, center, border
        for i, k in enumerate(keys, 1):
            r = r0 + i; sm.cell(r, 1, k)
            sm.cell(r, 2, f'=COUNTIF({rng},$A{r})')
            for j, s in enumerate(cols, 3): sm.cell(r, j, f'=COUNTIFS({rng},$A{r},{STAT},"{s}")')
            for j in range(1, len(cols) + 3):
                c = sm.cell(r, j); c.font, c.border = bfont, border; c.alignment = top if j == 1 else center
                if i % 2 == 0: c.fill = PatternFill("solid", fgColor="F3F7FE")
        r = r0 + len(keys) + 1; sm.cell(r, 1, "Total")
        for j in range(2, len(cols) + 3):
            L = get_column_letter(j); sm.cell(r, j, f"=SUM({L}{r0 + 1}:{L}{r - 1})")
        for j in range(1, len(cols) + 3):
            c = sm.cell(r, j); c.font, c.border, c.alignment = Font(name="Arial", size=9, bold=True), border, (top if j == 1 else center); c.fill = PatternFill("solid", fgColor="E8F0FC")
        return r + 2

    r = block(5, "Area", AREA, sorted({c["Area"] for c in cases}))
    r = block(r, "Priority", PRIO, ["P0", "P1", "P2"])
    r = block(r, "Level", LEVEL, ["Unit", "Component", "Integration", "End-to-end flow", "Visual", "Security", "Performance", "Data integrity"])
    sm.column_dimensions["A"].width = max(len(c["Area"]) for c in cases) + 4
    for j in range(2, len(cols) + 3): sm.column_dimensions[get_column_letter(j)].width = 12
    sm.freeze_panes = "A5"

    # Failures sheet: what to fix
    fs = wb.create_sheet("Failures"); fs.sheet_view.showGridLines = False
    fh = ["Case ID", "Priority", "Area", "Title", "Automated test", "Reason"]; fw = [10, 8, 22, 50, 60, 80]
    fs.append(fh)
    for c in cases:
        if c["Status"] == "FAIL": fs.append([c["Case ID"], c["Priority"], c["Area"], c["Title"], c["Automated test"].replace("; ", ";\n"), c["Reason"]])
    for j, w in enumerate(fw, 1): fs.column_dimensions[get_column_letter(j)].width = w
    for cell in fs[1]: cell.font, cell.fill, cell.alignment, cell.border = hfont, hfill, center, border
    for rr in range(2, fs.max_row + 1):
        lines = 1
        for j in range(1, len(fh) + 1):
            c = fs.cell(rr, j); c.font, c.border, c.alignment = bfont, border, top
            lines = max(lines, sum(max(1, -(-len(seg) // int(fw[j - 1] * 1.05))) for seg in str(c.value or "").split("\n")))
        fs.row_dimensions[rr].height = min(409, lines * 12 + 4)
    fs.freeze_panes = "A2"
    wb.save(path)
    print(f"Excel matrix: {path}")


if __name__ == "__main__":
    sys.exit(main())
