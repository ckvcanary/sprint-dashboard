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
Backfilled rows (bf = 1, written by scripts/backfill_runs.py) are checked like any other row with a run id; one whose run did not succeed (proof = "steps",
the old one-job workflow where a failed GitHub Pages deploy failed the run) passes only when GitHub shows its "Pull from Jira" and "Save data" steps succeeded.
Rows the backfill could not match (bf = "none") stay unverified notes.
Vercel pulls (25 Dec 2026: ev = "vercel", src = "button-vercel", written by a Refresh click that read Jira inside a Vercel function) have no GitHub run. Their proof is
the pull id (pull, "vp" plus 18 letters or digits, also part of the bundle's name in the store) and the Vercel request id (req). Such a row passes when both are present,
the pull id is used by no other row and it claims no GitHub run; a row that says vercel without them is a problem, never an unverified note.
It never writes anything, anywhere."""
import argparse, datetime as dt, json, re, sys, urllib.request

VERCEL_PULL = re.compile(r"^vp[0-9a-z]{18}$")


def vercel_problem(r):
    """'' when a Vercel row carries its proof, else what is wrong with it."""
    if r.get("run"): return "a Vercel pull row claims a GitHub run"
    if r.get("src") != "button-vercel": return "a Vercel pull row with another source"
    if not VERCEL_PULL.match(str(r.get("pull") or "")): return "a Vercel pull row without a valid pull id"
    if not str(r.get("req") or "").strip(): return "a Vercel pull row without its Vercel request id"
    return ""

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


def steps_ok(jobs):
    for j in jobs or []:
        st = {s.get("name", ""): s.get("conclusion") for s in j.get("steps") or []}
        if st.get("Pull from Jira") == "success" and any(n.startswith("Save data") and c == "success" for n, c in st.items()): return True
    return False


def audit(rows, gh_runs, now, since, jobs_of=None):
    """rows: runs.json; gh_runs: GitHub's workflow runs of refresh.yml; jobs_of(run id) -> jobs (for backfilled rows whose run did not succeed). Returns (problems, notes)."""
    problems, notes = [], []
    rows = [r for r in rows if isinstance(r, dict) and r.get("at")]
    rows = [r for r in rows if t(r["at"]) >= since]
    gh = {str(r["id"]): r for r in gh_runs}
    first_proof = min((t(r["at"]) for r in rows if (r.get("run") and r.get("bf") != 1) or (r.get("ev") == "vercel" and r.get("pull"))), default=None)      # the first row that carried its own proof when it was written
    seen, ids, vpulls = set(), {}, {}
    for r in rows:
        if r.get("ev") == "vercel" and pulled(r):
            why = vercel_problem(r)
            if why: problems.append(f"{r['at']}: {why}")
            else: vpulls[r["pull"]] = vpulls.get(r["pull"], 0) + 1
            continue
        if r.get("run") and pulled(r):
            ids[str(r["run"])] = ids.get(str(r["run"]), 0) + 1
        rid = str(r.get("run") or "")
        if rid: seen.add(rid)
        if not pulled(r): continue
        if not rid:
            if r.get("bf") == "none": notes.append(f"{r['at']}: unverified row (the backfill found no single successful run for it)"); continue
            if first_proof and t(r["at"]) > first_proof: problems.append(f"{r['at']}: a pulled row without a GitHub run id, written after rows started carrying one")
            else:
                near = [g for g in gh_runs if g.get("conclusion") == "success" and abs(t(g.get("run_started_at") or g["created_at"]) - t(r["at"])) <= WINDOW]
                notes.append(f"{r['at']}: unverified row (written before run ids), {'a successful run started within 3 minutes' if near else 'NO successful run within 3 minutes'}")
            continue
        g = gh.get(rid)
        if not g: problems.append(f"{r['at']}: run {rid} is not a run of refresh.yml on GitHub"); continue
        if r.get("proof") == "steps" and r.get("bf") == 1 and g.get("conclusion") != "success":
            if jobs_of is None or not steps_ok(jobs_of(rid)): problems.append(f"{r['at']}: backfilled run {rid} ended {g.get('conclusion')} and GitHub does not show its pull and save steps succeeding")
        elif g.get("conclusion") not in ("success", None) or (g.get("conclusion") is None and g.get("status") == "completed"): problems.append(f"{r['at']}: run {rid} ended {g.get('conclusion')}, yet the row says it pulled")
        st = t(g.get("run_started_at") or g["created_at"])
        if not (st - dt.timedelta(minutes=1) <= t(r["at"]) <= st + WINDOW): problems.append(f"{r['at']}: run {rid} started at {g.get('run_started_at')}, more than 3 minutes away from the row")
        ev = r.get("ev")
        if ev and ev != "local" and g.get("event") and ev != g["event"]: problems.append(f"{r['at']}: row says {ev}, GitHub says {g['event']} for run {rid}")
    for pid, n in vpulls.items():
        if n > 1: problems.append(f"Vercel pull {pid} is claimed by {n} rows (one pull writes one row)")
    for rid, n in ids.items():
        if n > 1: problems.append(f"run {rid} is claimed by {n} pulled rows (one run writes one row)")
    for g in gh_runs:
        if g.get("conclusion") != "success": continue
        st = t(g.get("run_started_at") or g["created_at"])
        if not first_proof or st < since or st < first_proof - WINDOW or now - t(g.get("updated_at") or g["created_at"]) < SETTLE: continue
        if str(g["id"]) not in seen: problems.append(f"run {g['id']} ({g.get('event')}, started {g.get('run_started_at')}) succeeded but has no row in runs.json")
    return problems, notes


def gh_runs(since):
    out, page = [], 1
    while page <= 20:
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
    probs, notes = audit(rows, gh_runs(since), now, since, lambda rid: get(f"https://api.github.com/repos/{REPO}/actions/runs/{rid}/jobs").get("jobs", []))
    for n in notes: print("  note:", n)
    for p in probs: print("  PROBLEM:", p)
    print(f"Pull proof audit, last {a.days} days: {'ALL PASS' if not probs else str(len(probs)) + ' PROBLEM(S)'} ({len(notes)} unverified older rows)")
    sys.exit(1 if probs else 0)
