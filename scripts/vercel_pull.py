"""The Vercel pull (25 Dec 2026): a Refresh click reads Jira inside a Vercel function instead of waiting 8 to 20 s for a GitHub Actions runner.

    api/refresh.js (Node, the page calls it)  ->  POST /api/pull (api/pull.py, Python, this module)  ->  scripts/refresh.py (the same pull code GitHub runs)

What one pull does, in order:
  1. lock      only one pull at a time. The lock is data/lock/pull.json in the private Blob store (create-if-absent, takeover with an ETag match after it
               expires, delete with an ETag match when done; deletes are free). With KV_REST_API_URL and KV_REST_API_TOKEN (Upstash) set, the lock lives there instead
               and costs no Blob write. A click that finds a pull running waits for it, then pulls again unless a pull that STARTED after the click already finished
               (the page only accepts a pull that started after its click).
  2. inputs    the latest bundle (what the last pull wrote: map, runs, board memory, notes ...), data/leave.json and the Jira read cache
               (data/cache/jira_raw.json.gz) from the store, written into a folder under /tmp (the function's disk is read-only elsewhere).
  3. limits    95 pulls in 24 hours and 1,600 Blob writes in 30 days, counted from runs.json (every pull writes a row), as the GitHub path does.
  4. jira      python3 scripts/refresh.py in a child process with DASH_DATA_DIR and DASH_CACHE_FILE pointing at /tmp: the same rules and the same output files as
               GitHub Actions. A child process (not an import) gives every pull its own stamp and empty caches, even when Vercel reuses a warm instance.
  5. store     one new bundle (never changed afterwards), then data/pointer.json naming it (written with an ETag match, and only when no newer pull is already
               there), then the Jira read cache when it is missing, older than 6 hours or from other code. Old bundles beyond the last 3 are deleted.
  6. unlock    and the answer: {state: done | joined | limit | busy | error, stamp, bundle, pull, stages}.

Nothing here is new business logic: refresh.py decides every number. This file only moves files between the store and /tmp.
Standard library only (no pip install on Vercel). The Blob HTTP calls follow @vercel/blob 2.9.0 (api version 13), the library the Node functions use."""
import calendar, gzip, hashlib, hmac, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request, uuid

SCRIPTS = pathlib.Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
POINTER, LEAVE, CACHE_BLOB, LOCK_BLOB = "data/pointer.json", "data/leave.json", "data/cache/jira_raw.json.gz", "data/lock/pull.json"
BUNDLED = ["map.json", "burndown.json", "meta.json", "runs.json", "backlog.json", "backlog_notes.json", "board_memory.json", "story_coverage.json", "tech_docs.json"]      # the same list as scripts/blob_upload.js
LOCAL_ONLY = ["backlog_ignore.json", "retro_planned.json"]      # hand-kept files that are not in the bundle: read from the deployed copy of data/
KEEP = 3                        # bundles kept in the store (the page may still be reading the one before)
LOCK_TTL_S = 75                 # a lock older than this belonged to a pull that died (the function stops at 60 s)
WAIT_FOR_LOCK_S = 25            # a click waits at most this long for a running pull before it gives up (api/refresh.js then uses GitHub)
UPLOAD_RESERVE_S = 6            # seconds kept for writing to the store after Jira
CACHE_MAX_AGE_S = 6 * 3600      # the Jira read cache is rewritten when older (an older cache is still correct, only less useful: refresh.py compares against its own stamp)
DAY_LIMIT, RESERVE, WRITE_LIMIT = 100, 5, 1600      # as api/refresh.js: clicks stop at 95 pulls in 24 hours; 1,600 of the 2,000 monthly Blob writes go to pulls
GITHUB_PULL_WRITES = 2          # a GitHub pull writes a bundle and the pointer
CACHE_WRITE_ALLOWANCE = 120     # the occasional cache write (at most every 6 hours) is not in any row, so it is kept aside from the monthly budget
API_VERSION = "13"
DAY_MS, MONTH_MS = 86400000, 30 * 86400000


def now_ms():
    return int(time.time() * 1000)


def iso_ms(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000))


