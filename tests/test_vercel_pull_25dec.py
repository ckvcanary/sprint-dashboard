"""The Vercel pull (25 Dec 2026): a Refresh click reads Jira inside a Vercel function (api/pull.py -> scripts/vercel_pull.py -> scripts/refresh.py)
and api/refresh.js falls back to the GitHub Actions pull when it cannot. Everything runs against a pretend Jira, a pretend Blob store and a pretend GitHub
(tests/vercel_pull_fakes.py); nothing reaches a real service, and no test here builds or opens index.html.

What is proven:
  * same outputs: the Vercel path and the GitHub path give the same data files for the same Jira (full pull, then an incremental pull from the cache kept in the store)
  * proof row: the pull-log row carries ev=vercel, src=button-vercel, the pull id (also in the bundle name and the pointer) and the Vercel request id
  * one pull at a time: concurrent clicks never overlap their Jira reads; a click that arrives before a pull starts joins it, a click during a pull gets its own pull after it
  * lock: an expired lock is taken over, a held lock makes a click give up as "busy" (and the relay then uses GitHub); the lock is always given back
  * limits: 95 pulls in 24 hours and the monthly Blob write budget stop a click before Jira is read
  * failures: a Jira error or a timeout publishes nothing and leaves the store as it was; the relay then starts the GitHub pull in the same request
  * the pointer only moves forward (both uploaders), and api/pull.py refuses any call without the key that only api/refresh.js can work out"""
import json, os, pathlib, re, shutil, subprocess, sys, threading, time
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import vercel_pull as VP  # noqa: E402
import vercel_pull_fakes as F  # noqa: E402
from test_fast_refresh_24dec import World, wl  # noqa: E402

pytestmark = pytest.mark.guard
START = {"map.json": {"sprints": [], "epics": [], "stories": [], "desc": {}}, "runs.json": [], "meta.json": {"refreshedAt": "2026-12-20T00:00:00Z"}}
OUT_FILES = ["map.json", "burndown.json", "backlog.json", "story_coverage.json"]


@pytest.fixture
def world():
    w = World(); js = F.JiraServer(w); bs = F.BlobServer()
    bs.put_json("data/bundle/seed.json", {"files": START})
    bs.put_json("data/pointer.json", {"v": 1, "bundle": "data/bundle/seed.json", "meta": START["meta.json"], "keep": ["data/bundle/seed.json"]})
    env = {"JIRA_BASE": js.url, "JIRA_EMAIL": "a@b", "JIRA_TOKEN": "t", "BLOB_READ_WRITE_TOKEN": bs.TOKEN, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    yield w, js, bs, env
    js.close(); bs.close()


def vpull(bs, env, click=None, **k):
    return VP.pull(VP.now_ms() if click is None else click, k.pop("req", "bom1::req1"), env=env, blob=bs.client(), **k)


def latest(bs):
    p = bs.json("data/pointer.json"); return p, bs.json(p["bundle"])["files"]


def norm(obj, stamp):
    return json.loads(json.dumps(obj).replace(stamp, "STAMP"))


def github_pull(d, cache, env):
    """The GitHub Actions path for a button click: python3 scripts/refresh.py on a checked-out data/ (here a temp folder), as refresh.yml runs it."""
    e = {k: env[k] for k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN", "PATH")}
    e.update({"DASH_DATA_DIR": str(d), "DASH_CACHE_FILE": str(cache), "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_ACTOR": "ckvcanary", "PYTHONDONTWRITEBYTECODE": "1"})
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "refresh.py")], env=e, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return {n: json.loads((d / n).read_text()) for n in OUT_FILES + ["meta.json", "runs.json"]}


