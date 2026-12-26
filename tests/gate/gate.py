"""The unified gate engine. Use tests/gate.sh. Stages: lint+risk -> build -> tests (one pytest session) -> case check -> baseline diff -> obligations -> verdict.
The last line printed is exactly SAFE TO DEPLOY or DO NOT DEPLOY."""
import argparse, json, os, pathlib, subprocess, sys, time, datetime as dt
HERE = pathlib.Path(__file__).resolve().parent
TESTS = HERE.parent; ROOT = TESTS.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(TESTS))
import impact, risk, catalogue_lint, baseline, obligations, classes   # noqa: E402

PY = os.environ.get("PYTHON", sys.executable)
HIST = ROOT.parent / "state" / "gate" / "history.jsonl"
BUDGET = {"quick": 300, "full": 1200}


def sh(cmd, env=None, cwd=TESTS):
    return subprocess.run(cmd, cwd=cwd, env=env).returncode


def main():
    ap = argparse.ArgumentParser(); g = ap.add_mutually_exclusive_group()
    g.add_argument("--quick", action="store_true"); g.add_argument("--full", action="store_true")
    ap.add_argument("--explain", action="store_true"); ap.add_argument("--live", action="store_true"); ap.add_argument("--strict", action="store_true")
    ap.add_argument("--accept", metavar="REASON"); ap.add_argument("--jobs", type=int, default=int(os.environ.get("GATE_JOBS", "1")))
    a = ap.parse_args(); t0 = time.time(); stages = []
    def stage(name, ok, note=""): stages.append((name, ok, note, round(time.time() - t0)))
    if a.accept:
        cid, n, k = baseline.accept(a.accept); impact.stamp_green(); print(f"baseline recorded: {cid}, {n} facts, {k} declared changes"); return 0
    im = impact.analyse(); tier = "quick" if a.quick else "full" if (a.full or im["tier"] == "full") else "quick"
    if a.explain:
        print(f"tier {tier} (impact says {im['tier']}, source {im['source']})"); [print("  " + r) for r in im["reasons"][:25]]; print("  pages:", ", ".join(im["pages"]) or "none"); print("  extra test files:", im["tests"] or "none"); return 0
    print(f"Gate tier: {tier} (budget {BUDGET[tier] // 60} min). Pages in scope: {len(im['pages'])}")
    since = time.time()
    print("0. Catalogue lint, risk checks, model check")
    e, w = catalogue_lint.lint(); [print("  ERROR", x) for x in e]; stage("Catalogue lint", not e, f"{len(w)} orphan warnings")
    rk = risk.run(); [print("  RISK", n, ":", x) for n, x in rk if x]; stage("Risk checks", not any(x for _, x in rk), f"{len(rk)} checks")
    me = obligations.model_check(); [print("  ", x) for x in me]; stage("App model matches template tabs", not me)
    print("1. Build"); stage("Build", sh([PY, "scripts/build.py"], cwd=ROOT) == 0)
    env = dict(os.environ); env.setdefault("DASH_PASSWORD", "x"); signin = "DASH_PASSWORD" in os.environ and os.environ["DASH_PASSWORD"] != "x"
    env["DASH_REAL"] = "1"; env["FUZZ_N"] = env.get("FUZZ_N", "600"); env["GATE_TIER"] = tier
    if tier == "quick" and im["pages"] and set(im["pages"]) != set(impact.ALL_PAGES): env["GATE_PAGES"] = ",".join(im["pages"])
    if a.strict: env["GATE_STRICT"] = "1"
    xml = str(TESTS / "qa_gate" / ("results.xml" if tier == "full" else "results_quick.xml"))
    base = [PY, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--timeout", env.get("GATE_TIMEOUT", "900"), f"--junitxml={xml}", "-o", "junit_family=xunit1"]
    if a.jobs > 1: base += ["-n", str(a.jobs)]
    if not signin:
        sys.path.insert(0, str(TESTS / "qa_gate")); import run_gate as rg
        base += ["-k", "not (" + " or ".join(sorted({t.split("::")[1] for t in rg.needs_password()})) + ")"]
    if tier == "full": targets = ["."]
    else:
        base += ["--session-timeout", str(int(BUDGET["quick"] * 0.8))]
        targets = ["gate/test_gate_selfcheck.py", "gate/test_gate_engine.py", "gate/test_gate_matrix.py"] + [t for t in im["tests"] if (TESTS / t).exists()]
    print(f"2. Tests: {' '.join(targets)}")
    rc = sh(base + targets, env=env); note = "sign-in tests skipped" if not signin else ""
    if rc != 0 and tier == "full":
        flaky, still = rerun_failures(xml, env, a)
        if flaky: note = (note + "; " if note else "") + f"{len(flaky)} flaky (failed in the parallel run, passed alone): " + ", ".join(flaky[:6])
        rc = 1 if still else 0
        if still: note = (note + "; " if note else "") + f"{len(still)} still failing alone"
    stage("Tests (one pytest session)", rc == 0, note)
    if tier == "full":
        print("3. QA gate: every case in cases.csv against that run"); stage("Case check", sh([PY, "qa_gate/run_gate.py", "--no-run"], env=env) == 0)
    d = baseline.diff(); print("4. Baseline:", d["status"], "| same input:", d["same_input"], "| changed", len(d["changed"]), "unmatched", len(d["unmatched"]))
    stage("Regression baseline", d["status"] in ("identical", "data changed", "no baseline"), d["status"] + (" (run tests/gate.sh --accept 'reason' once to record it)" if d["status"] == "no baseline" else ""))
    oe, info = obligations.run(since, pages=im["pages"] if tier == "quick" and im["pages"] else None, widths=[390, 1440] if tier == "quick" else None)
    [print("  OBLIGATION", x) for x in oe[:15]]; stage("Coverage obligations + vacuity guard", not oe, f"{info['generated_cases']} generated checks")
    findings = []
    for f in sorted((HERE / ".run").glob("cov-*.json")):
        if f.stat().st_mtime >= since: findings += json.loads(f.read_text())["findings"]
    import yaml; known = {k["fp"] if isinstance(k, dict) else k for k in (yaml.safe_load((HERE / "known_findings.yml").read_text()).get("known") or [])}
    newf = [x for x in findings if x["fp"] not in known]; stage("Rule-audit findings", not newf and (not a.strict or not findings), f"{len(findings)} found, {len(findings) - len(newf)} known")
    if a.live:
        for nm, c in (("Live Burndown audit", [PY, "audit_burndown.py", "https://sprint-dashboard-umber.vercel.app"]), ("Live smoke", [PY, "live_smoke.py", "https://sprint-dashboard-umber.vercel.app"]), ("Pull proof audit", [PY, "audit_pulls.py"])): stage(nm, sh(c) == 0)
    el = round(time.time() - t0); over = el > BUDGET[tier]
    print("\nSummary:"); [print(f"  {'PASS' if ok else 'FAIL'}  {n}{' (' + note + ')' if note else ''}  [{t}s]") for n, ok, note, t in stages]
    print(f"  tier {tier}, {el}s of {BUDGET[tier]}s budget{' (OVER BUDGET)' if over else ''}; stubs: {len(classes.stubs())} bug classes without an audit yet; known findings: {len(findings) - len(newf)}")
    ok = all(s[1] for s in stages) and not (tier == "quick" and el > BUDGET[tier] * 1.5)
    try:
        HIST.parent.mkdir(parents=True, exist_ok=True); open(HIST, "a").write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "tier": tier, "seconds": el, "ok": ok, "failed": [s[0] for s in stages if not s[1]]}) + "\n")
    except Exception: pass
    if ok and tier == "full": impact.stamp_green()
    print("SAFE TO DEPLOY" if ok else "DO NOT DEPLOY"); return 0 if ok else 1