def parse_iso_ms(s):
    try:
        return calendar.timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S")) * 1000
    except Exception:
        return 0


def pull_key(blob_token):
    """The shared secret between api/refresh.js and api/pull.py, derived from a private setting both functions already have (no new setting to manage)."""
    return hmac.new(blob_token.encode(), b"vercel-pull-v1", hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ the private Blob store over HTTP (as @vercel/blob 2.9.0 does it)
class BlobError(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(f"Blob {status} {code} {message}".strip()); self.status, self.code = status, code


class Blob:
    def __init__(self, token, api=None, read_base=None, timeout=15):
        if not token or token.count("_") < 3: raise ValueError("BLOB_READ_WRITE_TOKEN is missing or not a read-write token")
        self.token, self.store = token, token.split("_")[3]
        self.api = (api or os.environ.get("BLOB_API_URL") or "https://vercel.com/api/blob").rstrip("/")
        self.read_base = (read_base or os.environ.get("BLOB_READ_BASE") or f"https://{self.store}.private.blob.vercel-storage.com").rstrip("/")
        self.timeout = timeout; self.ops = {"get": 0, "put": 0, "del": 0}; self._lk = threading.Lock()

    def _count(self, k):
        with self._lk: self.ops[k] += 1

    def _req(self, url, method, data=None, headers=None):
        rid = f"{self.store}:{now_ms()}:{uuid.uuid4().hex[:12]}"
        for attempt in range(4):
            h = {"authorization": "Bearer " + self.token, "x-api-version": API_VERSION, "x-vercel-blob-store-id": self.store,
                 "x-api-blob-request-id": rid, "x-api-blob-request-attempt": str(attempt), **(headers or {})}
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=self.timeout) as r:
                    return r.status, r.read(), dict(r.headers)
            except urllib.error.HTTPError as ex:
                body = ex.read() or b""; code, msg = "unknown_error", ""
                try: e = json.loads(body).get("error") or {}; code, msg = e.get("code") or code, e.get("message") or ""
                except Exception: pass
                if (ex.code >= 500 or code in ("unknown_error", "service_unavailable", "internal_server_error", "rate_limited")) and attempt < 3 and ex.code not in (400, 401, 403, 404, 409, 412):
                    time.sleep(min(3, int(ex.headers.get("retry-after") or 0) or 0.3 * (attempt + 1))); continue
                raise BlobError(ex.code, code, msg)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as ex:
                if attempt < 3: time.sleep(0.3 * (attempt + 1)); continue
                raise BlobError(0, "network", str(ex))

    def get(self, path, fresh=True):
        """(bytes, etag) or (None, None) when the blob does not exist. fresh=True asks the store itself, never a cached copy."""
        self._count("get")
        url = self.read_base + "/" + urllib.parse.quote(path) + ("?cache=0" if fresh else "")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"authorization": "Bearer " + self.token}), timeout=self.timeout) as r:
                return r.read(), r.headers.get("etag") or ""
        except urllib.error.HTTPError as ex:
            if ex.code == 404: return None, None
            raise BlobError(ex.code, "get_failed", path)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as ex:
            raise BlobError(0, "network", str(ex))

    def get_json(self, path, fresh=True):
        b, etag = self.get(path, fresh)
        return (json.loads(b.decode("utf-8")) if b is not None else None), etag

    def put(self, path, data, content_type="application/json", overwrite=False, max_age=None, if_match=None):
        self._count("put")
        h = {"x-vercel-blob-access": "private", "x-add-random-suffix": "0", "x-allow-overwrite": "1" if (overwrite or if_match) else "0", "x-content-type": content_type}
        if max_age is not None: h["x-cache-control-max-age"] = str(int(max_age))
        if if_match: h["x-if-match"] = if_match
        _, body, _ = self._req(self.api + "/?" + urllib.parse.urlencode({"pathname": path}), "PUT", data if isinstance(data, bytes) else data.encode("utf-8"), h)
        try: return json.loads(body or b"{}")
        except ValueError: return {}

    def delete(self, paths, if_match=None):
        paths = [p for p in (paths if isinstance(paths, list) else [paths]) if p]
        if not paths: return
        self._count("del")
        h = {"content-type": "application/json"}
        if if_match: h["x-if-match"] = if_match
        self._req(self.api + "/delete", "POST", json.dumps({"urls": paths}).encode(), h)