# ------------------------------------------------------------------ same outputs as the GitHub path
def test_vercel_and_github_paths_write_the_same_data_for_the_same_jira(world, tmp_path):
    w, js, bs, env = world
    d = tmp_path / "gh" / "data"; d.mkdir(parents=True); cache = tmp_path / "gh" / ".cache" / "jira_raw.json.gz"
    for n, v in START.items(): (d / n).write_text(json.dumps(v))
    for n in ("leave.json",) + tuple(VP.LOCAL_ONLY):      # the Vercel path reads these from the deployed copy when the store has none
        if (ROOT / "data" / n).exists(): shutil.copy(ROOT / "data" / n, d / n)
    for rnd in ("full", "incremental"):
        if rnd == "incremental":      # something changes in Jira between the two pulls: a new time log on an active-sprint task
            k = next(k for k, x in w.issues.items() if any(s["id"] == 1261 for s in x["fields"]["customfield_10020"]) and x["fields"]["issuetype"]["subtask"])
            w.issues[k]["fields"]["worklog"]["worklogs"].append(wl("2026-12-18", 3, "Sumit Patil", 777001)); w.issues[k]["fields"]["worklog"]["total"] += 1; w.touch(k)
        gh = github_pull(d, cache, env)
        code, out = vpull(bs, env); assert code == 200 and out["state"] == "done", out
        _, vf = latest(bs)
        for n in OUT_FILES:
            assert norm(vf[n], out["stamp"]) == norm(gh[n], gh["meta.json"]["refreshedAt"]), f"{rnd}: {n} differs between the Vercel and the GitHub path"
        vm, gm = dict(vf["meta.json"]), dict(gh["meta.json"])
        for m in (vm, gm): m.pop("refreshedAt"); m.pop("by")
        assert vm == gm, rnd
        vr, gr = vf["runs.json"][-1], gh["runs.json"][-1]
        assert vr["mode"] == gr["mode"] == ("full" if rnd == "full" else "incremental") and vr["kept"] == gr["kept"] and vr["issues"] == gr["issues"], (vr, gr)
    assert any(o[0] == "put" and o[1] == VP.CACHE_BLOB for o in bs.ops), "the Jira read cache went to the store, so the next Vercel pull is incremental"


def test_proof_row_names_the_pull_and_the_vercel_request(world):
    w, js, bs, env = world
    code, out = vpull(bs, env, req="bom1::iad1::abc123")
    p, f = latest(bs); row = f["runs.json"][-1]
    assert row["ev"] == "vercel" and row["src"] == "button-vercel" and row["pull"] == out["pull"] == p["pull"]["id"] and row["req"] == "bom1::iad1::abc123"
    assert re.fullmatch(r"vp[0-9a-f]{18}", row["pull"]) and "-" + row["pull"] + "-" in p["bundle"] and row["at"] == out["stamp"] == p["meta"]["refreshedAt"] == f["map.json"]["asOf"]
    assert row["bw"] == 3 and set(row["stages"]) == {"lockMs", "inputsMs"} and "run" not in row and row["trigger"] == "manual" and row["by"] == "Refresh button"
    assert p["src"] == "vercel" and isinstance(p["pull"]["startMs"], int) and p["runsAt"] == row["at"]
    assert all(v["asOf"] == out["stamp"] for v in f["burndown.json"].values() if isinstance(v, dict) and v.get("win")), "every file carries the one stamp the page checks"
    assert bs.json(VP.LOCK_BLOB) is None, "the lock is given back"


def test_pull_starts_after_the_click_and_writes_two_files_plus_the_lock(world):
    w, js, bs, env = world
    click = VP.now_ms(); n0 = len(bs.writes())
    code, out = vpull(bs, env, click=click)
    p, _ = latest(bs)
    assert p["pull"]["startMs"] >= click and VP.parse_iso_ms(out["stamp"]) >= click - 1000, "the page accepts only a pull that started after its click"
    kinds = [o[1].split("/")[1] for o in bs.writes()[n0:]]
    assert sorted(kinds) == ["bundle", "cache", "lock", "pointer.json"], kinds      # the first pull also stores the Jira read cache
    assert kinds.index("pointer.json") > kinds.index("bundle"), "the pointer is written after the bundle"
    n1 = len(bs.writes()); vpull(bs, env)
    assert sorted(o[1].split("/")[1] for o in bs.writes()[n1:]) == ["bundle", "lock", "pointer.json"], "a later pull writes 3 files: the cache is kept while it is fresh"


