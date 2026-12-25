"""Pre-trade risk checks: hard limits evaluated in a few seconds, no browser. Any breach is DO NOT DEPLOY.
    python3 tests/gate/risk.py          prints each check and exits 1 on a breach"""
import datetime as dt, json, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SECRETS = [("GitHub token", r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"), ("Atlassian token", r"ATATT[A-Za-z0-9_\-=]{30,}"), ("API secret key", r"\bsk-[A-Za-z0-9]{32,}"),
           ("Slack token", r"xox[abprs]-[A-Za-z0-9-]{20,}"), ("Private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), ("AWS key", r"\bAKIA[0-9A-Z]{16}\b"), ("Groq key", r"\bgsk_[A-Za-z0-9]{40,}")]
REQUIRED = {"map.json": ["sprints", "epics", "stories", "asOf"], "meta.json": ["refreshedAt"], "burndown.json": [], "runs.json": []}
HOBBY_FUNCTION_LIMIT = 12
PULL_CAP_24H = 95


def page_limit():
    m = re.search(r"st_size\s*<\s*([\d_]+)", (ROOT / "tests" / "test_guards.py").read_text())
    return int(m.group(1).replace("_", "")) if m else 700_000


def check_page_size():
    f = ROOT / "index.html"
    if not f.exists(): return "index.html is not built (run scripts/build.py)"
    s, lim = f.stat().st_size, page_limit()
    return None if s < lim else f"index.html is {s} bytes, the guard is {lim}"


def check_function_count():
    n = len([p for p in (ROOT / "api").iterdir() if p.is_file() and p.suffix in (".js", ".py", ".mjs", ".ts")])
    return None if n <= HOBBY_FUNCTION_LIMIT else f"{n} serverless functions in api/ (the free Vercel plan allows {HOBBY_FUNCTION_LIMIT})"


def check_no_secrets():
    hits = []
    files = [ROOT / "index.html", ROOT / "template.html"] + sorted((ROOT / "data").glob("*.json")) + sorted((ROOT / "api").glob("*"))
    for f in files:
        if not f.is_file(): continue
        t = f.read_text(errors="ignore")
        for kind, rx in SECRETS:
            if re.search(rx, t): hits.append(f"{kind} pattern in {f.relative_to(ROOT)}")      # the match itself is never printed
    return "; ".join(hits) or None


def check_headers():
    try: v = json.loads((ROOT / "vercel.json").read_text())
    except Exception as e: return f"vercel.json unreadable: {e}"
    keys = {h["key"] for blk in v.get("headers", []) for h in blk.get("headers", [])}
    miss = [k for k in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy") if k not in keys]
    return f"vercel.json lacks headers: {miss}" if miss else None


def check_data_files():
    bad = []
    for name, keys in REQUIRED.items():
        f = ROOT / "data" / name
        try: d = json.loads(f.read_text())
        except Exception as e: bad.append(f"{name}: {str(e)[:60]}"); continue
        if keys and (not isinstance(d, dict) or any(k not in d for k in keys)): bad.append(f"{name}: missing {[k for k in keys if not isinstance(d, dict) or k not in d]}")
    return "; ".join(bad) or None


def check_env_not_tracked():
    try: out = subprocess.run(["git", "ls-files", ".env", ".env.local"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception: return None
    return ".env is tracked by git" if out else None


def check_pulls_in_24h():
    try: runs = json.loads((ROOT / "data" / "runs.json").read_text())
    except Exception: return None
    ts = [dt.datetime.fromisoformat(r["at"].replace("Z", "+00:00")) for r in runs if isinstance(r, dict) and r.get("at")]
    if not ts: return None
    end = max(ts); n = sum(1 for t in ts if end - t <= dt.timedelta(hours=24))
    return None if n < PULL_CAP_24H else f"{n} pulls in the last 24 hours (the cap is {PULL_CAP_24H} of the 100 deployments the free plan allows)"


CHECKS = [("Page size under the guard", check_page_size), ("Serverless function count", check_function_count), ("No secrets in page, template, data or api", check_no_secrets),
          ("Security headers in vercel.json", check_headers), ("Data files valid with required keys", check_data_files), (".env not tracked by git", check_env_not_tracked),
          ("Pulls in 24 h under the cap", check_pulls_in_24h)]


def run():
    return [(name, fn()) for name, fn in CHECKS]


if __name__ == "__main__":
    res = run()
    for n, e in res: print(("PASS  " if e is None else "FAIL  ") + n + ("" if e is None else ": " + e))
    sys.exit(1 if any(e for _, e in res) else 0)
