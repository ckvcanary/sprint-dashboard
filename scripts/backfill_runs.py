"""Backfill GitHub run ids into old data/runs.json rows (24 Dec 2026).

Rows written before 23 Dec 2026 carry no run id, so the Pull log shows them as Unverified. This matches each such row to the GitHub Actions run of
refresh.yml that wrote it and adds the proof the newer rows carry: run (id), att (attempt), ev (event), src (who started it) and bf = 1 (backfilled).

A row gets a run id only when exactly one run fits, and only when GitHub shows that the pull worked in that run:
  * the run started at most 3 minutes before the row's time (a pull writes its row 6 to 35 s after the run starts) and not after it,
  * the event fits the row (a "manual" row comes from workflow_dispatch; a "schedule" row from schedule, or from workflow_dispatch by the cron-job.org timer),
  * no other row already carries that run id,
  * the run succeeded, or (older one-job workflow, where a GitHub Pages deploy failure failed the whole run) its "Pull from Jira" and "Save data" steps both succeeded;
    such a row also gets proof = "steps".
A row with no fitting run, or with two, gets bf = "none" and stays Unverified (it is never claimed as pulled), and it is not looked at again.

Used two ways:
  * scripts/refresh.py calls backfill() before it writes runs.json, so the next pull on GitHub Actions saves the backfilled ids (GITHUB_TOKEN with actions: read);
  * python3 scripts/backfill_runs.py [--runs data/runs.json] [--write]   dry run by default; prints what it would change.
"""
import datetime as dt, json, os, sys, urllib.request

REPO = "ckvcanary/sprint-dashboard"
WINDOW = dt.timedelta(minutes=3)
PULL_STEP, SAVE_STEP = "Pull from Jira", "Save data"


def _t(s):
    return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def needs_proof(r):
    """A row that says it pulled, carries no run id, was not checked before and was written before rows carried their own proof (no ev)."""
    return isinstance(r, dict) and r.get("ok") is True and r.get("trigger") in ("schedule", "manual") and not r.get("run") and "bf" not in r and "ev" not in r and bool(r.get("at"))


def _event_fits(row, g):
    ev = g.get("event")
    return ev == "workflow_dispatch" if row.get("trigger") == "manual" else ev in ("schedule", "workflow_dispatch")


def _steps_ok(jobs):
    """The pull and the save both succeeded in the job that ran them."""
    for j in jobs or []:
        st = {s.get("name", ""): s.get("conclusion") for s in j.get("steps") or []}
        if st.get(PULL_STEP) == "success" and any(n.startswith(SAVE_STEP) and c == "success" for n, c in st.items()): return True
    return False


def backfill(rows, gh_runs, jobs_of=None):
    """rows: runs.json (changed in place and returned); gh_runs: GitHub workflow runs of refresh.yml; jobs_of(run_id) -> jobs list (only for runs that did not succeed).
    Returns (rows, stats)."""
    stats = {"proven": 0, "steps": 0, "none": 0}
    todo = [r for r in rows if needs_proof(r)]
    if not todo: return rows, stats
    used = {str(r.get("run")) for r in rows if isinstance(r, dict) and r.get("run")}
    runs = [g for g in gh_runs if g.get("id") and (g.get("run_started_at") or g.get("created_at"))]
    for r in todo:
        at = _t(r["at"])
        fit = [g for g in runs if str(g["id"]) not in used and _event_fits(r, g)
               and _t(g.get("run_started_at") or g["created_at"]) <= at <= _t(g.get("run_started_at") or g["created_at"]) + WINDOW
               and (not g.get("updated_at") or at <= _t(g["updated_at"]))]
        g = fit[0] if len(fit) == 1 else None
        proof = None
        if g is not None:
            if g.get("conclusion") == "success": proof = "run"
            elif g.get("status") == "completed" and jobs_of is not None:
                try: proof = "steps" if _steps_ok(jobs_of(g["id"])) else None
                except Exception: proof = None
        if not proof:
            r["bf"] = "none"; stats["none"] += 1; continue
        ev = g.get("event")
        src = "github-schedule" if ev == "schedule" else ("cron-job.org" if r.get("trigger") == "schedule" else "button")
        r.update({"run": str(g["id"]), "att": int(g.get("run_attempt") or 1), "ev": ev, "src": src, "bf": 1})
        if proof == "steps": r["proof"] = "steps"; stats["steps"] += 1
        used.add(str(g["id"])); stats["proven"] += 1
    return rows, stats


def _get(url, token=None):
    h = {"User-Agent": "sprint-dashboard-backfill", "Accept": "application/vnd.github+json"}
    if token: h["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r: return json.load(r)


def github_runs(since, token=None, max_pages=20):
    out, page = [], 1
    while page <= max_pages:
        j = _get(f"https://api.github.com/repos/{REPO}/actions/workflows/refresh.yml/runs?per_page=100&page={page}&created=%3E%3D{since.strftime('%Y-%m-%dT%H:%M:%SZ')}", token)
        w = j.get("workflow_runs", []); out += w
        if len(w) < 100: break
        page += 1
    return out


def github_jobs(run_id, token=None):
    return _get(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/jobs", token).get("jobs", [])


def backfill_from_github(rows, token=None):
    """Reads GitHub only when a row still needs proof (once: afterwards every old row has a run id or bf = "none")."""
    todo = [r for r in rows if needs_proof(r)]
    if not todo: return rows, {"proven": 0, "steps": 0, "none": 0, "skipped": "nothing to backfill"}
    since = min(_t(r["at"]) for r in todo) - dt.timedelta(hours=1)
    gh = github_runs(since, token)
    return backfill(rows, gh, lambda rid: github_jobs(rid, token))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--runs", default=os.path.join(os.path.dirname(__file__), "..", "data", "runs.json")); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rows = json.load(open(a.runs))
    rows, st = backfill_from_github(rows, os.environ.get("GH_API_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    print("backfill:", json.dumps(st))
    if a.write:
        with open(a.runs, "w") as f: json.dump(rows, f, separators=(",", ":"))
        print("written", a.runs)
    sys.exit(0)
