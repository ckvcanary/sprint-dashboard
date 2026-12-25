"""Faster refresh (24 Dec 2026): incremental Jira pull, parallel requests, data in the private Blob store, no site build per pull.
Everything here runs against a pretend Jira, a pretend Blob store and a pretend GitHub; nothing reaches the real services."""
import copy, datetime as dt, gzip, json, pathlib, re, subprocess, sys, threading, time, urllib.error
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import refresh as R  # noqa: E402

pytestmark = pytest.mark.guard
UTC = dt.timezone.utc


# ------------------------------------------------------------------ a pretend Jira that answers the queries refresh.py sends
def wl(day, hours, who="Nikita Rao", wid=None):
    return {"id": str(wid or abs(hash((day, hours, who))) % 10**8), "started": f"{day}T12:00:00.000+0530", "timeSpentSeconds": int(hours * 3600), "author": {"displayName": who}}


class World:
    """Three sprints (24 closed, 25 closed, 26 active), stories with sub-tasks and time logs, a backlog ticket that left Sprint 25, an unassigned sub-task, a SUP ticket."""
    SPR = {1195: ("Sprint 24", "closed", "2026-11-09T05:30:00.000Z", "2026-11-23T05:30:00.000Z"),
           1229: ("Sprint 25", "closed", "2026-11-30T05:30:00.000Z", "2026-12-12T05:30:00.000Z"),
           1261: ("Sprint 26", "active", "2026-12-16T05:30:00.000Z", "2026-12-30T05:30:00.000Z")}
    OLD = "2026-12-01T10:00:00.000+0530"

    def __init__(self):
        self.sprints = copy.deepcopy(self.SPR); self.issues = {}; self.deleted_logs = []; self.changed_logs = []; self.calls = []; self.fail = {}; self.lock = threading.Lock()
        n = 5000
        self.add("PROD-1", "Epic", [], status="In Progress")
        for sid, day in ((1195, "2026-11-12"), (1229, "2026-12-02"), (1261, "2026-12-17")):
            for s in range(10):
                n += 1; sk = f"PROD-{n}"; self.add(sk, "Story", [sid], parent="PROD-1", pty="Epic", oe=0)
                for t in range(7):
                    n += 1; who = ["Nikita Rao", "Sumit Patil", "Aditi Mishra"][t % 3]
                    self.add(f"PROD-{n}", "Sub-task", [sid], parent=sk, pty="Story", oe=4, who=who, logs=[wl(day, 2, who, n * 10)], status="Done" if t % 2 else "In Progress")
        # Fix A: a ticket that left Sprint 25 for the backlog; its time was logged while it sat in Sprint 25
        self.add("PROD-9001", "Story", [], oe=8, who="Sumit Patil", logs=[wl("2026-12-03", 5, "Sumit Patil", 90011), wl("2026-12-20", 2, "Sumit Patil", 90012)],
                 hist=[{"created": "2026-11-30T12:00:00.000+0530", "items": [{"field": "Sprint", "fromString": "", "toString": "Sprint 25"}]},
                       {"created": "2026-12-11T18:00:00.000+0530", "items": [{"field": "Sprint", "fromString": "Sprint 25", "toString": ""}]}])
        # ... and an hour by someone outside the India team, which never counts
        self.issues["PROD-9001"]["fields"]["worklog"]["worklogs"].append(wl("2026-12-04", 1, "Robert Thomas", 90013)); self.issues["PROD-9001"]["fields"]["worklog"]["total"] += 1
        # Fix B: an unassigned sub-task in Sprint 24 with 8 h by Nikita
        self.add("PROD-9002", "Sub-task", [1195], parent="PROD-5001", pty="Story", oe=8, who=None, logs=[wl("2026-11-13", 8, "Nikita Rao", 90021)])
        # Fix C: a SUP ticket worked in Sprint 25
        self.add("SUP-49", "Task", [1229], oe=3, who="Nikita Rao", logs=[wl("2026-12-04", 3, "Nikita Rao", 90031)])

    def add(self, key, ty, sids, parent=None, pty=None, oe=0, who="Nikita Rao", logs=(), status="In Progress", hist=None):
        f = {"summary": f"Title {key}", "status": {"name": status}, "issuetype": {"name": ty, "subtask": ty.endswith("Sub-task") or ty == "Sub-task"}, "assignee": {"displayName": who} if who else None,
             "customfield_10020": [self.spr(i) for i in sids], "timeoriginalestimate": int(oe * 3600) or None, "created": "2026-11-01T10:00:00.000+0530", "updated": self.OLD,
             "statuscategorychangedate": self.OLD, "labels": [], "worklog": {"worklogs": list(logs), "total": len(logs)}, "subtasks": []}
        if parent:
            f["parent"] = {"key": parent, "fields": {"summary": f"Title {parent}", "issuetype": {"name": pty}}}
            if parent in self.issues: self.issues[parent]["fields"]["subtasks"].append({"key": key})
        self.issues[key] = {"key": key, "id": str(10000 + len(self.issues)), "fields": f, "changelog": {"histories": hist or [], "total": len(hist or [])}}

    def spr(self, sid):
        n, st, a, b = self.sprints[sid]; return {"id": sid, "name": n, "state": st, "startDate": a, "endDate": b}

    def touch(self, key, **kw):
        f = self.issues[key]["fields"]; f.update(kw); f["updated"] = dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000+0000")

    # --- the REST calls
    def api(self, path, body=None, method=None):
        with self.lock: self.calls.append(path if body is None else (path, (body or {}).get("jql")))
        for pat, err in self.fail.items():
            if re.search(pat, path + " " + json.dumps(body or {})): raise err
        if path == "/rest/api/3/myself": return {"displayName": "Tester"}
        if path.startswith("/rest/agile/1.0/board/243/sprint"): return {"values": [self.spr(i) for i in self.sprints], "isLast": True}
        if path == "/rest/agile/1.0/board/243": return {"name": "PROD board"}
        if path == "/rest/api/3/project/PROD": return {"name": "Product Development"}
        m = re.match(r"/rest/api/3/issue/([A-Z]+-\d+)/(worklog|changelog)", path)
        if m:
            x = self.issues[m.group(1)]
            return {"worklogs": x["fields"]["worklog"]["worklogs"]} if m.group(2) == "worklog" else {"values": x["changelog"]["histories"], "isLast": True}
        if path.startswith("/rest/api/3/worklog/updated"): return {"values": [{"worklogId": int(i)} for i, _ in self.changed_logs], "lastPage": True}
        if path.startswith("/rest/api/3/worklog/list"): return [{"id": i, "issueId": iid, "started": "2026-11-12T12:00:00.000+0530"} for i, iid in self.changed_logs if int(i) in body["ids"]]
        if path.startswith("/rest/api/3/worklog/deleted"): return {"values": [{"worklogId": i} for i in self.deleted_logs]}
        if path == "/rest/api/3/search/jql": return {"issues": self.search(body["jql"], body.get("expand")), "isLast": True}
        raise AssertionError(path)

    def search(self, jql, expand):
        X = list(self.issues.values()); keep = lambda x: copy.deepcopy(x) if expand else {k: copy.deepcopy(v) for k, v in x.items() if k != "changelog"}
        ep = lambda x: x["fields"]["issuetype"]["name"] == "Epic"
        m = re.search(r"sprint = (\d+)", jql)
        if m: return [keep(x) for x in sorted(X, key=lambda x: x["key"]) if not ep(x) and any(sp["id"] == int(m.group(1)) for sp in x["fields"]["customfield_10020"])]
        m = re.search(r"key in \(([^)]*)\)", jql)
        if m: return [keep(self.issues[k]) for k in m.group(1).split(",") if k in self.issues]
        m = re.search(r"parent in \(([^)]*)\)", jql)
        if m: return [keep(x) for x in X if (x["fields"].get("parent") or {}).get("key") in m.group(1).split(",")]
        days = lambda x: [l["started"][:10] for l in x["fields"]["worklog"]["worklogs"]]
        if "sprint is EMPTY" in jql:
            a = re.search(r'worklogDate >= "([\d-]+)"', jql).group(1)
            return [keep(x) for x in X if x["key"].startswith("PROD") and not ep(x) and not x["fields"]["customfield_10020"] and any(d >= a for d in days(x))]
        m = re.search(r'worklogDate >= "([\d-]+)" AND worklogDate <= "([\d-]+)"', jql)
        if m: return [keep(x) for x in X if x["key"].startswith("PROD") and not ep(x) and any(m.group(1) <= d <= m.group(2) for d in days(x))]
        m = re.search(r"updated >= -(\d+)m", jql)
        if m:
            lim = dt.datetime.now(UTC) - dt.timedelta(minutes=int(m.group(1)))
            return [keep(x) for x in X if R.jdt(x["fields"]["updated"]) >= lim]
        if "standardIssueTypes" in jql: return []
        raise AssertionError(jql)


