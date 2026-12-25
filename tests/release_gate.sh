#!/bin/sh
# One release gate (25 Dec 2026): the same checks as tests/predeploy.sh (full) and tests/qa_gate/run_gate.py, in ONE pytest run instead of two.
# Before, predeploy ran the whole suite and the QA gate then ran most of the same tests again (about 20 extra minutes).
# Here every test, including tests/qa_gate/, runs once with the real data switched on; the QA gate then reads that run's results (--no-run)
# and checks every case in cases.csv. The verdict needs both: no failed test, and GATE PASSED.
#   tests/release_gate.sh            build + one full run + case check (about 20 minutes)
# Set DASH_PASSWORD to the team password to include the sign-in tests; without it they are skipped and the summary says so.
echo "NOTE: tests/gate.sh is the single gate now (it runs everything this script runs, plus the matrix audits, baseline and obligations). Prefer: tests/gate.sh --full"
cd "$(dirname "$0")/.." || exit 1
PY="${PYTHON:-python3}"
RESULTS=""; FAILED=0
step() { RESULTS="$RESULTS\n  $1: $2"; [ "$2" = "PASS" ] || [ "$2" = "SKIPPED" ] || FAILED=1; }

echo "1. Build the page from template.html"
if "$PY" scripts/build.py >/dev/null 2>&1; then step "Build" PASS; else step "Build" FAIL; fi

SIGNIN="run"
if [ -z "$DASH_PASSWORD" ]; then export DASH_PASSWORD=x; SIGNIN="skipped"; fi
export DASH_REAL=1 FUZZ_N="${FUZZ_N:-600}"

echo "2. Every test once (sample data, real data, maths fuzz, layout, phone, security, relays, QA gate flows)"
cd tests || exit 1
if [ "$SIGNIN" = "skipped" ]; then
  # deselect exactly the tests that type the real team password (the QA gate's own list, qa_gate/run_gate.py needs_password), not whole files:
  # every other sign-in test (gate shows first, wrong password, markers, teammate refresh) still runs (25 Dec 2026: excluding test_gate.py and "session" left 8 cases NOT RUN)
  KEXPR=$("$PY" -c "import sys; sys.path.insert(0, 'qa_gate'); import run_gate as g; print('not (' + ' or '.join(sorted({t.split('::')[1] for t in g.needs_password()})) + ')')")
  "$PY" -m pytest . -q --tb=short -p no:cacheprovider -k "$KEXPR" --junitxml=qa_gate/results.xml -o junit_family=xunit1
else
  "$PY" -m pytest . -q --tb=short -p no:cacheprovider --junitxml=qa_gate/results.xml -o junit_family=xunit1
fi
[ $? -eq 0 ] && step "Full test suite (one run)" PASS || step "Full test suite (one run)" FAIL
cd .. || exit 1

echo "3. QA gate: every case in cases.csv checked against that run"
"$PY" tests/qa_gate/run_gate.py --no-run; [ $? -eq 0 ] && step "QA gate (cases)" PASS || step "QA gate (cases)" FAIL
[ "$SIGNIN" = "skipped" ] && step "Sign-in tests" SKIPPED

printf "\nSummary:$RESULTS\n"
if [ $FAILED -eq 0 ]; then echo "SAFE TO DEPLOY"; else echo "DO NOT DEPLOY: fix the failures above first"; fi
exit $FAILED
