"""Security fixes of 23 Dec 2026 (state/security-review-20261223.md): no share keys or link queries in the public data files (SEC-N1), the page works under the
fuller Content-Security-Policy of vercel.json (SEC-N4), the printed retrospective runs no script and fetches nothing (SEC-N6), the workflow pins and queues (SEC-N2, SEC-N7).
Run:  DASH_PASSWORD=x python3 -m pytest -q tests/test_sec_23dec.py"""
import importlib.util, json, pathlib, re, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
URL_Q = re.compile(r"https?://[^\s\"'<>()\[\]\\]*[?#]")


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py"); m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m); return m


TD = load("tech_docs"); R = load("refresh"); RP = load("retro_pdf")


# ---------------------------------------------------------------- SEC-N1: share keys and link queries never reach a public data file
@pytest.mark.parametrize("f", sorted(p.name for p in DATA.glob("*.json")))
def test_no_data_file_holds_a_share_key_or_a_link_with_a_query(f):
    t = (DATA / f).read_text()
    assert "sk=" not in t, f"{f} holds a claude.ai artifact share key"
    bad = URL_Q.findall(t)
    assert not bad, f"{f} holds links with a query string or fragment: {bad[:3]}"


@pytest.mark.parametrize("raw,label", [
    ("https://claude.ai/artifact/BxYqiv3YiNTDu2fWybzFkX?sk=fX8wnO_8uDtGmUOrIvT3hw", "claude.ai artifact"),
    ("https://claude.ai/artifact/RN1N#2a2d685a-55fe", "claude.ai artifact"),
    ("https://docs.google.com/document/d/1L1/edit?usp=sharing&ouid=1087", "docs.google.com"),
    ("https://user:secret@notion.so/page-1#frag", "notion.so"),
    ("C:\\Users\\me\\Plan.pdf", "Plan.pdf"), ("folder/sub/Backend plan.md", "Backend plan.md"), ("report.pdf?token=1", "report.pdf")])
def test_safe_label(raw, label):
    assert TD.safe_label(raw) == label


def test_tech_docs_evidence_and_names_hold_safe_labels_only():
    f = {"attachment": [{"filename": "docs/Backend plan.pdf"}], "updated": "2026-12-20T10:00:00.000+0000",
         "description": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "plan https://claude.ai/artifact/AB12?sk=SECRET1 and https://docs.google.com/document/d/X/edit?usp=sharing"}]}]},
         "comment": {"comments": [{"body": "see https://notion.so/p-1?pvs=4#top"}]}}
    res, cache, _ = TD.build(["PROD-1"], {"PROD-1": None}, lambda jql, fields: [{"key": "PROD-1", "fields": f}],
                             lambda path: [{"object": {"url": "https://claude.ai/artifact/CD34?sk=SECRET2"}}], {})
    blob = json.dumps([res, cache])
    assert "SECRET" not in blob and "sk=" not in blob and not URL_Q.findall(blob), blob
    assert res["PROD-1"]["status"] == "exists" and "claude.ai artifact" in res["PROD-1"]["names"] and "Backend plan.pdf" in res["PROD-1"]["names"]
    # an old cache that still holds raw links (written before this fix) is cleaned on the next pull and still counts as evidence
    old = {"PROD-1": {"upd": f["updated"], "rl": ["https://claude.ai/artifact/CD34?sk=SECRET2"], "rl_at": "2099-01-01T00:00:00+00:00", "ev": {}}}
    res2, cache2, _ = TD.build(["PROD-1"], {"PROD-1": None}, lambda jql, fields: [{"key": "PROD-1", "fields": {"updated": f["updated"]}}], lambda path: [], old)
    assert res2["PROD-1"]["status"] == "exists" and "SECRET" not in json.dumps([res2, cache2])


def test_refresh_scrubs_every_link_it_writes(tmp_path):
    out = tmp_path / "x.json"
    R.dump(out, {"desc": {"PROD-1": "[plan](https://claude.ai/artifact/A?sk=K#h) and https://x.example/p?q=1"}, "n": [1, None, {"t": "https://a.example/b#c"}]})
    t = out.read_text(); assert "sk=" not in t and not URL_Q.findall(t) and "https://claude.ai/artifact/A" in t and "https://x.example/p" in t, t


# ---------------------------------------------------------------- SEC-N4: the page loads and works under the vercel.json Content-Security-Policy
def _rule():
    vj = json.loads((ROOT / "vercel.json").read_text())
    return next(h for h in vj["headers"] if h["source"].startswith("/(")), vj


