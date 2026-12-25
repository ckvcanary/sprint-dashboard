"""Backend fixes of 24 Dec 2026:
  * Generate PDF: retro.yml runs on Ubuntu 24.04 (ubuntu-latest became 26.04, where Playwright 1.60 cannot install Chromium) and the relay reports the run's progress;
  * Pull log backfill: old runs.json rows get the id of the GitHub run that wrote them, only with GitHub's proof (scripts/backfill_runs.py), and tests/audit_pulls.py agrees;
  * one role per trigger: cron-job.org primary, catch-up safety net (source catch-up), GitHub schedule a single backup run per slot;
  * speed: Blob upload straight after the pull, functions next to the store (bom1), an exact bundle cached at the edge."""
import copy, datetime as dt, importlib.util, json, pathlib, re, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "tests"))
import backfill_runs as BF  # noqa: E402
import audit_pulls as AP  # noqa: E402

pytestmark = pytest.mark.guard


# ------------------------------------------------------------------ Pull log backfill
def run(id_, start, end, ev="schedule", concl="success", att=1):
    return {"id": id_, "event": ev, "status": "completed", "conclusion": concl, "created_at": start, "run_started_at": start, "updated_at": end, "run_attempt": att}


def row(at, trig="schedule", ok=True, **k):
    return {"at": at, "trigger": trig, "ok": ok, "issues": 400, "sprint": "Sprint 26", "by": "Scheduler" if trig == "schedule" else "ckvcanary", **k}


GOOD_JOBS = [{"name": "refresh", "steps": [{"name": "Pull from Jira", "conclusion": "success"}, {"name": "Save data and the pull log", "conclusion": "success"}, {"name": "Run actions/deploy-pages@v4", "conclusion": "failure"}]}]
BAD_JOBS = [{"name": "refresh", "steps": [{"name": "Pull from Jira", "conclusion": "failure"}, {"name": "Save data and the pull log", "conclusion": "skipped"}]}]


def test_backfill_adds_the_run_that_wrote_each_row_and_nothing_else():
    rows = [row("2026-12-10T05:20:30Z"),                                   # GitHub schedule run started 05:20:20
            row("2026-12-10T13:20:40Z"),                                   # cron-job.org dispatch
            row("2026-12-11T09:00:40Z", "manual"),                         # a click
            row("2026-12-11T10:00:40Z", "manual"),                         # no run near it at all
            row("2026-12-12T05:20:30Z"),                                   # the run failed in its Pull step: no proof
            row("2026-12-12T13:20:30Z"),                                   # old one-job workflow: the run failed only at deploy-pages
            row("2026-12-13T05:20:30Z", ok=False),                         # a failed pull: never claimed
            row("2026-12-24T05:20:36Z", run="51516782971", att=1, ev="workflow_dispatch", src="cron-job.org"),      # already carries its proof
            row("2026-12-24T02:45:18Z", "manual", ev="local", src="local")]                                          # a local run: never matched
    gh = [run(101, "2026-12-10T05:20:20Z", "2026-12-10T05:21:10Z"), run(102, "2026-12-10T13:20:30Z", "2026-12-10T13:21:10Z", "workflow_dispatch"),
          run(103, "2026-12-11T09:00:30Z", "2026-12-11T09:01:10Z", "workflow_dispatch"), run(104, "2026-12-12T05:20:20Z", "2026-12-12T05:21:00Z", concl="failure"),
          run(105, "2026-12-12T13:20:20Z", "2026-12-12T13:22:00Z", concl="failure"), run(106, "2026-12-13T05:20:20Z", "2026-12-13T05:21:00Z", concl="failure"),
          run(107, "2026-12-11T10:30:00Z", "2026-12-11T10:31:00Z", "workflow_dispatch")]
    jobs = {104: BAD_JOBS, 105: GOOD_JOBS}
    out, st = BF.backfill(copy.deepcopy(rows), gh, lambda rid: jobs[rid])
    got = {r["at"]: (r.get("run"), r.get("ev"), r.get("src"), r.get("bf"), r.get("proof")) for r in out}
    assert got["2026-12-10T05:20:30Z"] == ("101", "schedule", "github-schedule", 1, None)
    assert got["2026-12-10T13:20:40Z"] == ("102", "workflow_dispatch", "cron-job.org", 1, None)
    assert got["2026-12-11T09:00:40Z"] == ("103", "workflow_dispatch", "button", 1, None)
    assert got["2026-12-11T10:00:40Z"] == (None, None, None, "none", None), "no run started within 3 minutes before it: stays Unverified"
    assert got["2026-12-12T05:20:30Z"] == (None, None, None, "none", None), "GitHub shows the pull step failed: never claimed"
    assert got["2026-12-12T13:20:30Z"] == ("105", "schedule", "github-schedule", 1, "steps"), "pull and save succeeded; only the GitHub Pages deploy failed"
    assert "bf" not in out[6] and "run" not in out[6], "a failed row is left as it is (the page shows Failed)"
    assert out[7] == rows[7] and out[8] == rows[8], "rows with their own proof, and local rows, are never touched"
    assert st == {"proven": 4, "steps": 1, "none": 2}


