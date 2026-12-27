"""Deployment guardrails: things that would break the live site or leak a secret"""
import pytest

pytestmark = pytest.mark.guard
import json, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "tests" not in p.parts and p.suffix in {".html", ".js", ".py", ".yml", ".md", ".json", ".txt", ""} and p.name != ".env"]


def test_no_secrets_anywhere_in_the_repository():
    bad = re.compile(r"github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{20,}|ATATT[A-Za-z0-9_\-=]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")
    hits = [str(p.relative_to(ROOT)) for p in FILES if bad.search(p.read_text(errors="ignore"))]
    assert not hits, hits


def test_page_calls_the_vercel_relay_and_loads_data_by_relative_path():
    h = (ROOT / "index.html").read_text()
    assert "const REFRESH_URL = 'https://sprint-dashboard-umber.vercel.app/api/refresh'" in h
    assert "fetch('data/'" in h and "localhost" not in h and "127.0.0.1" not in h


def test_vercel_serves_the_page_the_data_and_the_relay_from_the_repo_root():
    assert (ROOT / "index.html").exists() and (ROOT / "api" / "refresh.js").exists()
    for n in ("map", "burndown", "meta", "runs"): json.loads((ROOT / "data" / f"{n}.json").read_text())


def test_relay_allows_the_vercel_and_github_pages_origins():
    s = (ROOT / "api" / "refresh.js").read_text()
    assert "https://sprint-dashboard-umber.vercel.app" in s and "https://ckvcanary.github.io" in s and "process.env.GH_TOKEN" in s


def test_workflow_runs_every_day_retries_each_slot_and_is_serialised():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text(); crons = re.findall(r'- cron: "([^"]+)"', y)
    assert crons == ["50 5 * * *", "50 13 * * *"], crons    # 24 Dec 2026: GitHub's schedule is the backup only, one run per slot at 11:20 AM and 7:20 PM IST, after the cron-job.org pull (10:50) and catch-up (11:05)
    assert "group: refresh" in y and "cancel-in-progress: false" in y and "timeout-minutes" in y and "workflow_dispatch" in y


def test_saving_the_data_retries_and_fails_loudly_instead_of_hiding_a_failed_push():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    # 25 Dec 2026: the conflict-safe save loop may undo a failed rebase with "git rebase --abort ... || true" (tests/test_save_conflict_25dec.py); nothing else may hide a failure
    hidden = [l for l in y.splitlines() if "|| true" in l and "git rebase --abort" not in l]
    assert "git push" in y and not hidden and "for i in 1 2 3" in y and "exit 1" in y, hidden


def test_scheduled_runs_are_labelled_and_secrets_come_from_github_secrets():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    for k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN"): assert "${{ secrets.%s }}" % k in y
    assert "GITHUB_EVENT_NAME: ${{ github.event_name }}" in y and "permissions:" in y and "contents: write" in y


def test_refresh_script_has_no_cooldown_and_writes_the_stamp():
    s = (ROOT / "scripts" / "refresh.py").read_text()
    assert "cooldown" not in s.lower() and "less than 30 seconds" not in s      # every manual click is a real pull
    assert "scheduled_pull_done_recently" in s and 'out["asOf"] = STAMP' in s and '"sprintIssues"' in s and "TASK_DONE" in s and "STORY_DONE" in s


def statuses(name):
    s = (ROOT / "scripts" / "refresh.py").read_text(); return set(re.findall(r'"([^"]+)"', re.search(name + r" = \{([^}]*)\}", s).group(1)))


def test_closed_statuses_follow_the_agreed_lists():
    assert statuses("TASK_DONE") == {"Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Fixed", "Done", "Invalid", "Deferred"}
    assert statuses("EPIC_DONE") == {"Done"}, "the Epic workflow has no Deployed status"
    assert statuses("STORY_DONE") == {"Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"}, "a user story closes only at Done or Deployed (Test, UAT or Prod)"


