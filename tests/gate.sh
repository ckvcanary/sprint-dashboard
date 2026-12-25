#!/bin/sh
# THE gate (26 Dec 2026): one command, one verdict. Ends with exactly SAFE TO DEPLOY or DO NOT DEPLOY.
#   tests/gate.sh            tier chosen from what changed (quick for a one-page change, full otherwise; unsure = full)
#   tests/gate.sh --quick    force the quick tier (about 5 minutes)     --full   force the full tier (everything release_gate.sh ran, plus the new stages)
#   tests/gate.sh --explain  why a tier was chosen                      --live   add the read-only Jira and live-site audits
#   tests/gate.sh --strict   known findings block too                   --accept "reason"   record the current numbers as the baseline (ledger entry)
# Set DASH_PASSWORD to the real team password to include the sign-in tests; otherwise they are skipped and the summary says so. GATE_JOBS=4 runs pytest in parallel (xdist).
cd "$(dirname "$0")/.." || exit 1
exec "${PYTHON:-python3}" tests/gate/gate.py "$@"