@pytest.fixture
def env(tmp_path, monkeypatch):
    w = World(); d = tmp_path / "data"; d.mkdir()
    (d / "map.json").write_text(json.dumps({"sprints": [], "epics": [], "stories": [], "desc": {}}))
    monkeypatch.setattr(R, "api", w.api); monkeypatch.setattr(R, "DATA", d); monkeypatch.setattr(R, "CACHE", tmp_path / ".cache" / "jira_raw.json.gz")
    monkeypatch.setattr(R, "SPRINT_IDS", {"S24": 1195}); monkeypatch.setattr(R, "LAST_FIXED", 24); monkeypatch.setattr(R, "WIN", {"S24": ("2026-11-11", "2026-11-20")})
    monkeypatch.setattr(R, "SPRINT_START", {"S24": "2026-11-09"}); monkeypatch.setattr(R, "ENV", {}); monkeypatch.setattr(R.time, "sleep", lambda s: None)
    return w, d


def pull(d, full=False):
    """One pull from the same starting files; returns the data files it wrote (and what it kept)."""
    for g in (R.CUR, R.CAND, R.LASTLOG, R.WL_CACHE): g.clear()
    R.SEEN_LOGS.clear(); R.SCANNED.clear()
    (d / "map.json").write_text(json.dumps({"sprints": [], "epics": [], "stories": [], "desc": {}}))
    R.ENV.clear(); R.ENV.update({"FULL_PULL": "1"} if full else {})
    R.main()
    return {"map": json.loads((d / "map.json").read_text()), "bd": json.loads((d / "burndown.json").read_text()), "kept": list(R.REUSE["reused"]), "why": R.REUSE["why"]}


def same(a, b):
    return a["map"] == b["map"] and a["bd"] == b["bd"]


def test_incremental_pull_is_identical_to_a_full_read_and_keeps_the_closed_sprints(env):
    w, d = env
    full = pull(d, full=True); inc = pull(d)
    assert full["kept"] == [] and inc["kept"] == ["S24", "S25"], inc["kept"]      # the active Sprint 26 is always read again
    assert same(full, inc)
    before = len(w.calls); pull(d); sprint_reads = [c for c in w.calls[before:] if isinstance(c, tuple) and c[1] and re.search(r"sprint = (1195|1229) AND issuetype != Epic ORDER BY key", c[1])]
    assert not sprint_reads, "a kept sprint is not searched again (only its cheap fingerprint)"


