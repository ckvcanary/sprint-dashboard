"""The generated matrix: every page x theme x width (default state) plus pairwise-chosen extra UI states, on the sample data and on the real data/ files.
On each visit EVERY rule audit of audits.py runs over every element (one page load, many checks). Findings are written to tests/gate/.run/ for the gate summary.
Quick tier: GATE_TIER=quick limits pages (GATE_PAGES=burndown,capacity) and widths. Real data: DASH_REAL=1."""
import hashlib, json, os, pathlib, re
import pytest, yaml
from test_alignment import open_all
from test_ui_roles_25dec import rsite, ropen        # noqa: F401  (rsite is a fixture: the page on a copy of data/)
import audits as A
from cover import pairwise, case_id

pytestmark = pytest.mark.guard
HERE = pathlib.Path(__file__).resolve().parent
RUN = HERE / ".run"; RUN.mkdir(exist_ok=True)
MODEL = yaml.safe_load((HERE / "app.yml").read_text())
PAGES = MODEL["pages"]
QUICK = os.environ.get("GATE_TIER") == "quick"
ONLY = [p for p in os.environ.get("GATE_PAGES", "").split(",") if p] or None
THEMES = MODEL["dimensions"]["theme"]
WIDTHS = [390, 1440] if QUICK else MODEL["dimensions"]["width"]
REAL = os.environ.get("DASH_REAL") == "1"
KNOWN = {k["fp"] if isinstance(k, dict) else k for k in (yaml.safe_load((HERE / "known_findings.yml").read_text()).get("known") or [])}
STRICT = os.environ.get("GATE_STRICT") == "1"


def valid(row):
    st = row["state"]
    return st == "default" or st in (PAGES[row["page"]].get("states") or [])


def plan():
    pages = [p for p in PAGES if not ONLY or p in ONLY]
    params = {"page": pages, "theme": THEMES, "width": WIDTHS, "state": ["default", "row_open", "filter_open"]}
    extra = [r for r in pairwise(params, constraint=valid) if r["state"] != "default"]
    return pages, extra


def drive(pg, page, state):
    cfg = PAGES[page]
    pg.evaluate("t => { const e = document.querySelector('.tab[data-tab=' + t + ']'); if (e) e.click(); }", cfg["tab"]); pg.wait_for_timeout(220)
    if cfg.get("view"): pg.evaluate("v => { const e = document.querySelector('[data-bdview=' + v + ']'); if (e) e.click(); }", cfg["view"]); pg.wait_for_timeout(180)
    if cfg["tab"] == "how": pg.evaluate("document.querySelectorAll('.acc details').forEach(d => d.open = true)")
    if state == "row_open": pg.evaluate("(document.querySelector('section[id^=v-]:not([hidden]) tbody tr') || {click(){}}).click()"); pg.wait_for_timeout(200)
    if state == "filter_open": pg.evaluate("(document.getElementById('cvfb') || {click(){}}).click()"); pg.wait_for_timeout(200)


def fingerprint(aid, page, data, theme, width): return f"{aid}|{page}|{data}|{theme}|{width}"


def sweep(pg, data, theme, width):
    pages, extra = plan(); visits = [(p, "default") for p in pages] + [(r["page"], r["state"]) for r in extra if r["theme"] == theme and r["width"] == width]
    cov, findings, totals = [], [], {}
    for page, state in visits:
        drive(pg, page, state)
        for aid, (n, bad) in A.run_page(pg).items():
            if n < 0: continue                                  # not applicable at this width
            totals[aid] = totals.get(aid, 0) + n
            cov.append({"id": case_id(aid, {"page": page, "theme": theme, "width": width, "state": state, "data": data}), "audit": aid, "page": page, "state": state, "theme": theme, "width": width, "data": data, "n": n})
            if bad: findings.append({"fp": fingerprint(aid, page, data, theme, width), "audit": aid, "page": page, "state": state, "data": data, "theme": theme, "width": width, "bad": bad})
    return cov, findings, totals


def finish(data, theme, width, cov, findings, totals):
    (RUN / f"cov-{data}-{theme}-{width}.json").write_text(json.dumps({"cov": cov, "totals": totals, "findings": findings}))
    new = [f for f in findings if STRICT or f["fp"] not in KNOWN]
    assert not new, "\n".join(f"{f['audit']} on {f['page']}/{f['state']} ({data}, {theme}, {width}px): {f['bad'][:3]}" for f in new[:12])


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("width", WIDTHS)
def test_rule_audits_on_every_page_sample_data(ctx_factory, mock, theme, width):
    pg = open_all(ctx_factory, mock, width, theme); finish("mock", theme, width, *sweep(pg, "mock", theme, width)); assert not pg.errors[:1], pg.errors[:2]


@pytest.mark.skipif(not REAL, reason="real-data audits: set DASH_REAL=1")
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("width", WIDTHS)
def test_rule_audits_on_every_page_real_data(browser, rsite, theme, width):
    c, pg = ropen(browser, rsite, width, theme)
    try: finish("real", theme, width, *sweep(pg, "real", theme, width))
    finally: c.close()