# ------------------------------------------------------------------ one pull at a time
def test_clicks_at_the_same_moment_share_one_pull(world):
    w, js, bs, env = world; js.delay = 0.02
    click = VP.now_ms() - 50
    res = []
    th = [threading.Thread(target=lambda: res.append(vpull(bs, env, click=click))) for _ in range(3)]
    for t in th: t.start()
    for t in th: t.join()
    states = sorted(o["state"] for c, o in res)
    assert states == ["done", "joined", "joined"], states
    assert len({o["stamp"] for c, o in res}) == 1 and len([o for o in bs.writes() if o[1].startswith("data/bundle/")]) == 1, "one Jira read, one bundle"


def test_a_click_during_a_pull_gets_its_own_pull_after_it_never_overlapping(world):
    w, js, bs, env = world; js.delay = 0.03
    res = {}
    a = threading.Thread(target=lambda: res.__setitem__("a", vpull(bs, env))); a.start()
    for _ in range(200):      # wait until the first pull holds the lock and has started reading Jira
        p = bs.json(VP.LOCK_BLOB)
        if p and len(w.calls) > 3: break
        time.sleep(0.02)
    click_b = VP.now_ms()
    b = threading.Thread(target=lambda: res.__setitem__("b", vpull(bs, env, click=click_b))); b.start(); a.join(); b.join()
    (ca, oa), (cb, ob) = res["a"], res["b"]
    assert oa["state"] == "done" and ob["state"] == "done" and ob["stages"]["waited"] is True, (oa, ob)
    p, f = latest(bs)
    assert p["pull"]["id"] == ob["pull"] and p["pull"]["startMs"] >= click_b, "the second click is answered by a pull that started after it"
    rows = [r for r in f["runs.json"] if r.get("ev") == "vercel"]
    assert [r["pull"] for r in rows] == [oa["pull"], ob["pull"]], "both rows kept, in order: the second pull read the first one's bundle after the lock"


def test_an_expired_lock_is_taken_over_and_a_live_one_makes_the_click_give_up(world, monkeypatch):
    w, js, bs, env = world
    bs.put_json(VP.LOCK_BLOB, {"id": "vpdead", "at": 1, "exp": VP.now_ms() - 1000}, etag='"dead"')
    code, out = vpull(bs, env); assert code == 200 and out["state"] == "done"
    assert any(o[0] == "put" and o[1] == VP.LOCK_BLOB and o[2].get("x-if-match") == '"dead"' for o in bs.ops), "taken over only if nobody else did first"
    assert bs.json(VP.LOCK_BLOB) is None
    monkeypatch.setattr(VP, "WAIT_FOR_LOCK_S", 1.0)
    bs.put_json(VP.LOCK_BLOB, {"id": "vplive", "at": VP.now_ms(), "exp": VP.now_ms() + 60000}, etag='"live"')
    n0 = len(js.world.calls); code, out = vpull(bs, env)
    assert code == 503 and out["state"] == "busy" and len(js.world.calls) == n0, "no Jira read while another pull holds the lock"
    assert bs.json(VP.LOCK_BLOB)["id"] == "vplive", "someone else's lock is never deleted"


def test_the_lock_is_given_back_after_a_failure_and_a_failure_publishes_nothing(world):
    w, js, bs, env = world
    before = bs.json("data/pointer.json"); js.fail_auth = True
    code, out = vpull(bs, env)
    assert code == 502 and out["state"] == "error" and bs.json("data/pointer.json") == before and not [o for o in bs.writes() if o[1].startswith("data/bundle/")]
    assert bs.json(VP.LOCK_BLOB) is None


def test_a_pull_that_runs_out_of_time_is_stopped_and_publishes_nothing(world):
    w, js, bs, env = world; js.delay = 1.0
    before = bs.json("data/pointer.json")
    t = time.time(); code, out = vpull(bs, env, deadline_s=VP.UPLOAD_RESERVE_S + 2)
    assert code == 502 and "timed out" in out.get("log", "") and time.time() - t < 15
    assert bs.json("data/pointer.json") == before and bs.json(VP.LOCK_BLOB) is None


def test_store_down_answers_an_error_so_the_relay_uses_github(world):
    w, js, bs, env = world; bs.fail.add("get")
    code, out = vpull(bs, env); assert code == 502 and out["state"] == "error"


