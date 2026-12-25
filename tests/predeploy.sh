#!/bin/sh
# Run before EVERY deploy. Nothing is deployed by this script; it only says whether it is safe to deploy.
#   tests/predeploy.sh            build + full test suite + real-data checks (about 20 minutes)
#   tests/predeploy.sh --quick    build + maths checks + real-data numbers only (a few minutes)
#   tests/predeploy.sh --live     also the read-only checks against Jira and the live Vercel site (needs .env with the Jira login)
# Set DASH_PASSWORD to the team password to include the sign-in tests; without it they are skipped and the summary says so.
echo "NOTE: tests/gate.sh is the single gate now (it runs everything this script runs, plus the matrix audits, baseline and obligations). Prefer: tests/gate.sh --full"
cd "$(dirname "$0")/.." || exit 1
PY="${PYTHON:-python3}"
MODE="full"; LIVE=0
for a in "$@"; do case "$a" in --quick) MODE="quick" ;; --live) LIVE=1 ;; *) echo "usage: $0 [--quick] [--live]"; exit 2 ;; esac; done
RESULTS=""; FAILED=0
step() { RESULTS="$RESULTS\n  $1: $2"; [ "$2" = "PASS" ] || [ "$2" = "SKIPPED" ] || FAILED=1; }

echo "1. Build the page from template.html"
if "$PY" scripts/build.py >/dev/null 2>&1; then step "Build" PASS; else step "Build" FAIL; fi

SIGNIN="run"
if [ -z "$DASH_PASSWORD" ]; then export DASH_PASSWORD=x; SIGNIN="skipped"; fi

if [ "$MODE" = "quick" ]; then
  echo "2. Maths checks (sample data)"
  if [ "$SIGNIN" = "skipped" ]; then "$PY" -m pytest tests -m math -q --tb=short -p no:cacheprovider -k "not gate and not session and not blocked_browser_storage"; else "$PY" -m pytest tests -m math -q --tb=short -p no:cacheprovider; fi
  [ $? -eq 0 ] && step "Maths checks" PASS || step "Maths checks" FAIL
  echo "3. Real-data numbers across pages and against the independent model"
  DASH_REAL=1 "$PY" -m pytest tests/test_predeploy_realdata.py tests/test_math_realdata.py -q --tb=short -p no:cacheprovider -k "agree or add_up or model"
  [ $? -eq 0 ] && step "Real-data numbers" PASS || step "Real-data numbers" FAIL
else
  echo "2. Full test suite (sample data: maths fuzzed against an independent model, layout, phone, guide, security, relay, refresh script)"
  export FUZZ_N="${FUZZ_N:-600}"      # made-up sprints per page in the maths fuzz (160 is the everyday default; 3000 or more for a release)
  if [ "$SIGNIN" = "skipped" ]; then "$PY" -m pytest tests -q --tb=short -p no:cacheprovider -k "not gate and not session and not blocked_browser_storage"; else "$PY" -m pytest tests -q --tb=short -p no:cacheprovider; fi
  [ $? -eq 0 ] && step "Full test suite" PASS || step "Full test suite" FAIL
  echo "3. Real-data checks (numbers across pages and against the independent model, 10x data, random clicks, desktop and phone layout)"
  DASH_REAL=1 "$PY" -m pytest tests/test_predeploy_realdata.py tests/test_math_realdata.py -q --tb=short -p no:cacheprovider
  [ $? -eq 0 ] && step "Real-data checks" PASS || step "Real-data checks" FAIL
fi
[ "$SIGNIN" = "skipped" ] && step "Sign-in tests" SKIPPED

if [ $LIVE -eq 1 ]; then
  echo "4. Live checks (read-only): Burndown numbers on the live site re-derived from Jira, then the live smoke test"
  "$PY" tests/audit_burndown.py https://sprint-dashboard-umber.vercel.app; [ $? -eq 0 ] && step "Live Burndown audit" PASS || step "Live Burndown audit" FAIL
  "$PY" tests/live_smoke.py https://sprint-dashboard-umber.vercel.app; [ $? -eq 0 ] && step "Live smoke test" PASS || step "Live smoke test" FAIL
  "$PY" tests/audit_pulls.py; [ $? -eq 0 ] && step "Pull proof audit (every pulled row has a real GitHub run)" PASS || step "Pull proof audit (every pulled row has a real GitHub run)" FAIL
fi

printf "\nSummary:$RESULTS\n"
if [ $FAILED -eq 0 ]; then echo "SAFE TO DEPLOY"; else echo "DO NOT DEPLOY: fix the failures above first"; fi
exit $FAILED