# ------------------------------------------------------------------ one pull at a time
class BlobLock:
    """data/lock/pull.json holds {id, at, exp}. Taking it: create it when absent (one Blob write), or take it over with an ETag match once it has expired.
    Giving it back: delete it with the ETag of our own copy, so a lock someone else took over is never deleted. Deletes are free on every plan."""
    writes = 1

    def __init__(self, blob, ttl=LOCK_TTL_S):
        self.blob, self.ttl, self.etag, self.id = blob, ttl, None, None

    def holder(self):
        try: v, etag = self.blob.get_json(LOCK_BLOB, True)
        except (ValueError, BlobError): return None, None
        return v, etag

    def try_take(self, me):
        body = json.dumps({"id": me, "at": now_ms(), "exp": now_ms() + self.ttl * 1000})
        cur, etag = self.holder()
        try:
            if cur is None: out = self.blob.put(LOCK_BLOB, body, overwrite=False, max_age=60)
            elif not isinstance(cur, dict) or int(cur.get("exp") or 0) < now_ms(): out = self.blob.put(LOCK_BLOB, body, if_match=etag, max_age=60)      # the holder died: take it over, but only if nobody else did first
            else: return False, cur
        except BlobError as ex:
            if ex.status in (401, 403): raise
            return False, None      # someone created or took it a moment before us
        self.etag, self.id = out.get("etag") or "", me
        if not self.etag:      # an answer without an ETag: read it back, so the release below still deletes only our own lock
            v, e = self.holder(); self.etag = e if isinstance(v, dict) and v.get("id") == me else ""
        return True, None

    def running(self):
        cur, _ = self.holder()
        return isinstance(cur, dict) and int(cur.get("exp") or 0) >= now_ms()

    def release(self):
        if not self.id: return
        try:
            if self.etag: self.blob.delete(LOCK_BLOB, if_match=self.etag)
            else:
                v, e = self.holder()
                if isinstance(v, dict) and v.get("id") == self.id: self.blob.delete(LOCK_BLOB, if_match=e)
        except BlobError: pass      # it expires by itself
        self.id = self.etag = None


