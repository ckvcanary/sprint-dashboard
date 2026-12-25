"""QA gate, security by reading the files (no browser, no network):
workflow inputs never reach a shell line directly, every relay accepts only the two team origins and only the methods it needs,
secrets come from the environment and are never printed, and the deployment leaves the tests, scripts and workflows out."""
import json, pathlib, re
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WF = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
API = sorted((ROOT / "api").glob("*.js"))
TEAM = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"]


def run_blocks(text):
    """the shell text of every `run:` step (one-line and block form), found by indentation"""
    lines, out, i = text.splitlines(), [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:-\s+)?run:\s*(.*)$", lines[i])
        if m:
            ind, rest, body = len(m.group(1)), m.group(2), []
            if rest.strip() in ("|", ">", "|-", ">-", ""):
                i += 1
                while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > ind): body.append(lines[i]); i += 1
                out.append("\n".join(body)); continue
            out.append(rest)
        i += 1
    return out


def test_there_are_workflows_and_relays_to_check():
    assert {p.name for p in WF} >= {"refresh.yml", "leave.yml", "retro.yml"} and {p.name for p in API} >= {"refresh.js", "leave.js", "retro.js", "retro-generate.js"}


@pytest.mark.parametrize("wf", WF, ids=lambda p: p.name)
def test_workflow_inputs_reach_the_shell_only_through_environment_variables(wf):
    """`${{ inputs.x }}` inside a run line is pasted into the shell before it runs, so a name like `$(curl ...)` would run. Inputs must go through env."""
    bad = [b for b in run_blocks(wf.read_text()) if re.search(r"\$\{\{\s*(inputs\.|github\.event\.|github\.head_ref)", b)]
    assert not bad, (wf.name, bad)


@pytest.mark.parametrize("wf", WF, ids=lambda p: p.name)
def test_workflow_secrets_are_never_echoed(wf):
    for b in run_blocks(wf.read_text()):
        assert not re.search(r"echo[^\n]*\$\{?(JIRA_TOKEN|GH_TOKEN|GITHUB_TOKEN|BLOB_READ_WRITE_TOKEN|CRON_SECRET)", b), (wf.name, b)
        assert "set -x" not in b, (wf.name, "set -x prints every command, secrets included")


@pytest.mark.parametrize("js", API, ids=lambda p: p.name)
def test_every_relay_allows_exactly_the_two_team_origins(js):
    s = js.read_text(); m = re.search(r"const ORIGINS = \[([^\]]*)\]", s)
    assert m, js.name
    assert re.findall(r'"([^"]+)"', m.group(1)) == TEAM, (js.name, m.group(1))
    assert "ORIGINS.includes(o)" in s and "Access-Control-Allow-Origin" in s and "*" not in re.findall(r'Access-Control-Allow-Origin",\s*([^)]+)\)', s)[0]


@pytest.mark.parametrize("js", API, ids=lambda p: p.name)
def test_every_relay_answers_preflight_and_refuses_foreign_writes(js):
    s = js.read_text()
    assert 'req.method === "OPTIONS"' in s and "status(204)" in s, js.name
    assert "status(403)" in s and '"denied"' in s, js.name


@pytest.mark.parametrize("js", API, ids=lambda p: p.name)
def test_every_relay_reads_secrets_from_the_environment_and_never_logs_them(js):
    s = js.read_text(); code = re.sub(r"(^|\s)//[^\n]*", " ", s)      # comments may name a token; code must read it from process.env
    for tok in re.findall(r"\b(GH_TOKEN|BLOB_READ_WRITE_TOKEN|CRON_SECRET)\b", code):
        assert f"process.env.{tok}" in s, (js.name, tok)
    assert not re.search(r"console\.(log|error|warn)\([^)]*(TOKEN|token|secret|SECRET)", s), js.name
    assert not re.search(r"github_pat_|ghp_[A-Za-z0-9]{8}|ATATT|vercel_blob_rw_", s), js.name


READ_ONLY = {"data.js"}      # 24 Dec 2026: api/data.js only reads the latest pull (GET); it starts no workflow and writes nothing, so it has no daily budget to protect


@pytest.mark.parametrize("js", [p for p in API if p.name not in READ_ONLY], ids=lambda p: p.name)
def test_every_relay_has_a_daily_limit(js):
    s = js.read_text(); assert re.search(r"\bLIMIT = \d+", s) and re.search(r"status\(429\)|\[429,", s), js.name


@pytest.mark.parametrize("js", [p for p in API if p.name in READ_ONLY], ids=lambda p: p.name)
def test_a_read_only_relay_never_writes_or_starts_work_and_checks_its_caller(js):
    """The exemption above holds only while the relay stays read-only: GET and OPTIONS only, no write call to the store, no workflow dispatch, the caller checked, a fixed list of files and a size cap."""
    s = js.read_text()
    assert 'req.method !== "GET"' in s and "status(405)" in s and "status(403)" in s and "FILES.includes(f)" in s and "MAX_BYTES" in s, js.name
    assert not re.search(r"\b(put|del|copy)\(|dispatches|method: \"POST\"", s), js.name


def test_the_deployment_leaves_tests_scripts_and_workflows_out():
    ign = [l.strip() for l in (ROOT / ".vercelignore").read_text().splitlines() if l.strip() and not l.startswith("#")]
    for p in ("tests", ".github"): assert p in ign, p
    assert "scripts" in ign or "scripts/*" in ign, ign      # 25 Dec 2026: scripts/* stays out, except the Python files the Vercel pull runs
    assert {l[1:] for l in ign if l.startswith("!")} <= {"scripts/refresh.py", "scripts/tech_docs.py", "scripts/retro_pdf.py", "scripts/vercel_pull.py"}, ign


def test_env_files_are_never_committed():
    lines = [l.strip() for l in (ROOT / ".gitignore").read_text().splitlines()]
    assert ".env" in lines and ".env.*" in lines


def test_the_page_headers_forbid_framing_and_sniffing():
    # read as JSON (24 Dec 2026: vercel.json is now written one key per line, so the old text match no longer fit); the page's own rule must carry every header
    v = json.loads((ROOT / "vercel.json").read_text())
    page = [r for r in v["headers"] if "api/" in r["source"] and "data/" in r["source"]]
    assert len(page) == 1, v["headers"]
    h = {x["key"]: x["value"] for x in page[0]["headers"]}
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"] and "object-src 'none'" in h["Content-Security-Policy"] and h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff", h
