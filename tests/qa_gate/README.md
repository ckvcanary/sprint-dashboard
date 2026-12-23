# QA gate for the sprint dashboard

One command that runs every catalogued test case and says **GATE PASSED** or **GATE FAILED**.

```
python3 tests/qa_gate/run_gate.py              # every case (about 20 to 30 minutes)
python3 tests/qa_gate/run_gate.py --quick      # P0 cases only
python3 tests/qa_gate/run_gate.py --area CAP   # one area by prefix or name; --area CAP,BDP or repeat --area
python3 tests/qa_gate/run_gate.py --no-run     # only check that every test id exists and rebuild the outputs from the last run
```

Set `DASH_PASSWORD` to the real team password to include the sign-in tests. Without it (or with `x`) those tests are not run and their cases show **SKIPPED**, never PASS.
The gate sets `DASH_REAL=1`, so the real-data checks of `tests/predeploy.sh` run too. Nothing in the gate talks to Jira or the live site.

## Files
| File | What it is |
|---|---|
| `cases.csv` | The catalogue and the source of truth. One row per case: Case ID (area prefix + number), Area, Feature, Level, Priority, Title, Preconditions and data, Steps, Expected result (with numbers and a worked example where a formula is involved), five platform columns (Y/N), Automated test (pytest node ids separated by `;`, or `Manual`), Status, Notes. Edit it by hand. |
| `run_gate.py` | Reads the catalogue, runs every referenced test in one pytest run (`--junitxml`), fills Status per case, writes the outputs, exits 1 on GATE FAILED. |
| `results.csv` | The catalogue with Status and Reason from the last run. |
| `results.xml`, `last_run.log` | pytest's JUnit file and log of the last run. |
| `test_gate_units.py` | Unit cases with hand-worked numbers: sprint calendar, capacity 64 h / 72 h, leave cleaning rules, working hours that have passed, one person's Burndown numbers (the independent model itself), the printed-sum checker, story point bands, the leave script at every boundary. |
| `test_gate_static_security.py` | Workflow inputs never reach a shell line directly, relays allow exactly the two team origins, secrets only from the environment, daily limits, `.vercelignore`, `.gitignore`, page headers. |
| `test_gate_hostile_data.py` | Every optional data file in a bad shape (null, list, text, number, wrong field types) and realistic odd values: every page must draw with no script error and no NaN or undefined. |
| `test_gate_flows.py` | End-to-end flows: a PM on a phone (Burndown per person, Math pill, switch sprint, generate a retrospective), a PM on a laptop walking every main page, a teammate's leave reaching Capacity, Scrum and Burndown. |
| `../../../reports/Audits_and_Checks/QA_Gate_Test_Matrix.xlsx` | The formatted matrix (Summary with live COUNTIFS by Area, Priority and Level x Status; Matrix; Failures). Rewritten on every run. |

## Statuses and the gate rule
| Status | Meaning |
|---|---|
| PASS | Every referenced test ran and passed (a note says when some parameter runs were skipped by the test itself) |
| FAIL | A referenced test failed, or a referenced test id does not exist |
| SKIPPED | Needs the real team password, or every referenced test skipped itself |
| NOT RUN | Selected but no result came back, or not selected in this run (`--quick`, `--area`) |
| MANUAL | No automated test: the Steps column says what to do by hand |
| NOT PRESENT | An optional test file another agent is still writing (`test_break_23dec.py`, `test_phone_hunt_23dec.py`); expanded automatically once it exists |

**GATE FAILED** when any selected P0 or P1 case is FAIL or NOT RUN, or any test id in the catalogue does not exist. P2 cases are reported only.

## How tests/predeploy.sh should call the gate
predeploy.sh is not changed by this work. To make the gate part of every deploy, add one step after the build (the gate already includes the full suite and the real-data checks, so it can replace steps 2 and 3 of the full mode):

```sh
echo "2. QA gate (every catalogued case, real-data checks included)"
"$PY" tests/qa_gate/run_gate.py; [ $? -eq 0 ] && step "QA gate" PASS || step "QA gate" FAIL
```

and in `--quick` mode: `"$PY" tests/qa_gate/run_gate.py --quick`.

## Adding a case
1. Add a row to `cases.csv` with the next number of its area prefix (for example `CAP-029`).
2. Name the pytest node id (`test_capacity.py::test_table_totals`, or a single parameter such as `test_story_coverage.py::test_points_bands_at_every_boundary[4.5-2]`), or write `Manual` and exact steps.
3. Run `python3 tests/qa_gate/run_gate.py --no-run` to check the id exists, then `--area <prefix>` to run it.
