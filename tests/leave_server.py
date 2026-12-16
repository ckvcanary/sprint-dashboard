"""Local stand-in for the leave relay and the GitHub job behind it.
It serves a scratch copy of the site and answers POST /api/leave the way api/leave.js does (same checks), then writes data/leave.json with the real scripts/apply_leave.py after a short delay,
so the page can be tried end to end on this computer without touching GitHub, Vercel or Jira.
    python3 tests/leave_server.py 8796          (a preview you can click through; edits only the scratch copy)"""
import datetime as dt, functools, http.server, json, pathlib, shutil, sys, tempfile, threading, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import apply_leave


class Server:
    def __init__(self, port=0, delay=1.0, site=None, leave=None):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="leave-site-"))
        shutil.copy(ROOT / "index.html", self.dir / "index.html"); shutil.copytree(site or ROOT / "data", self.dir / "data")
        if leave is not None: (self.dir / "data" / "leave.json").write_text(json.dumps(leave))
        self.delay, self.mode, self.posts, self.lock = delay, "ok", [], threading.Lock()
        outer = self; self.file = self.dir / "data" / "leave.json"

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k): super().__init__(*a, directory=str(outer.dir), **k)
            def log_message(s, *a): pass
            def end_headers(s): s.send_header("Cache-Control", "no-store"); super().end_headers()
            def reply(s, code, obj):
                b = json.dumps(obj).encode(); s.send_response(code); s.send_header("Content-Type", "application/json"); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
            def do_POST(s):
                if s.path.split("?")[0] != "/api/leave": return s.reply(404, {"state": "missing"})
                body = s.rfile.read(int(s.headers.get("Content-Length", 0) or 0)); outer.posts.append(body.decode())
                if outer.mode == "down": return s.reply(502, {"state": "error", "detail": "GitHub answered 500"})
                if outer.mode == "limit": return s.reply(429, {"state": "limit"})
                if outer.mode == "missing": return s.reply(404, {"state": "missing"})
                try:
                    b = json.loads(body); name, ch = apply_leave.clean(b.get("name"), b.get("changes"))
                except Exception as e:
                    return s.reply(400, {"state": "refused", "detail": str(e)})
                s.reply(200, {"state": "queued"})
                if outer.mode == "lost": return                                   # the job never writes the file
                def job():
                    time.sleep(outer.delay)
                    with outer.lock:
                        cur = json.loads(outer.file.read_text()) if outer.file.exists() else {}
                        outer.file.write_text(json.dumps(apply_leave.apply(cur, name, ch, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))))
                threading.Thread(target=job, daemon=True).start()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H); self.port = self.srv.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"; threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def leave(self): return json.loads(self.file.read_text())
    def stop(self): self.srv.shutdown()


if __name__ == "__main__":
    sv = Server(int(sys.argv[1]) if len(sys.argv) > 1 else 8796); print("Preview with a working leave save:", sv.url + "/index.html", "\nScratch copy:", sv.dir); threading.Event().wait()