def test_missing_settings_switch_the_vercel_pull_off():
    code, out = VP.pull(VP.now_ms(), env={"JIRA_BASE": "x"}); assert code == 503 and out["state"] == "off"


# ------------------------------------------------------------------ limits
def rows(n, ago_h=1, **k):
    t = VP.now_ms() - int(ago_h * 3600e3)
    return [dict({"at": VP.iso_ms(t - i * 1000), "trigger": "manual", "ok": True}, **k) for i in range(n)]


def test_daily_and_monthly_limits_stop_a_click_before_jira_is_read(world):
    w, js, bs, env = world
    bs.put_json("data/bundle/seed.json", {"files": dict(START, **{"runs.json": rows(95)})})
    n0 = len(w.calls); code, out = vpull(bs, env)
    assert code == 429 and out == {"state": "limit", "used": 95, "limit": 100} and len(w.calls) == n0 and bs.json(VP.LOCK_BLOB) is None
    month = rows(10, ago_h=1) + rows(500, ago_h=48, ev="vercel", bw=3)      # 1,500 Vercel writes + 20 GitHub writes in 30 days
    bs.put_json("data/bundle/seed.json", {"files": dict(START, **{"runs.json": month})})
    code, out = vpull(bs, env); assert code == 429 and out["reason"] == "month"
    assert VP.usage(rows(3) + rows(2, ok=False) + rows(1, ago_h=24 * 31), VP.now_ms()) == (5, 6), "failed pulls count as pulls but cost no write; rows older than 30 days are gone"


# ------------------------------------------------------------------ the pointer only moves forward
def test_publish_never_replaces_a_newer_pull_and_retries_when_github_wrote_the_pointer(world, tmp_path):
    w, js, bs, env = world
    work = tmp_path / "w"; (work / "data").mkdir(parents=True)
    for n, v in dict(START, **{"meta.json": {"refreshedAt": "2026-12-24T10:00:00Z"}, "runs.json": [{"at": "2026-12-24T10:00:00Z"}]}).items(): (work / "data" / n).write_text(json.dumps(v))
    blob = bs.client()
    newer = {"v": 1, "bundle": "data/bundle/new.json", "meta": {"refreshedAt": "2026-12-24T10:00:05Z"}, "keep": ["data/bundle/new.json"]}
    bs.put_json("data/pointer.json", newer, etag='"n"')
    assert VP.publish(blob, work, newer, '"n"', "vpx", {}) is None and bs.json("data/pointer.json") == newer
    assert not [p for p in bs.store if p.startswith("data/bundle/20261224T100000Z")], "the unpublished bundle is deleted"
    older = dict(newer, meta={"refreshedAt": "2026-12-24T09:00:00Z"})
    bs.put_json("data/pointer.json", older, etag='"moved"')      # a GitHub pull wrote the pointer after this pull read it
    bid = VP.publish(blob, work, dict(older, bundle="data/bundle/x.json"), '"stale"', "vpx", {})
    assert bid and bs.json("data/pointer.json")["bundle"] == bid and len([o for o in bs.ops if o[1] == "data/pointer.json" and o[0] == "put"]) == 2


def test_github_uploader_skips_the_pointer_when_a_newer_vercel_pull_is_there(jspage):
    import test_fast_refresh_24dec as T
    seed = {"data/pointer.json": {"v": 1, "bundle": "data/bundle/v.json", "meta": {"refreshedAt": "2026-12-24T06:00:00Z"}, "keep": ["data/bundle/v.json"], "src": "vercel"}}
    r = T.upload(jspage, T.FILES, seed)
    assert json.loads(r["store"]["data/pointer.json"])["bundle"] == "data/bundle/v.json" and not [k for k in r["store"] if k.startswith("data/bundle/2026")], r["calls"]
    r = T.upload(jspage, T.FILES, {"data/pointer.json": dict(seed["data/pointer.json"], meta={"refreshedAt": "2026-12-24T04:00:00Z"})})
    assert json.loads(r["store"]["data/pointer.json"])["bundle"].startswith("data/bundle/20261224T050000Z-"), "an older pointer is replaced as before"