def test_backfill_never_gives_one_run_to_two_rows_and_refuses_a_tie():
    gh = [run(201, "2026-12-10T05:20:20Z", "2026-12-10T05:22:00Z"), run(202, "2026-12-10T05:20:25Z", "2026-12-10T05:22:00Z")]
    out, _ = BF.backfill([row("2026-12-10T05:20:40Z")], gh)
    assert out[0]["bf"] == "none" and "run" not in out[0], "two runs fit: no guess"
    out, _ = BF.backfill([row("2026-12-10T05:20:40Z"), row("2026-12-10T05:20:50Z")], [run(201, "2026-12-10T05:20:20Z", "2026-12-10T05:22:00Z")])
    assert [r.get("run") for r in out] == ["201", None] and out[1]["bf"] == "none"


def test_backfill_checks_the_event_and_the_time_window():
    out, _ = BF.backfill([row("2026-12-10T05:20:40Z", "manual")], [run(301, "2026-12-10T05:20:20Z", "2026-12-10T05:21:20Z", "schedule")])
    assert out[0]["bf"] == "none", "a click comes from workflow_dispatch, never from GitHub's schedule"
    out, _ = BF.backfill([row("2026-12-10T05:24:40Z")], [run(302, "2026-12-10T05:20:20Z", "2026-12-10T05:30:00Z")])
    assert out[0]["bf"] == "none", "a row written more than 3 minutes after its run started is not that run's"
    out, _ = BF.backfill([row("2026-12-10T05:20:10Z")], [run(303, "2026-12-10T05:20:20Z", "2026-12-10T05:21:00Z")])
    assert out[0]["bf"] == "none", "a run that started after the row cannot have written it"


def test_backfill_reads_github_only_once():
    calls = []
    BF_github_runs, BF_jobs = BF.github_runs, BF.github_jobs
    try:
        BF.github_runs = lambda since, token=None: calls.append(since) or [run(101, "2026-12-10T05:20:20Z", "2026-12-10T05:21:10Z")]
        rows, st = BF.backfill_from_github([row("2026-12-10T05:20:30Z"), row("2026-12-10T13:20:30Z")])
        assert len(calls) == 1 and st["proven"] == 1 and st["none"] == 1
        rows, st = BF.backfill_from_github(rows)
        assert len(calls) == 1 and st.get("skipped"), "every old row now has a run id or bf none: GitHub is not read again"
    finally:
        BF.github_runs, BF.github_jobs = BF_github_runs, BF_jobs


def test_audit_agrees_with_the_backfill_and_catches_a_forged_row():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=dt.timezone.utc); since = now - dt.timedelta(days=30)
    gh = [run(101, "2026-12-10T05:20:20Z", "2026-12-10T05:21:10Z"), run(105, "2026-12-12T13:20:20Z", "2026-12-12T13:22:00Z", concl="failure"),
          run(500, "2026-12-23T05:20:20Z", "2026-12-23T05:21:00Z", "workflow_dispatch")]
    rows = [row("2026-12-10T05:20:30Z"), row("2026-12-12T13:20:30Z"), row("2026-12-11T10:00:40Z", "manual"),
            row("2026-12-23T05:20:40Z", run="500", att=1, ev="workflow_dispatch", src="cron-job.org")]
    out, _ = BF.backfill(copy.deepcopy(rows), gh, lambda rid: GOOD_JOBS)
    probs, notes = AP.audit(out, gh, now, since, lambda rid: GOOD_JOBS)
    assert probs == [] and len(notes) == 1 and "backfill found no single successful run" in notes[0], (probs, notes)
    probs, _ = AP.audit(out, gh, now, since, lambda rid: BAD_JOBS)
    assert len(probs) == 1 and "105" in probs[0], "a backfilled row whose run did not pull is a problem"
    forged = copy.deepcopy(out); forged[2].update(run="101", bf=1)
    probs, _ = AP.audit(forged, gh, now, since, lambda rid: GOOD_JOBS)
    assert any("claimed by 2" in p for p in probs) and any("more than 3 minutes" in p for p in probs), probs