class KvLock:
    """The same lock in Upstash Redis (REST), used only when KV_REST_API_URL and KV_REST_API_TOKEN are set: SET NX PX, and a compare-and-delete to give it back."""
    writes = 0
    KEY = "sprint-dashboard:pull-lock"

    def __init__(self, url, token, ttl=LOCK_TTL_S, timeout=5):
        self.url, self.token, self.ttl, self.timeout, self.id = url.rstrip("/"), token, ttl, timeout, None

    def cmd(self, *a):
        req = urllib.request.Request(self.url, data=json.dumps([str(x) for x in a]).encode(), headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as r: return json.load(r).get("result")

    def try_take(self, me):
        if self.cmd("SET", self.KEY, me, "NX", "PX", self.ttl * 1000) == "OK": self.id = me; return True, None
        return False, None

    def running(self):
        return self.cmd("GET", self.KEY) is not None

    def release(self):
        if not self.id: return
        try: self.cmd("EVAL", "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end", 1, self.KEY, self.id)
        except Exception: pass
        self.id = None


def make_lock(blob, env):
    url, tok = env.get("KV_REST_API_URL") or env.get("UPSTASH_REDIS_REST_URL"), env.get("KV_REST_API_TOKEN") or env.get("UPSTASH_REDIS_REST_TOKEN")
    return KvLock(url, tok) if url and tok else BlobLock(blob)


# ------------------------------------------------------------------ budget, counted from the pull log like the GitHub path
def usage(runs, now):
    """Pulls in the last 24 hours and Blob writes by pulls in the last 30 days, from runs.json rows (every pull, on GitHub or on Vercel, writes one).
    A GitHub pull costs 2 writes (bundle, pointer); a Vercel row says what it cost in bw. Failed pulls publish nothing and cost nothing."""
    day = writes = 0
    for r in runs if isinstance(runs, list) else []:
        if not isinstance(r, dict) or r.get("trigger") not in ("manual", "schedule"): continue
        at = parse_iso_ms(r.get("at"))
        if not at: continue
        if now - at < DAY_MS: day += 1
        if now - at < MONTH_MS and r.get("ok") is True: writes += int(r.get("bw") or GITHUB_PULL_WRITES) if r.get("ev") == "vercel" else GITHUB_PULL_WRITES
    return day, writes


def over_limit(runs, now, cost):
    day, writes = usage(runs, now)
    if day >= DAY_LIMIT - RESERVE: return {"state": "limit", "used": day, "limit": DAY_LIMIT}
    if writes + cost > WRITE_LIMIT - CACHE_WRITE_ALLOWANCE: return {"state": "limit", "reason": "month", "used": writes // GITHUB_PULL_WRITES, "limit": (WRITE_LIMIT - CACHE_WRITE_ALLOWANCE) // GITHUB_PULL_WRITES}
    return None


# ------------------------------------------------------------------ the pull
def new_pull_id():
    return "vp" + time.strftime("%m%d%H%M%S", time.gmtime()) + uuid.uuid4().hex[:8]      # 20 characters, [a-z0-9]


def stage_inputs(blob, work, timings):
    """Every file the pull reads, written under work/: the latest bundle's files, leave.json, the hand-kept files and the Jira read cache. Returns (pointer, pointer etag, old cache)."""
    t = time.time()
    data = work / "data"; data.mkdir(parents=True, exist_ok=True); (work / ".cache").mkdir(exist_ok=True)
    out = {}
    def ptr(): out["ptr"] = blob.get_json(POINTER, True)
    def leave(): out["leave"] = blob.get(LEAVE, True)[0]
    def cache(): out["cache"] = blob.get(CACHE_BLOB, True)[0]
    errs = []
    def run(f):
        try: f()
        except Exception as ex: errs.append(ex)
    th = [threading.Thread(target=run, args=(f,)) for f in (ptr, leave, cache)]
    for x in th: x.start()
    for x in th: x.join()
    if errs: raise errs[0]
    p, etag = out["ptr"]
    files = {}
    if p and p.get("bundle"):
        b, _ = blob.get_json(p["bundle"], False)      # a bundle never changes, so a cached copy is right
        files = (b or {}).get("files") or {}
    if not files.get("map.json"):      # an empty store (first pull ever): start from the deployed copy, like a fresh GitHub checkout
        for n in BUNDLED:
            f = ROOT / "data" / n
            if f.exists(): files[n] = json.loads(f.read_text())
    for n in BUNDLED:
        if n in files: (data / n).write_text(json.dumps(files[n], separators=(",", ":"), ensure_ascii=False))
    if out["leave"] is not None: (data / "leave.json").write_bytes(out["leave"])
    elif (ROOT / "data" / "leave.json").exists(): shutil.copy(ROOT / "data" / "leave.json", data / "leave.json")
    for n in LOCAL_ONLY:
        if (ROOT / "data" / n).exists(): shutil.copy(ROOT / "data" / n, data / n)
    old_cache = None
    if out["cache"] is not None:
        (work / ".cache" / "jira_raw.json.gz").write_bytes(out["cache"])
        try: old_cache = json.loads(gzip.decompress(out["cache"]))
        except Exception: old_cache = None
    timings["inputs_ms"] = int((time.time() - t) * 1000)
    return p, etag, old_cache


def run_refresh(work, env, timeout_s, timings):
    """scripts/refresh.py in a child process. Returns (ok, last lines of its output)."""
    t = time.time()
    e = {k: v for k, v in env.items() if k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN", "JIRA_PARALLEL", "PATH", "LANG", "TZ")}
    e.setdefault("JIRA_PARALLEL", "8")      # 8 Jira requests in flight (GitHub uses 5): about 0.5 s faster, same answers (a 429 still waits for Retry-After)
    e.update({"DASH_DATA_DIR": str(work / "data"), "DASH_CACHE_FILE": str(work / ".cache" / "jira_raw.json.gz"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "HOME": str(work)})
    e.update({k: env[k] for k in ("VERCEL_PULL_ID", "VERCEL_REQ_ID", "PULL_BY", "PULL_ROW") if k in env})
    try:
        r = subprocess.run([sys.executable or shutil.which("python3") or "python3", str(SCRIPTS / "refresh.py")], cwd=str(work), env=e, capture_output=True, text=True, timeout=max(1, timeout_s))
        ok, log = r.returncode == 0, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired as ex:
        ok, log = False, "timed out after %d s. %s" % (timeout_s, (ex.stdout or b"")[-400:] if isinstance(ex.stdout, bytes) else (ex.stdout or "")[-400:])
    timings["jira_ms"] = int((time.time() - t) * 1000)
    return ok, "\n".join(str(log).strip().splitlines()[-6:])


def publish(blob, work, ptr, ptr_etag, pull_id, stages):
    """Bundle first, pointer last (a reader sees the pull only once all of it is there). The pointer moves only forward: when a newer pull is already named, ours is not published."""
    data = work / "data"
    files = {n: json.loads((data / n).read_text()) for n in BUNDLED if (data / n).exists()}
    meta = files.get("meta.json")
    if not meta or not isinstance(meta.get("refreshedAt"), str): raise RuntimeError("meta.json is missing or has no refreshedAt")
    runs = files.get("runs.json") if isinstance(files.get("runs.json"), list) else []
    bid = "data/bundle/" + "".join(c for c in meta["refreshedAt"] if c in "0123456789TZ") + "-" + pull_id + "-" + uuid.uuid4().hex[:8] + ".json"
    blob.put(bid, json.dumps({"files": files}, separators=(",", ":"), ensure_ascii=False), overwrite=False, max_age=31536000)
    for attempt in range(3):
        if ptr and isinstance(ptr.get("meta"), dict) and str(ptr["meta"].get("refreshedAt") or "") > meta["refreshedAt"]:
            blob.delete(bid); return None      # a pull that started later already published: keep it
        keep = [bid] + [k for k in ((ptr or {}).get("keep") or []) if k != bid][: KEEP - 1]
        new = {"v": 1, "bundle": bid, "meta": meta, "runsAt": runs[-1]["at"] if runs else None, "keep": keep, "at": iso_ms(now_ms()), "src": "vercel",
               "pull": {"id": pull_id, "startMs": stages.get("startMs"), "stages": {k: v for k, v in stages.items() if k != "startMs"}}}
        try:
            blob.put(POINTER, json.dumps(new, separators=(",", ":"), ensure_ascii=False), max_age=60, **({"if_match": ptr_etag} if ptr_etag else {"overwrite": True}))
            drop = [k for k in ((ptr or {}).get("keep") or []) if k not in keep and k.startswith("data/bundle/")]
            if drop:
                try: blob.delete(drop)
                except BlobError: pass
            return bid
        except BlobError as ex:
            if ex.status != 412 and ex.code != "precondition_failed": raise
            ptr, ptr_etag = blob.get_json(POINTER, True)      # a GitHub pull wrote the pointer meanwhile: look again
    raise RuntimeError("the pointer kept changing")


def maybe_save_cache(blob, work, old_cache, now):
    """The Jira read cache goes back to the store only when it is worth it: missing, from other code or another board, or older than 6 hours."""
    p = work / ".cache" / "jira_raw.json.gz"
    if not p.exists(): return False
    try: new = json.loads(gzip.decompress(p.read_bytes()))
    except Exception: return False
    stale = (not old_cache or old_cache.get("code") != new.get("code") or old_cache.get("board") != new.get("board") or old_cache.get("v") != new.get("v")
             or now - parse_iso_ms(old_cache.get("stamp")) > CACHE_MAX_AGE_S * 1000)
    if not stale: return False
    blob.put(CACHE_BLOB, p.read_bytes(), content_type="application/gzip", overwrite=True, max_age=60)
    return True


def joined_answer(blob, click_ms):
    """After waiting for a running pull: if a pull that started after the click is now published, the click is answered by it."""
    p, _ = blob.get_json(POINTER, True)
    st = ((p or {}).get("pull") or {}).get("startMs")
    if p and isinstance(st, (int, float)) and st >= click_ms:
        return {"state": "joined", "stamp": p["meta"].get("refreshedAt"), "bundle": p["bundle"], "pull": p["pull"].get("id")}
    return None


def pull(click_ms, req_id="", env=None, blob=None, lock=None, deadline_s=44, work_root=None, now=now_ms):      # 44 s: api/refresh.js waits 50 s before it starts the GitHub pull instead
    """One Refresh click. Returns (http status, answer). Never raises."""
    env = dict(os.environ if env is None else env)
    t0 = time.time(); end = t0 + deadline_s
    st = {"startMs": None}
    try:
        if not all(env.get(k) for k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN", "BLOB_READ_WRITE_TOKEN")): return 503, {"state": "off", "detail": "Jira or Blob settings are missing"}
        blob = blob or Blob(env["BLOB_READ_WRITE_TOKEN"])
        lock = lock or make_lock(blob, env)
        pid = new_pull_id()
        waited = False
        while True:
            got, _ = lock.try_take(pid)
            if got: break
            waited = True
            if time.time() - t0 > WAIT_FOR_LOCK_S: return 503, {"state": "busy", "detail": "another pull is still running"}
            while lock.running() and time.time() - t0 <= WAIT_FOR_LOCK_S: time.sleep(0.6)
            j = joined_answer(blob, click_ms)
            if j: return 200, dict(j, stages={"waitMs": int((time.time() - t0) * 1000)})
        try:
            st["lockMs"] = int((time.time() - t0) * 1000); st["waited"] = waited
            if waited:      # the pull that held the lock may already be the answer
                j = joined_answer(blob, click_ms)
                if j: return 200, dict(j, stages={"waitMs": st["lockMs"]})
            work = pathlib.Path(tempfile.mkdtemp(prefix="vp-", dir=work_root))
            try:
                tm = {}
                ptr, etag, old_cache = stage_inputs(blob, work, tm); st["inputsMs"] = tm["inputs_ms"]
                runs = json.loads((work / "data" / "runs.json").read_text()) if (work / "data" / "runs.json").exists() else []
                cost = 2 + lock.writes
                lim = over_limit(runs, now(), cost)
                if lim: return 429, lim
                st["startMs"] = now_ms()
                row = {"stages": {"lockMs": st["lockMs"], "inputsMs": st["inputsMs"]}, "bw": cost}
                ok, log = run_refresh(work, dict(env, VERCEL_PULL_ID=pid, VERCEL_REQ_ID=req_id, PULL_BY="Refresh button", PULL_ROW=json.dumps(row)),
                                      int(end - time.time() - UPLOAD_RESERVE_S), tm)
                st["jiraMs"] = tm["jira_ms"]
                if not ok: return 502, {"state": "error", "detail": "the pull did not finish", "log": log[-400:], "pull": pid, "stages": st}
                t = time.time()
                res = {}
                def cache_job():
                    try: res["cache"] = maybe_save_cache(blob, work, old_cache, now())
                    except Exception as ex: res["cache"] = "failed: " + str(ex)[:80]
                cj = threading.Thread(target=cache_job); cj.start()
                bid = publish(blob, work, ptr, etag, pid, dict(st))
                cj.join()
                st["storeMs"] = int((time.time() - t) * 1000)
                meta = json.loads((work / "data" / "meta.json").read_text())
                ans = {"state": "done" if bid else "superseded", "stamp": meta.get("refreshedAt"), "bundle": bid, "pull": pid, "cacheSaved": res.get("cache"),
                       "stages": {k: v for k, v in st.items() if k != "startMs"}, "totalMs": int((time.time() - t0) * 1000), "ops": dict(blob.ops)}
                return 200, ans
            finally:
                shutil.rmtree(work, ignore_errors=True)
        finally:
            lock.release()
    except Exception as ex:
        return 502, {"state": "error", "detail": (type(ex).__name__ + ": " + str(ex))[:300]}