# ------------------------------------------------------------------ api/pull.py
def test_pull_function_refuses_calls_without_the_key_and_passes_the_click(monkeypatch):
    import importlib.util
    from http.server import HTTPServer
    import urllib.request, urllib.error
    spec = importlib.util.spec_from_file_location("pull_fn", ROOT / "api" / "pull.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", F.BlobServer.TOKEN)
    seen = []; monkeypatch.setattr(m.VP, "pull", lambda click, req: seen.append((click, req)) or (200, {"state": "done", "stamp": "s"}))
    srv = HTTPServer(("127.0.0.1", 0), m.handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/api/pull" % srv.server_address[1]
    def post(key, body, extra=None):
        h = {"Content-Type": "application/json", **({"x-pull-key": key} if key else {}), **(extra or {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method="POST")) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e: return e.code, json.load(e)
    assert post(None, {})[0] == 403 and post("0" * 64, {})[0] == 403 and not seen
    click = VP.now_ms() - 500
    assert post(VP.pull_key(F.BlobServer.TOKEN), {"click": click, "req": "bom1::r1"}, {"x-vercel-id": "bom1::p1"}) == (200, {"state": "done", "stamp": "s"})
    assert seen[-1] == (click, "bom1::r1|bom1::p1")
    post(VP.pull_key(F.BlobServer.TOKEN), {"click": 1}); assert abs(seen[-1][0] - VP.now_ms()) < 5000, "a click time from long ago is never trusted"
    try:
        with urllib.request.urlopen(url) as r: code = r.status
    except urllib.error.HTTPError as e: code = e.code
    assert code == 405
    srv.shutdown()


# ------------------------------------------------------------------ api/refresh.js: Vercel first, GitHub as the fallback (run in Chromium like the other relay tests)
@pytest.fixture(scope="module")
def jspage(browser):
    ctx = browser.new_context(); pg = ctx.new_page()
    pg.route("http://localhost/relay", lambda r: r.fulfill(status=200, content_type="text/html", body="<!doctype html><title>t</title>"))
    pg.goto("http://localhost/relay")      # a secure context, so crypto.subtle exists as it does in Node 20
    yield pg
    ctx.close()


REL_SRC = (ROOT / "api" / "refresh.js").read_text()
REL = """async ({src, env, pull, host, n}) => {
  const calls = []; const process = {env};
  const fetch = async (url, opt) => { opt = opt || {}; const h = opt.headers || {}; calls.push({url, method: opt.method || 'GET', key: h['x-pull-key'], body: opt.body});
    if (url.endsWith('/api/pull')) {
      if (pull.hang) return new Promise((_, no) => opt.signal.addEventListener('abort', () => no(Object.assign(new Error('aborted'), {name: 'AbortError'}))));
      if (pull.throw) throw new TypeError('fetch failed');
      return {ok: pull.status < 300, status: pull.status, json: async () => pull.body};
    }
    if (url.includes('/runs')) return {ok: true, status: 200, json: async () => ({workflow_runs: [], total_count: 2})};
    return {ok: true, status: 204};
  };
  const module = {exports: {}}; new Function('module', 'process', 'fetch', 'Date', src)(module, process, fetch, Date);
  const outs = await Promise.all(Array.from({length: n || 1}, async () => { const out = {}; const res = {setHeader: () => {}, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res};
    await module.exports({method: 'POST', url: '/api/refresh', headers: {origin: 'https://sprint-dashboard-umber.vercel.app', host, 'x-vercel-id': 'bom1::click1'}}, res); return out; }));
  return {outs, calls};
}"""
ENV = {"GH_TOKEN": "gh", "BLOB_READ_WRITE_TOKEN": F.BlobServer.TOKEN, "JIRA_BASE": "https://x.atlassian.net", "JIRA_EMAIL": "e", "JIRA_TOKEN": "j"}
HOST = "sprint-dashboard-umber.vercel.app"


def relay(page, pull, env=None, host=HOST, src=REL_SRC, n=1):
    return page.evaluate(REL, dict(src=src, env=env or ENV, pull=pull, host=host, n=n))


def dispatched(r, wf):
    return [c for c in r["calls"] if c["method"] == "POST" and c["url"].endswith("/actions/workflows/" + wf + "/dispatches")]


def test_relay_answers_from_the_vercel_pull_and_archives_it(jspage):
    r = relay(jspage, {"status": 200, "body": {"state": "done", "stamp": "2026-12-25T05:00:00Z", "pull": "vp1"}})
    o = r["outs"][0]
    assert o["code"] == 200 and o["body"]["state"] == "done" and o["body"]["via"] == "vercel" and o["body"]["stamp"] == "2026-12-25T05:00:00Z" and isinstance(o["body"]["since"], (int, float))
    pc = [c for c in r["calls"] if c["url"].endswith("/api/pull")][0]
    assert pc["url"] == "https://" + HOST + "/api/pull" and pc["key"] == VP.pull_key(F.BlobServer.TOKEN), "Node and Python work out the same key"
    b = json.loads(pc["body"]); assert b["req"] == "bom1::click1" and b["click"] == o["body"]["since"]
    assert not dispatched(r, "refresh.yml") and len(dispatched(r, "archive.yml")) == 1
    r = relay(jspage, {"status": 200, "body": {"state": "joined", "stamp": "2026-12-25T05:00:00Z", "pull": "vp1"}})
    assert r["outs"][0]["body"]["joined"] is True and not dispatched(r, "archive.yml"), "a joined click archives nothing new"


@pytest.mark.parametrize("pull,why", [({"status": 502, "body": {"state": "error"}}, "error"), ({"status": 503, "body": {"state": "busy"}}, "busy"),
                                      ({"throw": True}, "unreachable"), ({"status": 200, "body": {"state": "done"}}, "done"), ({"status": 500, "body": None}, "answered 500")])
def test_relay_falls_back_to_github_when_the_vercel_pull_fails(jspage, pull, why):
    r = relay(jspage, pull); o = r["outs"][0]
    assert o["code"] == 200 and o["body"]["state"] == "started" and o["body"]["via"] == "github" and o["body"]["fallback"] == why and len(dispatched(r, "refresh.yml")) == 1


def test_relay_falls_back_when_the_vercel_pull_takes_too_long(jspage):
    src = REL_SRC.replace("PULL_TIMEOUT_MS = 50000", "PULL_TIMEOUT_MS = 80"); assert src != REL_SRC
    r = relay(jspage, {"hang": True}, src=src); o = r["outs"][0]
    assert o["body"]["fallback"] == "timeout" and o["body"]["state"] == "started" and len(dispatched(r, "refresh.yml")) == 1


def test_relay_passes_the_limit_on_and_starts_nothing(jspage):
    r = relay(jspage, {"status": 429, "body": {"state": "limit", "reason": "month", "used": 740, "limit": 740}})
    assert r["outs"][0]["code"] == 429 and r["outs"][0]["body"]["reason"] == "month" and not dispatched(r, "refresh.yml") and not dispatched(r, "archive.yml")


def test_relay_keeps_the_github_path_when_switched_off_or_off_the_production_address(jspage):
    for env, host in ((dict(ENV, VERCEL_PULL="off"), HOST), ({"GH_TOKEN": "gh"}, HOST), (ENV, "evil.example.com")):
        r = relay(jspage, {"status": 200, "body": {"state": "done", "stamp": "s"}}, env=env, host=host)
        assert not [c for c in r["calls"] if c["url"].endswith("/api/pull")] and len(dispatched(r, "refresh.yml")) == 1, (env, host)
        assert "evil" not in json.dumps(r["calls"]), "the key is never sent to another address"


def test_existing_relay_rules_still_hold_with_the_vercel_pull_present(jspage):
    """The GitHub-path tests of tests/test_relay.py, run on this page (they need no dashboard): with no Jira or Blob settings the relay behaves exactly as before."""
    import test_relay as T
    names = [n for n in dir(T) if n.startswith("test_") and "page" in T.__dict__[n].__code__.co_varnames[:T.__dict__[n].__code__.co_argcount]]
    assert len(names) >= 8
    for n in names: getattr(T, n)(jspage)


def test_config_ships_the_python_files_and_never_serves_them():
    vj = json.loads((ROOT / "vercel.json").read_text()); ig = (ROOT / ".vercelignore").read_text().splitlines()
    assert vj["functions"]["api/pull.py"]["maxDuration"] <= 60 and vj["functions"]["api/refresh.js"]["maxDuration"] >= 55, "the relay outlives the 50 s it waits for the pull"
    assert {"source": "/scripts/:path*", "destination": "/", "permanent": False} in vj["redirects"]
    import inspect
    py_deadline = inspect.signature(VP.pull).parameters["deadline_s"].default; js_wait = int(re.search(r"PULL_TIMEOUT_MS = (\d+)", REL_SRC).group(1)) / 1000
    assert py_deadline + 3 <= js_wait <= vj["functions"]["api/refresh.js"]["maxDuration"] - 5, "the pull gives up before the relay stops waiting, and the relay still has time to start GitHub"
    assert "scripts" not in ig and "scripts/*" in ig and all("!scripts/" + f in ig for f in ("refresh.py", "tech_docs.py", "retro_pdf.py", "vercel_pull.py"))
    imported = set(re.findall(r"import (\w+) as", (ROOT / "scripts" / "refresh.py").read_text())) | {"retro_pdf"}
    assert {"tech_docs", "retro_pdf"} <= imported, "every module refresh.py loads on a button pull is shipped"
    assert not re.search(r"^(fastapi|flask|django)", (ROOT / "requirements.txt").read_text() if (ROOT / "requirements.txt").exists() else "", re.M), "no Python framework preset that would take over api/"


def test_workflows_archive_after_a_vercel_pull_and_merge_its_rows_before_a_github_pull():
    ar = (ROOT / ".github" / "workflows" / "archive.yml").read_text(); rf = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    assert "workflow_dispatch" in ar and "group: archive" in ar and "node scripts/blob_upload.js fetch" in ar and "merge_runs.py" in ar and "git push -q origin HEAD:main" in ar
    assert "backlog_notes" not in ar.split("for f in ")[1].split(";")[0], "hand-written files are never overwritten by the archive"
    assert rf.index("node scripts/blob_upload.js fetch") < rf.index("python3 scripts/refresh.py"), "the store's pull log is merged in before the GitHub pull writes its own row"


# ------------------------------------------------------------------ tests/audit_pulls.py
def test_pull_audit_accepts_vercel_rows_with_their_proof_and_flags_the_rest():
    import datetime as dt, audit_pulls as A
    now = dt.datetime(2026, 12, 25, 6, 0, tzinfo=dt.timezone.utc); since = now - dt.timedelta(days=1)
    gh = [{"id": 20000000001, "conclusion": "success", "status": "completed", "event": "workflow_dispatch", "run_started_at": "2026-12-25T04:59:50Z", "created_at": "2026-12-25T04:59:50Z", "updated_at": "2026-12-25T05:01:00Z"}]
    base = [{"at": "2026-12-25T05:00:00Z", "trigger": "manual", "ok": True, "run": "20000000001", "ev": "workflow_dispatch", "src": "button"}]
    v = {"trigger": "manual", "ok": True, "ev": "vercel", "src": "button-vercel", "req": "bom1::abc|bom1::def"}
    good = base + [dict(v, at="2026-12-25T05:10:00Z", pull="vp1225051000abcdef12"), dict(v, at="2026-12-25T05:20:00Z", pull="vp1225052000abcdef12")]
    assert A.audit(good, gh, now, since) == ([], [])
    for bad, why in ((dict(v, at="2026-12-25T05:30:00Z", pull="nope"), "valid pull id"), (dict(v, at="2026-12-25T05:30:00Z", pull="vp1225053000abcdef12", req=""), "request id"),
                     (dict(v, at="2026-12-25T05:30:00Z", pull="vp1225051000abcdef12"), "claimed by 2 rows"), (dict(v, at="2026-12-25T05:30:00Z", pull="vp1225053000abcdef12", run="20000000001"), "claims a GitHub run")):
        probs, _ = A.audit(good + [bad], gh, now, since)
        assert any(why in p for p in probs), (why, probs)
    probs, _ = A.audit(base + [{"at": "2026-12-25T05:40:00Z", "trigger": "manual", "ok": True}], gh, now, since)
    assert probs, "a row with neither a GitHub run nor a Vercel proof is still a problem"
