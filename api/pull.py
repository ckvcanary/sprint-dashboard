# The Vercel pull (25 Dec 2026). Called only by api/refresh.js on a Refresh click, never by the page: it needs the x-pull-key header, an HMAC of the private
# BLOB_READ_WRITE_TOKEN that only the two functions can work out. It runs scripts/vercel_pull.py (lock, inputs from the Blob store, scripts/refresh.py, bundle and
# pointer back to the store) and answers with the pull's stamp and stage times. Any failure answers 5xx, and api/refresh.js then starts the GitHub Actions pull.
import hmac, json, os, pathlib, sys, time
from http.server import BaseHTTPRequestHandler

HERE = pathlib.Path(__file__).resolve().parent
for p in (HERE.parent / "scripts", pathlib.Path.cwd() / "scripts"):
    if (p / "vercel_pull.py").exists():
        sys.path.insert(0, str(p)); break
import vercel_pull as VP  # noqa: E402

MAX_BODY = 4096


def answer(h, code, obj):
    b = json.dumps(obj).encode()
    h.send_response(code)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Content-Length", str(len(b)))
    h.end_headers()
    h.wfile.write(b)


def authorised(headers, env):
    tok = env.get("BLOB_READ_WRITE_TOKEN") or ""
    got = headers.get("x-pull-key") or ""
    return bool(tok) and hmac.compare_digest(got, VP.pull_key(tok))


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not authorised(self.headers, os.environ): return answer(self, 403, {"state": "denied"})
        try:
            n = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(min(n, MAX_BODY)) or b"{}") if n else {}
        except ValueError:
            return answer(self, 400, {"state": "refused"})
        click = body.get("click")
        now = int(time.time() * 1000)
        if not isinstance(click, (int, float)) or not (now - 120000 <= click <= now + 5000): click = now      # the server time of the click (api/refresh.js); never trusted beyond 2 minutes
        req = "|".join(x for x in (str(body.get("req") or "")[:58], str(self.headers.get("x-vercel-id") or "")[:58]) if x)      # the click's Vercel request id (api/refresh) and this function's own
        code, out = VP.pull(int(click), req)
        return answer(self, code, out)

    def do_GET(self):
        return answer(self, 405, {"state": "denied"})

    def log_message(self, *a):
        pass
