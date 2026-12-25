# The unified gate (tests/gate.sh)

One command, one verdict. The last line is exactly `SAFE TO DEPLOY` or `DO NOT DEPLOY`.

## Run
| Command | What it does |
|---|---|
| `tests/gate.sh` | picks the tier from what changed (`impact.yml`); unsure means full |
| `--quick` | about 5 min: gate self-checks and engine tests, the matrix on touched pages at 390 and 1440 px, impacted test files |
| `--full` | everything `release_gate.sh` ran (build, whole pytest suite once with junit, case check against that run, real data) plus the stages below |
| `--explain` | why the tier was chosen and which files map to which pages |
| `--live` | adds the read-only Jira and live-site audits |
| `--strict` | known findings block too |
| `--accept "reason"` | records the current facts as the baseline and writes a ledger entry |

`GATE_JOBS=4` runs pytest in parallel (pytest-xdist is installed; serial is the default because it is not yet proven on this suite). Every test has a 900 s timeout (`GATE_TIMEOUT`). Without the real `DASH_PASSWORD` the sign-in tests are skipped and the summary says so.

## Stages
0. Catalogue lint (duplicate ids, dead test references), pre-trade risk checks (`risk.py`: page size, function count, secrets, headers, data files, pull cap), app model vs template tabs.
1. Build. 2. Tests in one pytest session (includes `test_gate_selfcheck.py`, `test_gate_engine.py`, `test_gate_matrix.py`). 3. Case check (full tier).
4. Regression baseline (`baseline.py`): every Burndown, Capacity and Sprint success number for every person and sprint from the independent model over `data/`. Same input data with different numbers is a regression unless `baseline/ledger.yml` declares it. A new Jira pull is reported as a data change only.
5. Obligations (`obligations.py`): every template tab has a page in `app.yml`; every page was visited by every audit; no audit was vacuous; a deleted test needs a waiver in `waivers.yml`.

## The matrix and the audits
`app.yml` lists pages, themes, widths. `test_gate_matrix.py` visits every page x theme x width (sample data and real data), plus extra UI states chosen by a pairwise generator (`cover.py`), and runs every audit of `audits.py` on each visit. Ids are `GEN-<audit>-<hash>`; the generated list is written to `.run/generated_cases.csv`.
Every audit has a seeded defect page; `test_gate_selfcheck.py` requires it green on a correct page and red on the defect. An audit that examines too few elements over a run fails (vacuity guard).

## Accept a change
1. Run the gate. 2. Regression listed: if intended, `tests/gate.sh --accept "why"` (declares the changed keys). 3. A finding: fix it, or add its fingerprint to `known_findings.yml` with a note (reported, not blocking, listed in FINDINGS.md).

## Add a feature's cases
New tab: add the page block to `app.yml` (the gate fails until you do), add its prefix hints to `impact.yml`. New rule: add a JS check in `audits.py` (`JS`, `AUDITS`, `SYNTH` with a good and a bad page) and a class in `classes.yml`. New number: extend `baseline.facts()`.

## How it learns
Every defect gets a class in `classes.yml`; the class owns an audit that then runs on every page, theme and width (`classes.py` suggests a class from a defect-log summary and lists stubs). Run history goes to `state/gate/history.jsonl` (risk-based ordering over it is not built yet). Nothing changes silently: proposals are file diffs.