def rerun_failures(xml, env, a):
    """A test that fails in the parallel run is run again ALONE. Passed alone = flaky (reported loudly, written to state/gate/flaky.jsonl and cleared in the junit file so the case check
    sees it as passed); failed alone = a real failure. Never silent: the summary names every flaky test (26 Dec 2026; a loaded machine made timing tests fail at random)."""
    import xml.etree.ElementTree as ET
    tree = ET.parse(xml); root = tree.getroot(); bad = {}
    for tc in root.iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            cls = tc.get("classname", ""); bad[(cls, tc.get("name"))] = tc
    if not bad: return [], []
    ids = [cls.replace(".", "/") + ".py::" + nm for cls, nm in bad]
    rx = str(pathlib.Path(xml).with_name("results_rerun.xml"))
    print(f"2b. {len(ids)} failed in the parallel run: running each again alone")
    sh([PY, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--timeout", env.get("GATE_TIMEOUT", "900"), f"--junitxml={rx}", "-o", "junit_family=xunit1"] + ids, env=env)
    ok_again = set()
    try:
        for tc in ET.parse(rx).getroot().iter("testcase"):
            if tc.find("failure") is None and tc.find("error") is None and tc.find("skipped") is None: ok_again.add((tc.get("classname", ""), tc.get("name")))
    except Exception: pass
    flaky, still = [], []
    for k, tc in bad.items():
        if k in ok_again:
            for ch in list(tc):
                if ch.tag in ("failure", "error"): tc.remove(ch)
            flaky.append(k[1])
        else: still.append(k[1])
    tree.write(xml)
    try:
        HIST.parent.mkdir(parents=True, exist_ok=True)
        with open(HIST.parent / "flaky.jsonl", "a") as f:
            for n in flaky: f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "test": n, "result": "passed alone"}) + "\n")
    except Exception: pass
    return flaky, still


if __name__ == "__main__": sys.exit(main())