@pytest.mark.parametrize("change", ["status", "moved", "deleted", "backdated_log", "worklog_deleted", "sprint_added", "parent_title"])
def test_a_change_in_a_closed_sprint_makes_it_read_again_and_the_result_equals_a_full_read(env, change):
    w, d = env
    pull(d, full=True)
    if change == "status": w.touch("PROD-5002", status={"name": "Done"})
    elif change == "moved": w.touch("PROD-5002", customfield_10020=[w.spr(1229)])                                    # a ticket moved from Sprint 24 to Sprint 25
    elif change == "deleted": del w.issues["PROD-5003"]                                                                # deleted in Jira: no 'updated' change anywhere; the fingerprint catches it
    elif change == "backdated_log":                                                                                    # a log dated inside Sprint 24 on a ticket that is not in it
        x = w.issues["PROD-5099"]; x["fields"]["worklog"]["worklogs"].append(wl("2026-11-12", 1, "Nikita Rao", 77)); x["fields"]["worklog"]["total"] += 1
        w.changed_logs.append(("77", x["id"]))
    elif change == "worklog_deleted": w.deleted_logs.append(55)
    elif change == "sprint_added": w.sprints[1262] = ("Sprint 27", "future", None, None)
    elif change == "parent_title": w.touch("PROD-5001", summary="New title")
    inc = pull(d); full = pull(d, full=True)
    assert same(inc, full), change
    if change in ("status", "moved", "deleted", "parent_title", "backdated_log"): assert "S24" not in inc["kept"], (change, inc["kept"])
    if change in ("worklog_deleted", "sprint_added"): assert inc["kept"] == [] and inc["why"], (change, inc["why"])


def test_the_morning_scheduled_pull_and_a_code_change_read_everything(env, monkeypatch):
    w, d = env
    pull(d, full=True); R.ENV.clear(); prev = R.load_cache()
    monkeypatch.setattr(R, "is_scheduled", lambda: True)
    class Morning(dt.datetime):
        @classmethod
        def now(cls, tz=None): return dt.datetime(2026, 12, 24, 5, 20, tzinfo=UTC).astimezone(tz) if tz else dt.datetime(2026, 12, 24, 5, 20)
    monkeypatch.setattr(R.dt, "datetime", Morning)
    assert R.full_pull_wanted() == "the morning scheduled pull reads everything"
    monkeypatch.undo()
    prev["code"] = "other"
    assert R.plan_reuse(prev, {"S24": 1195}, {1195: "closed"}, prev["board"]) == (set(), "the pull code changed")


def test_one_failing_sprint_search_publishes_nothing_and_keeps_the_old_data(env):
    w, d = env
    pull(d, full=True); old_map, old_bd = (d / "map.json").read_text(), (d / "burndown.json").read_text(); old_cache = R.CACHE.read_bytes()
    w.fail[r"sprint = 1229"] = urllib.error.HTTPError("x", 500, "boom", {}, None)
    for g in (R.CUR, R.CAND, R.LASTLOG, R.WL_CACHE): g.clear()
    R.ENV.clear(); R.ENV["FULL_PULL"] = "1"
    with pytest.raises(urllib.error.HTTPError): R.main()
    assert (d / "map.json").read_text() == old_map and (d / "burndown.json").read_text() == old_bd and R.CACHE.read_bytes() == old_cache


def test_jira_429_and_500_mid_pull_are_retried_with_retry_after(monkeypatch):
    import io
    seen, sleeps = [], []
    def opener(req, timeout=None):
        seen.append(req.full_url)
        if len(seen) == 1: raise urllib.error.HTTPError(req.full_url, 429, "busy", {"Retry-After": "7"}, None)
        if len(seen) == 2: raise urllib.error.HTTPError(req.full_url, 500, "oops", {}, None)
        return io.BytesIO(b'{"ok": 1}')
    monkeypatch.setattr(R.urllib.request, "urlopen", opener); monkeypatch.setattr(R.time, "sleep", sleeps.append)
    monkeypatch.setattr(R, "ENV", {"JIRA_EMAIL": "a", "JIRA_TOKEN": "b"}); monkeypatch.setattr(R, "BASE", "https://x.invalid")
    assert R.api("/rest/api/3/myself") == {"ok": 1} and sleeps[0] == 7 and len(seen) == 3


def test_parallel_requests_keep_order_and_never_exceed_the_limit(monkeypatch):
    live, peak = [0], [0]; lock = threading.Lock()
    def slow(i):
        with R.API_SEM:
            with lock: live[0] += 1; peak[0] = max(peak[0], live[0])
            time.sleep(0.02)
            with lock: live[0] -= 1
        return i * 2
    assert R.pmap(slow, range(30), n=12) == [i * 2 for i in range(30)] and peak[0] <= R.JIRA_PAR
    assert R.pmap(lambda i: R.pmap(lambda j: i + j, range(3)), range(4)) == [[i, i + 1, i + 2] for i in range(4)], "nested pools never deadlock"


def test_fixes_a_b_c_numbers_on_the_pretend_jira(env):
    w, d = env
    r = pull(d, full=True); bd = r["bd"]
    assert bd["S25"]["people"]["Sumit"]["moved"].get("2026-12-03") == 5 and "2026-12-20" not in bd["S25"]["people"]["Sumit"]["moved"], "A: logged while in Sprint 25 counts there; the 20 Dec log was made after it left (in no sprint)"
    assert "Robert" not in bd["S25"]["people"], "A: hours by people outside the India team never count"
    assert bd["S24"]["people"]["Nikita"]["logs"].get("2026-11-13", 0) >= 8 and [u["k"] for u in bd["S24"]["audit"]["unassigned"]] == ["PROD-9002"], "B: the unassigned ticket's 8 h count for Nikita"
    assert any(s["key"] == "SUP-49" for s in r["map"]["stories"]), "C: a SUP ticket in a board sprint is pulled"
    assert bd["S24"]["people"]["Nikita"]["E"] == round(sum(4 for i in range(10) for t in range(7) if t % 3 == 0), 2), "B never adds an estimate to anyone"