def test_the_pull_writes_the_backfilled_ids(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("refresh_bf", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    (tmp_path / "runs.json").write_text(json.dumps([row("2026-12-10T05:20:30Z")])); (tmp_path / "meta.json").write_text("{}")
    monkeypatch.setattr(R, "DATA", tmp_path); monkeypatch.setattr(R, "STAMP", "2026-12-24T12:00:10Z")
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ID": "900", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_ACTOR": "ckvcanary", "GH_API_TOKEN": "t"})
    seen = {}
    def fake(rows, token=None):
        seen["token"] = token; return BF.backfill(rows, [run(101, "2026-12-10T05:20:20Z", "2026-12-10T05:21:10Z")])
    monkeypatch.setattr(BF, "backfill_from_github", fake)
    R.record(True, 400)
    out = json.loads((tmp_path / "runs.json").read_text())
    assert out[0]["run"] == "101" and out[0]["bf"] == 1 and out[1]["run"] == "900" and seen["token"] == "t"
    def boom(rows, token=None): raise RuntimeError("GitHub down")
    monkeypatch.setattr(BF, "backfill_from_github", boom)
    R.record(True, 400); assert len(json.loads((tmp_path / "runs.json").read_text())) == 3, "a failed backfill never stops the pull from writing its row"


def test_the_workflow_gives_the_pull_read_access_to_its_run_history():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    assert "actions: read" in y and "GH_API_TOKEN: ${{ github.token }}" in y


# ------------------------------------------------------------------ one role per trigger
def test_github_schedule_is_one_backup_run_per_slot_after_cron_job_org():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    assert re.findall(r'- cron: "([^"]+)"', y) == ["50 5 * * *", "50 13 * * *"]      # 11:20 AM and 7:20 PM IST: after the 10:50 pull and the 11:05 catch-up
    j = (ROOT / "api" / "refresh.js").read_text()
    assert 'mode === "catchup" ? "catch-up" : "cron-job.org"' in j and "PRIMARY" in j and "SAFETY NET" in j and "BACKUP" in j


def test_a_catch_up_pull_counts_as_a_scheduled_pull(monkeypatch):
    spec = importlib.util.spec_from_file_location("refresh_cu", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "catch-up", "GITHUB_RUN_ID": "1"})
    assert R.is_scheduled() and R.run_ref()["src"] == "catch-up"
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "someone"})
    assert not R.is_scheduled()


# ------------------------------------------------------------------ speed
def test_blob_upload_runs_straight_after_the_pull_and_functions_sit_next_to_the_store():
    y = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    i_pull, i_blob = y.index("- name: Pull from Jira"), y.index("node scripts/blob_upload.js pull")
    assert i_pull < i_blob < y.index("- name: Keep this pull's Jira reads") and i_blob < y.index("- name: Save the Blob library") and y.index("- name: Install the Blob library") < i_pull
    assert json.loads((ROOT / "vercel.json").read_text())["regions"] == ["bom1"], "the Blob store is in Mumbai"


DATA_SRC = (ROOT / "api" / "data.js").read_text()


def test_an_exact_bundle_is_read_without_the_pointer_and_cached_for_good(page):
    from test_fast_refresh_24dec import data_api, SEED
    b = "data/bundle/20261224T050000Z-123-abcd.json"
    r = data_api(page, [{"url": "/api/data?f=bundle&b=" + b}, {"url": "/api/data?f=bundle&b=../../x.json"}, {"url": "/api/data?f=bundle&b=data/bundle/nope0000.json"}], SEED)
    ok, bad, missing = r["out"]
    assert ok["code"] == 200 and ok["body"]["bundle"] == b and ok["body"]["files"]["runs.json"][0]["run"] == "123"
    assert "immutable" in ok["headers"]["Cache-Control"] and "s-maxage=31536000" in ok["headers"]["CDN-Cache-Control"]
    assert bad["code"] == 400 and missing["code"] == 404 and missing["headers"]["Cache-Control"] == "no-store", "only a real bundle is cached"
    assert not [c for c in r["calls"] if c[1] == "data/pointer.json"], "no pointer read: the page already knows the bundle from meta.json"
    r = data_api(page, [{"url": "/api/data?f=bundle&b=" + b, "headers": {"origin": "https://evil.example"}}], SEED); assert r["out"][0]["code"] == 403