def test_the_page_rule_covers_every_html_route_and_never_the_api_or_data():
    rule, vj = _rule(); rx = re.compile(rule["source"])
    for p in ("/", "/index.html", "/artifact.html", "/assets/canary_logo.svg"): assert rx.fullmatch(p), p
    for p in ("/api/retro", "/api/refresh", "/data/map.json", "/data/retrospectives/Sprint25_Retrospective_20261223.pdf"): assert not rx.fullmatch(p), p      # the PDF viewer frames these
    csp = {h["key"]: h["value"] for h in rule["headers"]}["Content-Security-Policy"]
    for d in ("default-src 'self'", "script-src 'self' 'unsafe-inline'", "connect-src 'self' https://api.github.com", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'", "form-action 'self'"):
        assert d in csp, d


TABS = ["map", "people", "backlog", "bd", "cap", "leave", "pts", "docs", "tlog", "retro", "log", "how"]


def test_every_tab_draws_under_the_content_security_policy(ctx_factory, mock):
    rule, _ = _rule(); csp = {h["key"]: h["value"] for h in rule["headers"]}["Content-Security-Policy"]
    pg = ctx_factory()
    pg.add_init_script("window.__csp = []; document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
    def with_csp(route):
        r = route.fetch(); h = dict(r.headers); h["content-security-policy"] = csp; route.fulfill(response=r, headers=h)
    pg.route(re.compile(r".*/index\.html(\?.*)?$"), with_csp)
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    pg.evaluate("() => fetch('https://example.invalid/x').catch(() => 0)"); pg.wait_for_timeout(200)      # proof the policy is in force: a fetch to another site is refused
    assert any(x.startswith("connect-src") for x in pg.evaluate("window.__csp")), "the policy did not reach the page"
    pg.evaluate("window.__csp = []"); pg.errors.clear()
    for t in TABS:
        if pg.locator(f'[data-tab="{t}"]').count(): pg.click(f'[data-tab="{t}"]'); pg.wait_for_timeout(150)
    v = pg.evaluate("window.__csp"); errs = [e for e in pg.errors if "Content Security Policy" in e or "Refused" in e]
    assert v == [] and errs == [], (v, errs)
    assert not [e for e in pg.errors if "TypeError" in e or "ReferenceError" in e], pg.errors


# ---------------------------------------------------------------- SEC-N6: the printed retrospective runs no script and fetches nothing
def test_the_retrospective_html_carries_a_strict_policy_and_the_layout_check_still_runs(tmp_path):
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    D = RP.load_data(); M = RP.model(D, "S25"); h = RP.build_html(M)[0]
    head = h[:h.index("</head>")]
    assert "default-src 'none'" in head and "style-src 'unsafe-inline'" in head and "img-src data:" in head and "font-src data:" in head and head.index("Content-Security-Policy") < head.index("<style>")
    probe = h.replace("</body>", '<img src="https://example.invalid/x.png"><script>window.__ran = 1</script></body>')
    def probe_run():
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1123, "height": 794}); pg.set_content(probe); pg.emulate_media(media="print"); pg.wait_for_timeout(150)
            out = (pg.evaluate("() => window.__ran || 0"), pg.evaluate(RP.CHECK_JS), pg.evaluate("() => document.querySelector('.cv-r .logo') ? document.querySelector('.cv-r .logo').naturalWidth : -1"))
            b.close(); return out
    import concurrent.futures as cf      # Playwright's sync API refuses to start inside another Playwright session's event loop, so it runs in a thread of its own
    with cf.ThreadPoolExecutor(1) as ex: ran, problems, broken = ex.submit(probe_run).result()
    assert ran == 0, "an inline script ran in the print page"
    assert isinstance(problems, list), "the layout check still runs (it goes through the browser's own channel)"
    assert broken != 0, "the logo (a data: URI) still loads"


# ---------------------------------------------------------------- SEC-N2, SEC-N7: one retrospective run at a time, pinned tools
def test_retro_workflow_queues_runs_and_pins_playwright():
    wf = (ROOT / ".github" / "workflows" / "retro.yml").read_text()
    assert re.search(r"^concurrency:\n  group: retro\n  cancel-in-progress: false", wf, re.M), "a burst of requests waits in one queue"
    assert re.search(r'pip install (-q )?"playwright==\d+\.\d+\.\d+"', wf), "playwright is pinned"
    # 24 Dec 2026: pulls and leave saves no longer publish the site (their data goes to the Blob store), so each relay counts only its own runs; retrospectives still publish and keep their own limits
    for rel in ("refresh.js", "leave.js"):
        assert '"retro.yml"' not in (ROOT / "api" / rel).read_text(), f"{rel} no longer shares a deployment budget"
    assert "for (const wf of [WORKFLOW])" in (ROOT / "api" / "retro-generate.js").read_text()
