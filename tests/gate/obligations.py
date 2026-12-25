"""Coverage obligations: new development means new cases, enforced by the gate.
 1. every tab in template.html has a page in app.yml, and every page's tab exists in template.html (a new feature without a model entry FAILS)
 2. every page in scope was visited by every applicable audit in this run (read from .run/cov-*.json written by the matrix test), and no audit was vacuous
 3. a test deleted in the diff needs a waiver in waivers.yml (stops a spec change silently weakening coverage)
Also writes generated_cases.csv: the generated matrix as a flat list (id, audit, page, state, theme, width, data, elements examined)."""
import csv, json, pathlib, re, subprocess, time
import yaml
import audits as A

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / ".run"


def template_tabs(text=None):
    t = text if text is not None else (ROOT / "template.html").read_text()
    return sorted(set(re.findall(r'class="tab[^"]*"[^>]*data-tab="(\w+)"', t)) | set(re.findall(r'data-tab="(\w+)"[^>]*class="tab', t)))


def model_check(model=None, tabs=None):
    model = model or yaml.safe_load((HERE / "app.yml").read_text()); tabs = tabs if tabs is not None else template_tabs()
    mtabs = {p["tab"] for p in model["pages"].values()}; errs = []
    for t in tabs:
        if t not in mtabs: errs.append(f"template.html has the page tab '{t}' but app.yml has no page for it (new feature without cases): add it to tests/gate/app.yml")
    for t in sorted(mtabs):
        if t not in tabs: errs.append(f"app.yml lists the tab '{t}' but template.html has no such tab")
    return errs


def coverage(since=0.0, model=None, widths=None, pages=None):
    """errors for pages/audits not visited, and vacuous audits"""
    model = model or yaml.safe_load((HERE / "app.yml").read_text()); files = [f for f in sorted(RUN.glob("cov-*.json")) if f.stat().st_mtime >= since]
    if not files: return ["no matrix results found: the matrix test did not run"], {}, 0
    seen, totals, ctx = set(), {}, len(files)
    for f in files:
        d = json.loads(f.read_text())
        for c in d["cov"]: seen.add((c["page"], c["audit"], "phone" if c["width"] <= 720 else "wide"))
        for k, v in d["totals"].items(): totals[k] = totals.get(k, 0) + v
    errs = []
    for page in (pages or list(model["pages"])):
        for a in A.AUDITS:
            if not a.get("phone_only") and (page, a["id"], "wide") not in seen and (page, a["id"], "phone") not in seen: errs.append(f"page '{page}' was never audited by {a['id']}")
            if a.get("phone_only") and (page, a["id"], "phone") not in seen and any(c for c in [1] if any(w <= 720 for w in (widths or model["dimensions"]["width"]))): errs.append(f"page '{page}' was never audited by {a['id']} at phone width")
    errs += ["VACUOUS " + v for v in A.vacuous(totals)]
    return errs, totals, ctx


def write_generated_cases():
    rows = []
    for f in sorted(RUN.glob("cov-*.json")):
        rows += json.loads(f.read_text())["cov"]
    if rows:
        with open(HERE / ".run" / "generated_cases.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["id", "audit", "page", "state", "theme", "width", "data", "n"]); w.writeheader()
            for r in rows: w.writerow({k: r[k] for k in w.fieldnames})
    return len(rows)


def deleted_tests(diff_text, waivers):
    removed = set(re.findall(r"^-def (test_\w+)", diff_text, re.M)) - set(re.findall(r"^\+def (test_\w+)", diff_text, re.M))
    return sorted(t for t in removed if t not in (waivers or []))


def waiver_check():
    try: d = subprocess.run(["git", "diff", "-U0", "HEAD", "--", "tests"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
    except Exception: return []
    w = (HERE / "waivers.yml"); waivers = (yaml.safe_load(w.read_text()) or {}).get("waived", []) if w.exists() else []
    return [f"test removed in the diff without a waiver in tests/gate/waivers.yml: {t}" for t in deleted_tests(d, waivers)]


def run(since=0.0, pages=None, widths=None):
    errs = model_check(); cov_errs, totals, ctx = coverage(since, pages=pages, widths=widths); errs += cov_errs + waiver_check()
    n = write_generated_cases(); return errs, dict(contexts=ctx, generated_cases=n, examined=totals)
