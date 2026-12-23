#!/usr/bin/env python3
"""Read-only proof that every pull in the Pull log really ran on GitHub Actions (24 Dec 2026).

  python3 tests/audit_pulls.py                       the live site and GitHub (no token: the repository is public)
  python3 tests/audit_pulls.py --days 3              only the last 3 days (default 7)
  python3 tests/audit_pulls.py --runs <file.json>    check a saved runs.json instead of the live one

Fails (exit 1) when:
  * a runs.json row that says it pulled (ok, trigger schedule or manual) carries a GitHub run id that GitHub does not know, that did not succeed,
    that is not the Refresh Jira data workflow, or that started more than 3 minutes away from the row's time;
  * a pulled row written after the first row with a run id has no run id (every new row must carry its proof);
  * a GitHub run of refresh.yml that succeeded has no row with its run id (a pull, a failure or a stood-down row): a run that is not accounted for.
Rows written before the first row with a run id cannot be proven; they are listed as unverified, matched by time only, never counted as proven.
It never writes anything, anywhere."""
import argparse, datetime as dt, json, sys, urllib.request

REPO = "ckvcanary/sprint-dashboard"
SITE = "https://sprint-dashboard-umber.vercel.app"
WINDOW = dt.timedelta(minutes=3)
SETTLE = dt.timedelta(minutes=5)        # a run that finished in the last 5 minutes may not have reached the data yet


def t(s):
    return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "sprint-dashboard-audit", "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)


def pulled(row):
    return isinstance(row, dict) and row.get("ok") is True and row.get("trigger") in ("schedule", "manual")


def audit(rows, gh_runs, now, since):
    """rows: runs.json; gh_runs: GitHub's workflow runs of refresh.yml. Returns (problems, notes)."""
    problems, notes = [], []
    rows = [r for r in rows if isinstance(r, dict) and r.get("at")]
    rows = [r for r in rows if t(r["at"]) >= since]
    gh = {str(r["id"]): r for r in gh_runs}
    first_proof = min((t(r["at"]) for r in rows if r.get("run")), default=None)
    seen = set()
    for r in rows:
        rid = str(r.get("run") or "")
        if rid: seen.add(rid)
        if not pulled(r): continue
        if not rid:
            if first_proof and t(r["at"]) > first_proof: problems.append(f"{r['at']}: a pulled row without a GitHub run id, written after rows started carrying one")
            else:
                near = [g for g in gh_runs if g.get("conclusion") == "success" and abs(t(g.get("run_started_at") or g["created_at"]) - t(r["at"])) <= WINDOW]
                notes.append(f"{r['at']}: unverified row (written before run ids), {'a successful run started within 3 minutes' if near else 'NO successful run within 3 minutes'}")
            continue
        g = gh.get(rid)
        if not g: problems.append(f"{r['at']}: run {rid} is not a run of refresh.yml on GitHub"); continue
        if g.get("conclusion") not in ("success", None) or (g.get("conclusion") is None and g.get("status") == "completed"): problems.append(f"{r['at']}: run {rid} ended {g.get('conclusion')}, yet the row says it pulled")
        st = t(g.get("run_started_at") or g["created_at"])
        if not (st - dt.timedelta(minutes=1) <= t(r["at"]) <= st + WINDOW): problems.append(f"{r['at']}: run {rid} started at {g.get('run_started_at')}, more than 3 minutes away from the row")
        ev = r.get("ev")
        if ev and ev != "local" and g.get("event") and ev != g["event"]: problems.append(f"{r['at']}: row says {ev}, GitHub says {g['event']} for run {rid}")
    for g in gh_runs:
        if g.get("conclusion") != "success": continue
        st = t(g.get("run_started_at") or g["created_at"])
        if not first_proof or st < since or st < first_proof - WINDOW or now - t(g.get("updated_at") or g["created_at"]) < SETTLE: continue
        if str(g["id"]) not in seen: problems.append(f"run {g['id']} ({g.get('event')}, started {g.get('run_started_at')}) succeeded but has no row in runs.json")
    return problems, notes


def gh_runs(since):
    out, page = [], 1
    while page <= 10:
        j = get(f"https://api.github.com/repos/{REPO}/actions/workflows/refresh.yml/runs?per_page=100&page={page}&created=%3E%3D{since.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        out += j.get("workflow_runs", [])
        if len(j.get("workflow_runs", [])) < 100: break
        page += 1
    return out


def live_runs():
    """runs.json from the store through the site's function (as the page reads it), else from the GitHub repository."""
    try: return get(SITE + "/api/data?f=runs.json", {"Origin": SITE})
    except Exception as ex: print("api/data not readable (", ex, "): reading runs.json from the GitHub repository")
    return get(f"https://api.github.com/repos/{REPO}/contents/data/runs.json?ref=main", {"Accept": "application/vnd.github.raw+json"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=7); ap.add_argument("--runs")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc); since = now - dt.timedelta(days=a.days)
    rows = json.load(open(a.runs)) if a.runs else live_runs()
    probs, notes = audit(rows, gh_runs(since), now, since)
    for n in notes: print("  note:", n)
    for p in probs: print("  PROBLEM:", p)
    print(f"Pull proof audit, last {a.days} days: {'ALL PASS' if not probs else str(len(probs)) + ' PROBLEM(S)'} ({len(notes)} unverified older rows)")
    sys.exit(1 if probs else 0)