# ------------------------------------------------------------------ Generate PDF
def test_retro_workflow_runs_where_playwright_can_print():
    y = (ROOT / ".github" / "workflows" / "retro.yml").read_text()
    assert "runs-on: ubuntu-24.04" in y and "runs-on: ubuntu-latest" not in y, "ubuntu-latest is Ubuntu 26.04, where Playwright 1.60 cannot install Chromium (every Generate failed, 24 Dec 2026)"
    assert "RETRO_CHANNEL=chrome" in y and "playwright install --with-deps chromium" in y, "the runner's Google Chrome first, Playwright's Chromium only as a fallback"
    assert re.search(r"nonce:\s*\n\s+description:", y) and "inputs.nonce" in y.split("on:")[0], "the run name carries the request id"


STATUS_JS = """async ({src, runs, jobs, url, headers, method}) => {
  const fetch = async (u, o = {}) => {
    if (/\\/actions\\/runs\\/(\\d+)\\/jobs/.test(u)) { const id = /runs\\/(\\d+)\\/jobs/.exec(u)[1]; return {ok: true, json: async () => ({jobs: jobs[id] || []})}; }
    if (/workflows\\/retro\\.yml\\/runs/.test(u)) return {ok: true, json: async () => ({total_count: runs.length, workflow_runs: runs})};
    return {ok: true, status: 204}; };
  const module = {exports: {}}; new Function('module', 'process', 'fetch', 'Date', src)(module, {env: {GH_TOKEN: 't'}}, fetch, Date);
  const out = {headers: {}}; const res = {setHeader: (k, v) => out.headers[k] = v, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res};
  await module.exports({method: method || 'GET', url, headers}, res); return out;
}"""
ORIG = {"origin": "https://sprint-dashboard-umber.vercel.app"}
ID = "abc123def456ghij"


def status(page, runs, jobs=None, url="/api/retro-generate?id=" + ID, headers=ORIG):
    return page.evaluate(STATUS_JS, dict(src=(ROOT / "api" / "retro-generate.js").read_text(), runs=runs, jobs=jobs or {}, url=url, headers=headers, method="GET"))


def rrun(status_, concl=None, rid=7):
    return {"id": rid, "display_title": f"Retrospective generate S25 [{ID}]", "status": status_, "conclusion": concl, "created_at": "2026-12-24T05:44:38Z", "run_started_at": "2026-12-24T05:44:46Z", "updated_at": "2026-12-24T05:45:30Z"}


def steps(*pairs): return [{"steps": [{"name": n, "status": s, "conclusion": c} for n, s, c in pairs]}]


def test_status_follows_the_run_from_waiting_to_saved_or_failed(page):
    assert status(page, [])["body"] == {"state": "waiting"}
    assert status(page, [dict(rrun("queued"), display_title="Retrospective generate S25 [someoneelse00]")])["body"] == {"state": "waiting"}, "only this request's run"
    assert status(page, [rrun("queued")])["body"]["state"] == "queued"
    r = status(page, [rrun("in_progress")], {"7": steps(("Set up job", "completed", "success"), ("Install Chromium for printing", "in_progress", None))})["body"]
    assert r["state"] == "running" and r["phase"] == "printer"
    r = status(page, [rrun("in_progress")], {"7": steps(("Install Chromium for printing", "completed", "success"), ("Build the PDF and save it", "in_progress", None))})["body"]
    assert r["phase"] == "build"
    assert status(page, [rrun("in_progress")], {"7": steps(("Set up job", "in_progress", None))})["body"]["phase"] == "start"
    assert status(page, [rrun("completed", "success")])["body"]["state"] == "saved"
    assert status(page, [rrun("completed", "cancelled")])["body"]["state"] == "cancelled"
    r = status(page, [rrun("completed", "failure")], {"7": steps(("Install Chromium for printing", "completed", "failure"), ("Build the PDF and save it", "completed", "skipped"))})["body"]
    assert r == {**r, "state": "failed", "step": "Install Chromium for printing"}


def test_status_checks_the_caller_and_the_id(page):
    assert status(page, [], headers={"origin": "https://evil.example"})["code"] == 403
    assert status(page, [], headers={"sec-fetch-site": "same-origin"})["code"] == 200
    for bad in ("/api/retro-generate", "/api/retro-generate?id=../x", "/api/retro-generate?id=SHORT", "/api/retro-generate?id=" + "a" * 40):
        assert status(page, [], url=bad)["code"] == 400, bad
    r = status(page, [], url="/api/retro-generate?id=" + ID); assert r["headers"]["Cache-Control"] == "no-store"
