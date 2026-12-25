"""Pretend services for tests/test_vercel_pull_25dec.py: a Jira that answers over HTTP (wrapping the World of test_fast_refresh_24dec.py, so a child
process running scripts/refresh.py can reach it), and a private Vercel Blob store that speaks the HTTP of @vercel/blob 2.9.0 (put with x-allow-overwrite and
x-if-match, delete with x-if-match, read with ?cache=0). Nothing here reaches a real service."""
import hashlib, json, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _Quiet(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body=b"", headers=None):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code)
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)


def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


class JiraServer:
    """world.api(path, body) over HTTP. delay: seconds added to every answer (to make pulls overlap); fail_auth: 401 on everything."""
    def __init__(self, world, delay=0.0):
        self.world, self.delay, self.fail_auth, self.inflight, self.max_inflight_pulls, self.lock = world, delay, False, 0, 0, threading.Lock()
        outer = self

        class H(_Quiet):
            def handle_one(self, body):
                if outer.fail_auth: return self.send(401, {"errorMessages": ["bad token"]})
                if outer.delay: time.sleep(outer.delay)
                try: out = outer.world.api(self.path, body)
                except AssertionError as ex: return self.send(400, {"errorMessages": [str(ex)]})
                self.send(200, out, {"Content-Type": "application/json"})

            def do_GET(self): self.handle_one(None)

            def do_POST(self):
                n = int(self.headers.get("content-length") or 0)
                self.handle_one(json.loads(self.rfile.read(n) or b"null"))

        self.srv, self.url = serve(H)

    def close(self): self.srv.shutdown()


class BlobServer:
    """A private Blob store: {path: (bytes, etag)}. Records every operation in .ops as (kind, path, headers)."""
    TOKEN = "vercel_blob_rw_TESTSTORE_secret"

    def __init__(self):
        self.store, self.ops, self.lock, self.fail = {}, [], threading.Lock(), set()
        self.n = 0
        outer = self

        class H(_Quiet):
            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if self.headers.get("authorization") != "Bearer " + outer.TOKEN: return self.send(403, {"error": {"code": "forbidden"}})
                if not u.path.startswith("/read/"): return self.send(404)
                p = urllib.parse.unquote(u.path[len("/read/"):])
                with outer.lock:
                    outer.ops.append(("get", p, {"fresh": "cache=0" in (u.query or "")}))
                    if "get" in outer.fail: return self.send(500)
                    v = outer.store.get(p)
                if v is None: return self.send(404)
                self.send(200, v[0], {"etag": v[1], "Content-Type": "application/octet-stream"})

            def do_PUT(self):
                u = urllib.parse.urlparse(self.path); p = urllib.parse.parse_qs(u.query)["pathname"][0]
                b = self.rfile.read(int(self.headers.get("content-length") or 0))
                h = {k.lower(): v for k, v in self.headers.items()}
                if h.get("authorization") != "Bearer " + outer.TOKEN or h.get("x-api-version") != "13" or h.get("x-vercel-blob-access") != "private": return self.send(403, {"error": {"code": "forbidden"}})
                with outer.lock:
                    outer.ops.append(("put", p, h))
                    if "put" in outer.fail or any(p.startswith(f) for f in outer.fail): return self.send(503, {"error": {"code": "service_unavailable"}})
                    cur = outer.store.get(p)
                    if h.get("x-if-match"):
                        if not cur or cur[1] != h["x-if-match"]: return self.send(412, {"error": {"code": "precondition_failed"}})
                    elif cur is not None and h.get("x-allow-overwrite") != "1":
                        return self.send(400, {"error": {"code": "bad_request", "message": "This blob already exists"}})
                    outer.n += 1; etag = '"%s"' % hashlib.md5(b + str(outer.n).encode()).hexdigest()
                    outer.store[p] = (b, etag)
                self.send(200, {"url": "https://x/" + p, "pathname": p, "etag": etag})

            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
                h = {k.lower(): v for k, v in self.headers.items()}
                if h.get("authorization") != "Bearer " + outer.TOKEN: return self.send(403, {"error": {"code": "forbidden"}})
                if not self.path.startswith("/api/blob/delete"): return self.send(404)
                with outer.lock:
                    outer.ops.append(("del", b.get("urls"), h))
                    if h.get("x-if-match"):
                        cur = outer.store.get(b["urls"][0])
                        if not cur or cur[1] != h["x-if-match"]: return self.send(412, {"error": {"code": "precondition_failed"}})
                    for p in b.get("urls") or []: outer.store.pop(p, None)
                self.send(200, {})

        self.srv, self.url = serve(H)

    def client(self):
        import vercel_pull as VP
        return VP.Blob(self.TOKEN, api=self.url + "/api/blob", read_base=self.url + "/read", timeout=10)

    def put_json(self, p, obj, etag='"seed"'):
        self.store[p] = (json.dumps(obj).encode(), etag)

    def json(self, p):
        v = self.store.get(p); return json.loads(v[0]) if v else None

    def writes(self):
        return [o for o in self.ops if o[0] == "put"]

    def close(self): self.srv.shutdown()
