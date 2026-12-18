"""Local stand-in for the leave relay and the GitHub job behind it.
It serves a scratch copy of the site and answers POST /api/leave the way api/leave.js does (same checks), then writes data/leave.json with the real scripts/apply_leave.py after a short delay,
so the page can be tried end to end on this computer without touching GitHub, Vercel or Jira.
    python3 tests/leave_server.py 8796          (a preview you can click through; edits only the scratch copy)"""
import datetime as dt, functools, http.server, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import apply_leave


class Server:
    def __init__(self, port=0, delay=1.0, site=None, leave=None, real_refresh=False):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="leave-site-"))
        shutil.copy(ROOT / "index.html", self.dir / "index.html"); shutil.copytree(site or ROOT / "data", self.dir / "data")
        if leave is not None: (self.dir / "data" / "leave.json").write_text(json.dumps(leave))
        self.delay, self.mode, self.posts, self.lock = delay, "ok", [], threading.Lock()
        self.real_refresh, self.busy = real_refresh, threading.Lock()
        if real_refresh: shutil.copytree(ROOT / "scripts", self.dir / "scripts")
        outer = self; self.file = self.dir / "data" / "leave.json"

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k): super().__init__(*a, directory=str(outer.dir), **k)
            def log_message(s, *a): pass
            def end_headers(s): s.send_header("Cache-Control", "no-store"); super().end_headers()
            def reply(s, code, obj):
                b = json.dumps(obj).encode(); s.send_response(code); s.send_header("Content-Type", "application/json"); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
            def do_POST(s):
                if s.path.split("?")[0] == "/api/refresh":      # preview only: the real pull from Jira into the scratch copy
                    if not outer.real_refresh: return s.reply(404, {"state": "missing"})
                    outer.start_refresh(); return s.reply(200, {"state": "started", "since": int(time.time() * 1000)})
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

    def start_refresh(self):
        env = dict(os.environ)
        for p in (ROOT / ".env", ROOT.parent / ".env"):
            if p.exists():
                for l in p.read_text().splitlines():
                    if "=" in l and not l.lstrip().startswith("#"): k, v = l.strip().split("=", 1); env.setdefault(k, v.strip("\"'"))
        def job():
            if not self.busy.acquire(blocking=False): return
            try:
                r = subprocess.run([sys.executable, str(self.dir / "scripts" / "refresh.py")], cwd=self.dir, env=env, capture_output=True, text=True)
                print(time.strftime("%H:%M:%S"), "refresh:", (r.stdout + r.stderr).strip().splitlines()[-1:], flush=True)
            finally: self.busy.release()
        threading.Thread(target=job, daemon=True).start()

    def refresh_now(self):
        self.start_refresh(); time.sleep(1)
        while self.busy.locked(): time.sleep(1)

    def leave(self): return json.loads(self.file.read_text())
    def stop(self): self.srv.shutdown()


if __name__ == "__main__":
    sv = Server(int(sys.argv[1]) if len(sys.argv) > 1 else 8796, real_refresh=True); print("First pull from Jira ...", flush=True); sv.refresh_now(); print("Preview with a working leave save and a real Refresh from Jira:", sv.url + "/index.html", "\nScratch copy:", sv.dir); threading.Event().wait()