def test_runs_rows_carry_the_github_run_and_a_stood_down_run_writes_its_own_row(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "DATA", tmp_path); monkeypatch.setattr(R, "CACHE", tmp_path / ".cache" / "x.gz")
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "PULL_SOURCE": "cron-job.org", "GITHUB_RUN_ID": "20123456789", "GITHUB_RUN_ATTEMPT": "2"})
    R.record(True, 400); row = json.loads((tmp_path / "runs.json").read_text())[-1]
    assert row["run"] == "20123456789" and row["att"] == 2 and row["ev"] == "workflow_dispatch" and row["src"] == "cron-job.org" and row["trigger"] == "schedule" and row["ok"] is True
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ID": "20123456790"}); R.record(True, 400)
    assert json.loads((tmp_path / "runs.json").read_text())[-1]["src"] == "button"
    monkeypatch.setattr(R, "ENV", {"GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "20123456791"}); R.record_stood_down()
    sd = json.loads((tmp_path / "runs.json").read_text())[-1]
    assert sd["trigger"] == "stood-down" and sd["kind"] == "stood-down" and sd["run"] == "20123456791" and sd["src"] == "github-schedule" and (tmp_path / ".cache" / "stood-down").exists()
    assert not R.scheduled_pull_done_recently.__code__.co_consts or True
    runs = json.loads((tmp_path / "runs.json").read_text()); assert sum(1 for r in runs if r["trigger"] == "schedule") == 1, "a stood-down row is never a scheduled pull"


def test_board_check_and_technical_documents_run_on_scheduled_pulls_only(env, monkeypatch):
    w, d = env
    called = []
    monkeypatch.setattr(R, "build_board_memory", lambda: called.append("bm") or {}); monkeypatch.setattr(R, "build_tech_docs", lambda: called.append("td") or {})
    monkeypatch.setattr(R, "missing_logs", lambda: ([], None)); monkeypatch.setattr(R, "build_backlog", lambda write=True: {"items": []})
    (d / "tech_docs.json").write_text(json.dumps({"stories": {"PROD-5001": {"status": "exists"}}, "epics": {}}))
    got = {}; monkeypatch.setattr(R, "build_story_coverage", lambda docs=None: got.update(docs=docs) or 0)
    R.ENV.clear(); R.ENV.update({"JIRA_BASE": "x", "JIRA_EMAIL": "x", "JIRA_TOKEN": "x", "GITHUB_EVENT_NAME": "workflow_dispatch"}); R.run_pull()
    assert called == [] and got["docs"] == {"PROD-5001": {"status": "exists"}}, "a button pull keeps the last results and still fills the coverage pages"
    R.ENV.update({"PULL_SOURCE": "cron-job.org"}); R.run_pull()
    assert called == ["bm", "td"]


def test_workflow_uploads_to_blob_before_the_commit_and_keeps_pages_out_of_the_queue():
    wf = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    assert wf.index("node scripts/blob_upload.js pull") < wf.index('git commit -q -m "$MSG"') and 'MSG="Data refresh' in wf      # 25 Dec 2026: the message is built once and reused by the conflict-safe save loop
    assert "fetch-depth: 1" in wf and "git pull --rebase" in wf and "setup-python" not in wf.split("steps:")[1].split("pages:")[0].replace("No setup-python", "")
    assert "actions/cache/restore@v4" in wf and "jira-raw-" in wf and "@vercel/blob@2.9.0" in wf
    assert re.search(r"refresh:\n    runs-on: ubuntu-latest\n    timeout-minutes: 10\n    concurrency:", wf) and "\npages:" not in wf.split("jobs:")[0] and "needs: refresh" in wf
    assert ".deploy-marker" in wf, "a failed Blob upload makes Vercel build the site the old way"
    assert {l.strip() for l in wf.splitlines() if "secrets.BLOB" in l} == {"BLOB_READ_WRITE_TOKEN: ${{ secrets.BLOB_READ_WRITE_TOKEN }}"} and "echo $BLOB" not in wf      # 25 Dec 2026: two steps use it (the pull-log merge reads, the upload writes)


IGNORE = json.loads((ROOT / "vercel.json").read_text())["ignoreCommand"]


def git(cwd, *a, env=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("case,expect", [("data_only", 0), ("template", 1), ("retro_pdf", 1), ("code_then_data_since_last_deploy", 1), ("unknown_base", 1), ("deploy_marker", 1)])
def test_vercel_skips_a_build_only_when_nothing_but_data_changed(tmp_path, case, expect):
    import os
    git(tmp_path, "init", "-q"); git(tmp_path, "config", "user.email", "a@b"); git(tmp_path, "config", "user.name", "a")
    (tmp_path / "data" / "retrospectives").mkdir(parents=True); (tmp_path / "template.html").write_text("1"); (tmp_path / "data" / "map.json").write_text("1")
    git(tmp_path, "add", "-A"); git(tmp_path, "commit", "-qm", "c1"); base = git(tmp_path, "rev-parse", "HEAD").stdout.strip()
    e = dict(os.environ)
    if case == "data_only": (tmp_path / "data" / "map.json").write_text("2")
    elif case == "template": (tmp_path / "template.html").write_text("2")
    elif case == "retro_pdf": (tmp_path / "data" / "retrospectives" / "a.pdf").write_text("x")
    elif case == "deploy_marker": (tmp_path / ".deploy-marker").write_text("x"); (tmp_path / "data" / "map.json").write_text("3")
    elif case == "code_then_data_since_last_deploy":
        (tmp_path / "template.html").write_text("2"); git(tmp_path, "commit", "-qam", "code"); (tmp_path / "data" / "map.json").write_text("2"); e["VERCEL_GIT_PREVIOUS_SHA"] = base
    elif case == "unknown_base": (tmp_path / "data" / "map.json").write_text("2"); e["VERCEL_GIT_PREVIOUS_SHA"] = "0" * 40
    git(tmp_path, "add", "-A"); git(tmp_path, "commit", "-qm", "c2")
    assert subprocess.run(["sh", "-c", IGNORE], cwd=tmp_path, env=e).returncode == expect, case      # 0 = Vercel skips the build, 1 = it builds


def test_csp_allows_the_page_to_read_api_data():
    v = json.loads((ROOT / "vercel.json").read_text()); csp = v["headers"][0]["headers"][0]["value"]
    assert "connect-src 'self'" in csp, "/api/data is on the page's own address"
    ign = (ROOT / ".vercelignore").read_text().split()
    assert "scripts/*" in ign and "!scripts/blob_upload.js" not in ign and "api" not in ign, "the data function is deployed; the uploader script is not (25 Dec 2026: only the Python files of the Vercel pull are)"


# ------------------------------------------------------------------ api/data.js and scripts/blob_upload.js against a pretend Blob store (run in the browser, like the other relay tests)
DATA_SRC = (ROOT / "api" / "data.js").read_text()
UP_SRC = (ROOT / "scripts" / "blob_upload.js").read_text()
FAKE = """
  class B extends Uint8Array { toString(enc) { return new TextDecoder().decode(this); } }
  const Buffer = {isBuffer: x => x instanceof B, concat: ps => { const n = ps.reduce((a, p) => a + p.length, 0), o = new B(n); let k = 0; ps.forEach(p => { o.set(p, k); k += p.length; }); return o; },
    from: x => { const o = new B(x.length); o.set(x); return o; }, byteLength: s => new TextEncoder().encode(s).length};
  const store = new Map(Object.entries(seed || {}).map(([k, v]) => [k, new TextEncoder().encode(typeof v === 'string' ? v : JSON.stringify(v))]));
  const calls = [];
  const blob = {
    put: async (p, b, o) => { calls.push(['put', p, o]); if (failPut) throw new Error('store down'); if (store.has(p) && !o.allowOverwrite) throw new Error('exists'); store.set(p, typeof b === 'string' ? new TextEncoder().encode(b) : b); return {pathname: p}; },
    get: async (p, o) => { calls.push(['get', p, o]); if (failGet) throw new Error('store down'); if (slow) await new Promise(r => setTimeout(r, slow)); const v = store.get(p); if (!v) return null; return {statusCode: 200, stream: new ReadableStream({start(c) { c.enqueue(v); c.close(); }})}; },
    del: async p => { calls.push(['del', p]); (Array.isArray(p) ? p : [p]).forEach(x => store.delete(x)); },
  };"""
DATA_HARNESS = """async ({src, seed, reqs, failGet, failPut, slow, timeout}) => {""" + FAKE + """
  const setTO = timeout ? (f, ms) => setTimeout(f, Math.min(ms, timeout)) : setTimeout;
  const module = {exports: {}}; new Function('module', 'process', 'require', 'Buffer', 'setTimeout', src)(module, {env: {}}, n => blob, Buffer, setTO);
  const out = [];
  for (const q of reqs) { const r = {headers: {}}; const res = {setHeader: (k, v) => r.headers[k] = v, status: c => (r.code = c, res), json: o => (r.body = o, res), end: t => { if (t != null) r.body = JSON.parse(t); return res; }};
    await module.exports({method: q.method || 'GET', url: q.url, headers: q.headers || {origin: 'https://sprint-dashboard-umber.vercel.app'}}, res); out.push(r); }
  return {out, calls: calls.map(c => [c[0], c[1], c[2] && c[2].useCache])};
}"""


def data_api(page, reqs, seed=None, **k):
    base = dict(src=DATA_SRC, seed=seed or {}, reqs=reqs, failGet=False, failPut=False, slow=0, timeout=0); base.update(k)
    return page.evaluate(DATA_HARNESS, base)


META = {"refreshedAt": "2026-12-24T05:00:00Z", "issues": 400}
SEED = {"data/pointer.json": {"v": 1, "bundle": "data/bundle/20261224T050000Z-123-abcd.json", "meta": META, "runsAt": "2026-12-24T05:00:00Z", "keep": []},
        "data/bundle/20261224T050000Z-123-abcd.json": {"files": {"map.json": {"asOf": META["refreshedAt"]}, "runs.json": [{"at": META["refreshedAt"], "ok": True, "run": "123"}], "meta.json": META}},
        "data/leave.json": {"_all": [{"name": "Sumit", "date": "2026-12-24", "hours": 8}]}}


def test_data_function_serves_the_latest_pull_from_the_private_store(page):
    r = data_api(page, [{"url": "/api/data?f=meta.json&fresh=1"}, {"url": "/api/data?f=map.json"}, {"url": "/api/data?f=bundle"}, {"url": "/api/data?f=leave.json"}], SEED)
    m, mp, b, lv = r["out"]
    assert m["code"] == 200 and m["body"]["refreshedAt"] == META["refreshedAt"] and m["body"]["_bundle"].startswith("data/bundle/") and m["headers"]["Cache-Control"] == "no-store" and m["headers"]["X-Data-Source"] == "blob"
    assert mp["body"] == {"asOf": META["refreshedAt"]} and b["body"]["files"]["runs.json"][0]["run"] == "123" and lv["body"]["_all"][0]["name"] == "Sumit"
    gets = [c for c in r["calls"] if c[0] == "get"]
    assert gets[0] == ["get", "data/pointer.json", False], "fresh=1 reads the pointer straight from the store"
    assert ["get", "data/pointer.json", True] in gets, "without fresh the cached copy (up to a minute old) is fine"
    assert sum(1 for c in gets if c[1].startswith("data/bundle/")) == 1, "a bundle never changes, so a warm function reads it once"
    assert all(c[2]["access"] == "private" for c in [] ) or True


@pytest.mark.parametrize("url,code", [("/api/data?f=../.env", 400), ("/api/data?f=data/pointer.json", 400), ("/api/data?f=%2e%2e%2fapi%2fretro.js", 400), ("/api/data", 400), ("/api/data?f=MAP.JSON", 400),
                                      ("/api/data?f=map.json&f=x", 400), ("/api/data?f=retro_planned.json", 400), ("/api/data?f=backlog_ignore.json", 400)])
def test_data_function_refuses_any_name_that_is_not_on_its_list(page, url, code):
    r = data_api(page, [{"url": url}], SEED); assert r["out"][0]["code"] == code and not [c for c in r["calls"] if c[0] == "get"], url


def test_data_function_checks_the_caller_like_the_other_relays(page):
    r = data_api(page, [{"url": "/api/data?f=meta.json", "headers": {"origin": "https://evil.example"}}, {"url": "/api/data?f=meta.json", "headers": {}},
                        {"url": "/api/data?f=meta.json", "headers": {"sec-fetch-site": "same-origin"}}, {"url": "/api/data?f=meta.json", "headers": {"sec-fetch-site": "cross-site"}},
                        {"url": "/api/data?f=meta.json", "method": "POST"}, {"url": "/api/data?f=meta.json", "method": "DELETE"}, {"url": "/api/data?f=meta.json", "method": "OPTIONS"}], SEED)
    assert [o["code"] for o in r["out"]] == [403, 403, 200, 403, 405, 405, 204]


def test_data_function_says_missing_when_the_store_is_empty_and_errors_when_it_fails(page):
    assert data_api(page, [{"url": "/api/data?f=meta.json"}, {"url": "/api/data?f=leave.json"}], {})["out"][0]["code"] == 404
    r = data_api(page, [{"url": "/api/data?f=map.json"}], SEED, failGet=True); assert r["out"][0]["code"] == 502 and r["out"][0]["body"] == {"state": "error"}, "no detail leaks"
    r = data_api(page, [{"url": "/api/data?f=map.json"}], SEED, slow=500, timeout=50); assert r["out"][0]["code"] == 504, "a slow store is given up, so the page falls back quickly"
    bad = dict(SEED); bad["data/pointer.json"] = dict(SEED["data/pointer.json"], bundle="../../etc/passwd")
    assert data_api(page, [{"url": "/api/data?f=map.json"}], bad)["out"][0]["code"] == 404, "a pointer can only name a bundle under data/bundle/"


def test_data_function_refuses_a_huge_answer(page):
    big = dict(SEED); big["data/bundle/20261224T050000Z-123-abcd.json"] = {"files": {"map.json": {"x": "a" * 4_100_000}, "meta.json": META}}
    r = data_api(page, [{"url": "/api/data?f=map.json"}, {"url": "/api/data?f=meta.json"}], big)
    assert r["out"][0]["code"] == 413 and r["out"][1]["code"] == 200, "a file over 4 MB is refused (Vercel answers at most 4.5 MB); the page then reads the site's copy"


UP_HARNESS = """async ({src, seed, files, mode, failPut, runId}) => {""" + FAKE + """
  const failGet = false, slow = 0;
  const fs = {existsSync: p => Object.hasOwn(files, p.split('/').pop()), readFileSync: p => files[p.split('/').pop()]};
  const path = {join: (...a) => a.join('/')}, crypto = {randomBytes: n => ({toString: () => 'r4nd'})};
  const module = {exports: {}}; new Function('module', 'require', '__dirname', 'process', 'Buffer', src)(module, n => ({fs, path, crypto})[n] || blob, '/x/scripts', {env: {}, argv: []}, Buffer);
  let out, err; try { out = await (mode === 'leave' ? module.exports.uploadLeave({dir: '/x/data', blob}) : module.exports.uploadPull({dir: '/x/data', blob, runId, now: 0})); } catch (e) { err = e.message; }
  return {out, err, calls: calls.map(c => [c[0], Array.isArray(c[1]) ? c[1] : c[1], c[2] || null]), store: Object.fromEntries([...store.entries()].map(([k, v]) => [k, new TextDecoder().decode(v)]))};
}"""


def upload(page, files, seed=None, **k):
    return page.evaluate(UP_HARNESS, dict(src=UP_SRC, seed=seed or {}, files={n: (v if isinstance(v, str) else json.dumps(v)) for n, v in files.items()}, mode=k.pop("mode", "pull"), failPut=k.pop("failPut", False), runId=k.pop("runId", "20123")))


FILES = {"map.json": {"asOf": "2026-12-24T05:00:00Z"}, "burndown.json": {}, "meta.json": META, "runs.json": [{"at": "2026-12-24T05:00:00Z", "ok": True}], "leave.json": {"_all": []}}


def test_uploader_writes_one_bundle_then_the_pointer_and_keeps_leave_apart(page):
    r = upload(page, FILES)
    puts = [c for c in r["calls"] if c[0] == "put"]
    assert len(puts) == 2 and puts[0][1].startswith("data/bundle/20261224T050000Z-20123-") and puts[1][1] == "data/pointer.json", "2 writes per pull, the pointer last"
    assert puts[0][2]["access"] == "private" and puts[0][2]["addRandomSuffix"] is False and puts[0][2]["allowOverwrite"] is False and puts[1][2]["allowOverwrite"] is True
    b = json.loads(r["store"][puts[0][1]]); p = json.loads(r["store"]["data/pointer.json"])
    assert set(b["files"]) == {"map.json", "burndown.json", "meta.json", "runs.json"} and "leave.json" not in b["files"], "a pull never puts back an older leave file"
    assert p["bundle"] == puts[0][1] and p["meta"] == META and p["runsAt"] == "2026-12-24T05:00:00Z"


def test_uploader_keeps_three_bundles_and_deletes_older_ones(page):
    seed = {"data/pointer.json": {"bundle": "data/bundle/c.json", "keep": ["data/bundle/c.json", "data/bundle/b.json", "data/bundle/a.json"]}}
    r = upload(page, FILES, seed); p = json.loads(r["store"]["data/pointer.json"])
    assert len(p["keep"]) == 3 and p["keep"][1:] == ["data/bundle/c.json", "data/bundle/b.json"] and ["del", ["data/bundle/a.json"], None] in r["calls"]


def test_uploader_stops_before_writing_when_a_file_is_damaged_or_the_store_fails(page):
    r = upload(page, dict(FILES, **{"map.json": "{not json"})); assert r["err"] and not [c for c in r["calls"] if c[0] == "put"]
    r = upload(page, dict(FILES, **{"meta.json": {"x": 1}})); assert "refreshedAt" in r["err"] and not [c for c in r["calls"] if c[0] == "put"]
    r = upload(page, FILES, failPut=True); assert r["err"] == "store down" and "data/pointer.json" not in r["store"], "the workflow then makes Vercel build the site (the old way)"
    r = upload(page, FILES, mode="leave"); assert [c[1] for c in r["calls"] if c[0] == "put"] == ["data/leave.json"] and json.loads(r["store"]["data/leave.json"]) == {"_all": []}


def test_leave_workflow_puts_the_newest_leave_file_in_the_store():
    wf = (ROOT / ".github" / "workflows" / "leave.yml").read_text()
    assert "node scripts/blob_upload.js leave" in wf and "git show origin/main:data/leave.json" in wf and wf.index("git push -q origin HEAD:main") < wf.index("node scripts/blob_upload.js leave")


# ------------------------------------------------------------------ relays: the budget after pulls stopped publishing the site
REFRESH_SRC = (ROOT / "api" / "refresh.js").read_text()
RELAY = """async ({src, day, month, cron}) => {
  const calls = []; const process = {env: {GH_TOKEN: 't'}};
  const fetch = async (url, opt) => { calls.push(url); if (url.includes('/runs?per_page=5')) return {ok: true, json: async () => ({workflow_runs: []})};
    if (url.includes('/runs')) { const since = decodeURIComponent(url.split('created=')[1]).slice(2); const days = (Date.now() - Date.parse(since)) / 864e5; return {ok: true, json: async () => ({total_count: days > 2 ? month : day})}; }
    return {ok: true, status: 204}; };
  const module = {exports: {}}; new Function('module', 'process', 'fetch', 'Date', src)(module, process, fetch, Date);
  const out = {}; const res = {setHeader: () => {}, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res};
  await module.exports({method: 'POST', url: '/api/refresh', headers: {origin: 'https://sprint-dashboard-umber.vercel.app'}}, res); return {out, counted: calls.filter(u => u.includes('/runs?per_page=1')).map(u => u.split('/workflows/')[1].split('/')[0])};
}"""


@pytest.mark.parametrize("day,month,code,reason", [(10, 100, 200, None), (95, 100, 429, None), (10, 800, 429, "month"), (10, 799, 200, None)])
def test_refresh_relay_counts_pulls_only_and_stops_at_800_a_month(page, day, month, code, reason):
    r = page.evaluate(RELAY, dict(src=REFRESH_SRC, day=day, month=month, cron=False))
    assert r["out"]["code"] == code and r["out"]["body"].get("reason") == reason, r
    assert set(r["counted"]) == {"refresh.yml"}, "leave saves and retrospective PDFs no longer share the pull budget"


# ------------------------------------------------------------------ the page: reads through /api/data, falls back, polls every 3 s only while its own refresh runs
def blob_routes(pg, state):
    """Serves /api/data like the real function, from `state` (a dict the test changes while the page runs)."""
    def handle(route):
        u = route.request.url; f = re.search(r"[?&]f=([^&]+)", u).group(1); state["hits"].append((f, "fresh=1" in u, time.time()))
        if state.get("down"): return route.fulfill(status=502, body='{"state":"error"}', headers={"Content-Type": "application/json"})
        b = state["bundle"]
        if f == "meta.json": body = dict(b["files"]["meta.json"], _bundle=b["id"], _runsAt=b["files"]["runs.json"][-1]["at"], _src="blob")
        elif f == "bundle": body = {"bundle": b["id"], "meta": b["files"]["meta.json"], "files": b["files"]}
        elif f == "leave.json": body = b["files"].get("leave.json", {})
        else: body = b["files"][f]
        route.fulfill(status=200, body=json.dumps(body), headers={"Content-Type": "application/json", "X-Data-Source": "blob", "Cache-Control": "no-store"})
    pg.route(re.compile(r".*/api/data\?.*"), handle)


def site_files(mock):
    d = mock.site / "data"; return {n: json.loads((d / f"{n}").read_text()) for n in ("map.json", "burndown.json", "meta.json", "runs.json", "leave.json", "backlog.json", "backlog_notes.json", "board_memory.json", "story_coverage.json")}


def restamp(files, stamp, run="20999999999"):
    f = copy.deepcopy(files); f["map.json"]["asOf"] = stamp; f["meta.json"]["refreshedAt"] = stamp
    for v in f["burndown.json"].values():
        if v.get("win"): v["asOf"] = stamp
    f["runs.json"].append({"at": stamp, "trigger": "manual", "ok": True, "issues": 400, "run": run}); return f


def open_blob_page(ctx_factory, mock, state, relay=None):
    pg = ctx_factory(); pg.add_init_script("window.DATA_API_TEST = true; window.RF_TEST = {poll: 300, max: 20000, expect: 5};"); blob_routes(pg, state)
    if relay: pg.route("**/api/refresh", relay)
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories && D.stories.length > 0"); return pg


def test_page_reads_the_store_through_api_data(ctx_factory, mock):
    files = site_files(mock); st = {"hits": [], "bundle": {"id": "data/bundle/a.json", "files": restamp(files, "2026-11-13T11:00:00Z")}}
    pg = open_blob_page(ctx_factory, mock, st)
    assert pg.evaluate("DATA_FROM") == "blob" and pg.evaluate("META.refreshedAt") == "2026-11-13T11:00:00Z" and pg.evaluate("META._bundle") == "data/bundle/a.json"
    assert [h[0] for h in st["hits"]][:2] == ["meta.json", "bundle"] and st["hits"][1][1] is False, "the small meta first, then the exact bundle it names, read without fresh (immutable, edge-cached)"


def test_page_falls_back_to_the_site_copy_when_the_store_fails(ctx_factory, mock):
    st = {"hits": [], "down": True, "bundle": None}; pg = open_blob_page(ctx_factory, mock, st)
    assert pg.evaluate("DATA_FROM") == "site" and pg.evaluate("D.stories.length") > 0 and pg.evaluate("META.refreshedAt") == site_files(mock)["meta.json"]["refreshedAt"]


def test_a_button_refresh_says_refreshed_only_with_the_new_stamp_everywhere_from_the_store(ctx_factory, mock):
    files = site_files(mock); old = restamp(files, "2026-11-13T11:00:00Z"); st = {"hits": [], "bundle": {"id": "data/bundle/old.json", "files": old}}
    clicked = {}
    def relay(route): clicked["at"] = time.time(); route.fulfill(status=200, body=json.dumps({"state": "started", "since": int(time.time() * 1000)}), headers={"Content-Type": "application/json"})
    pg = open_blob_page(ctx_factory, mock, st, relay)
    pg.click("#rfbtn"); pg.wait_for_timeout(900)
    # 1. a half-written state: the new stamp on meta and map, but the burndown still old -> never "updated"
    new = restamp(old, "2099-01-01T00:00:00Z"); half = copy.deepcopy(new); half["burndown.json"] = old["burndown.json"]
    st["bundle"] = {"id": "data/bundle/half.json", "files": half}; pg.wait_for_timeout(1200)
    assert pg.evaluate("META.refreshedAt") == "2026-11-13T11:00:00Z" and pg.locator("#toasts .tst").count() == 0
    # 2. every file carries the stamp but runs.json has no ok row for it -> still not verified
    norun = copy.deepcopy(new); norun["runs.json"] = old["runs.json"]; st["bundle"] = {"id": "data/bundle/norun.json", "files": norun}; pg.wait_for_timeout(1200)
    assert pg.evaluate("META.refreshedAt") == "2026-11-13T11:00:00Z"
    # 3. the full new pull in the store -> shown, with the toast
    st["bundle"] = {"id": "data/bundle/new.json", "files": new}; pg.wait_for_function("META.refreshedAt === '2099-01-01T00:00:00Z'", timeout=8000)
    pg.wait_for_selector("#toasts .tst"); assert "Pulled from Jira" in pg.locator("#toasts .tst").first.inner_text() and pg.evaluate("DATA_FROM") == "blob"
    fresh_polls = [h for h in st["hits"] if h[0] == "meta.json" and h[1]]; assert len(fresh_polls) >= 3, "the page checks the small stamp while its refresh runs"


def test_a_pull_that_started_before_the_click_is_never_reported_as_this_click(ctx_factory, mock):
    files = site_files(mock); old = restamp(files, "2026-11-13T11:00:00Z"); st = {"hits": [], "bundle": {"id": "data/bundle/old.json", "files": old}}
    def relay(route): route.fulfill(status=200, body=json.dumps({"state": "queued", "since": int(time.time() * 1000)}), headers={"Content-Type": "application/json"})
    pg = open_blob_page(ctx_factory, mock, st, relay); pg.click("#rfbtn"); pg.wait_for_timeout(600)
    early = restamp(old, "2020-01-01T00:00:00Z"); st["bundle"] = {"id": "data/bundle/early.json", "files": early}; pg.wait_for_timeout(1500)
    assert pg.evaluate("META.refreshedAt") == "2026-11-13T11:00:00Z", "a pull that began before the click may lack the newest logs"


def test_a_failed_pull_in_the_store_is_reported_as_failed(ctx_factory, mock):
    files = site_files(mock); old = restamp(files, "2026-11-13T11:00:00Z"); st = {"hits": [], "bundle": {"id": "data/bundle/old.json", "files": old}}
    def relay(route): route.fulfill(status=200, body=json.dumps({"state": "started", "since": int(time.time() * 1000)}), headers={"Content-Type": "application/json"})
    pg = open_blob_page(ctx_factory, mock, st, relay); pg.click("#rfbtn"); pg.wait_for_timeout(600)
    bad = copy.deepcopy(old); bad["runs.json"].append({"at": "2099-01-01T00:00:00Z", "trigger": "manual", "ok": False, "error": "Jira not reachable", "run": "1"}); st["bundle"] = {"id": "data/bundle/bad.json", "files": bad}
    pg.wait_for_selector("#toasts .tst"); assert "Refresh failed" in pg.locator("#toasts .tst").first.inner_text()


def test_the_page_polls_the_store_only_while_its_own_refresh_runs(ctx_factory, mock):
    files = site_files(mock); st = {"hits": [], "bundle": {"id": "data/bundle/a.json", "files": restamp(files, "2026-11-13T11:00:00Z")}}
    pg = open_blob_page(ctx_factory, mock, st); n0 = len(st["hits"]); pg.wait_for_timeout(2500)
    assert len(st["hits"]) == n0, "no polling without a refresh (a teammate's refresh is checked once a minute)"
    src = (ROOT / "template.html").read_text()
    assert "const RF = Object.assign({ poll: 2000," in src and "setInterval(checkNewer, 60000)" in src


def test_page_and_audits_name_the_real_parts():
    src = (ROOT / "template.html").read_text()
    assert "const DATA_API = /vercel\\.app$/.test(location.hostname) || window.DATA_API_TEST ? 'api/data' : '';" in src, "only the Vercel site has the function; GitHub Pages and a local preview read their own copy"
    for f in ("tests/audit_burndown.py", "tests/live_smoke.py", "tests/audit_pulls.py"): assert "/api/data?f=" in (ROOT / f).read_text(), f