def test_page_size_is_reasonable():
    assert (ROOT / "index.html").stat().st_size < 830_000      # raised 28 Dec 2026 (800 KB to 830 KB: the dependency-free Excel writer and its page readers add about 27 KB). Before: raised 27 Dec 2026 (760 KB to 800 KB: Backlog, Leave, How it works rebuilds; the redesign must not grow it further, lazy-load rarely used pages later). Before: raised again 26 Dec 2026 (700 KB to 760 KB: the page is about 711 KB uncompressed, about 100 KB gzipped; four agents added features that day). Before: raised again 26 Dec 2026 (the Filter button, Leave toolbar, How it works graphic, reason editor and light theme block add about 10 KB; JB loads as a separate lazy script and must never count here). Earlier: raised 25 Dec 2026 (was 600 KB from 23 Dec): the 24 Dec rounds and the matrix fixes added Backlog phone filters, the Burndown hero, history navigation, data warnings, Vercel pull proof and their CSS (about 630 KB); trimming would remove features


def test_the_relay_runs_on_vercel_with_nothing_to_install():
    js = (ROOT / "api" / "refresh.js").read_text()
    assert "module.exports" in js and not re.search(r"\brequire\(|^\s*import\s", js, re.M), "plain Node, no packages"
    pj = ROOT / "package.json"
    if pj.exists(): assert json.loads(pj.read_text()).get("type") != "module", "the relay uses module.exports"
    vj = ROOT / "vercel.json"
    if vj.exists(): json.loads(vj.read_text())
    assert len(js) < 13_000      # 25 Dec 2026: was 10,000; the Vercel pull client (call /api/pull, fall back to GitHub) adds about 2.5 KB, still no package


def test_the_page_loads_nothing_over_plain_http_and_has_no_stray_references():
    h = (ROOT / "index.html").read_text()
    assert "http://" not in h.replace("http://www.w3.org/2000/svg", ""), "everything must load over https (the SVG namespace name is not a download)"
    refs = re.findall(r"""(?:src|href)=["'](?!https?:|#|data:|mailto:|javascript:|\$|\{)([^"'$]+)["']""", h)    # code that builds links ($2, ${...}) is not a file reference
    for r in refs: assert (ROOT / r.split("?")[0]).exists(), f"missing file {r}"


def test_the_refresh_script_refuses_to_overwrite_good_data_with_too_little():
    s = (ROOT / "scripts" / "refresh.py").read_text()
    assert "Jira returned too little data" in s and "total < 200" in s and "raise" in s


def test_the_two_timers_agree_with_each_other_and_with_the_workflow():
    """the relay sends the input the workflow declares, both timers run at 10:50 AM and 6:50 PM IST, and the page shows the same slots"""
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text(); j = (ROOT / "api" / "refresh.js").read_text(); h = (ROOT / "template.html").read_text(); r = (ROOT / "scripts" / "refresh.py").read_text()
    assert re.search(r"inputs:\s*\n\s+source:", y) and "PULL_SOURCE: ${{ inputs.source }}" in y and 'inputs: { source: source || "cron-job.org" }' in j and 'PULL_SOURCE") in ("cron-job.org", "catch-up")' in r
    assert "SLOTS = [[10, 50], [18, 50]]" in j and "SLOTS = [[10, 50], [18, 50]]" in h and "10:45" not in h and "6:45 PM" not in h
    assert '- cron: "50 5 * * *"' in y and '- cron: "50 13 * * *"' in y        # 05:50 and 13:50 UTC are 11:20 AM and 7:20 PM IST: the GitHub backup after the cron-job.org pull and catch-up
    assert "scheduled_pull_done_recently" in r and "ENV.get(\"GITHUB_EVENT_NAME\") == \"schedule\" and scheduled_pull_done_recently()" in r


def test_the_refresh_button_calls_the_relay_next_to_the_page_except_on_github_pages():
    h = (ROOT / "index.html").read_text()
    assert "const REFRESH_CALL = /github\\.io$/.test(location.hostname) ? REFRESH_URL : '/api/refresh';" in h and "fetch(REFRESH_CALL, { method: 'POST' })" in h and "fetch(REFRESH_URL" not in h
    assert "const LEAVE_URL = /github\\.io$/.test(location.hostname)" in h
