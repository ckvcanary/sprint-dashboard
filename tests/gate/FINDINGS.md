# Findings of the matrix audits on the build of 26 Dec 2026 (before the template changes of the same afternoon)
Listed in `known_findings.yml` (not blocking until `--strict`). Page / data / theme / width / element / problem.

| Audit | Page | Where | Problem |
|---|---|---|---|
| text_11px_phone | Burndown, per person | mock+real, light+dark, 320 and 390 px | chart text "PLAN" renders at 8.6 px (below 11 px) |
| text_11px_phone | Capacity | mock, light+dark, 320 and 390 px | chart name labels (e.g. "Abhishek") render at about 9.8 px |
| tap_target_44 | Burndown, per person | mock, 320 and 390 px | daily-grid check cell `.dgc.na.chk` is 20 to 27 x 34 px (below 44 px) |
| hover_only_interactive | Map | mock, light+dark, 1440 px | `.card.epic` reacts to hover but has no click action found by the audit (check whether the epic card is meant to be interactive) |
| role_height | Leave | real data, 320 px, light+dark | `#lvcal` grid: buttons in one group differ in height (44 px vs a different one) |
| text_11px_phone | Leave / others | real data, 320 and 390 px | small text below 11 px (see `known_findings.yml` notes) |

Real-data contexts 390 dark, 768, 1024, 1440 had not finished when this was written; the coordinator's full run completes the list. The old 768 px "How it works" sideways scroll (ACC-006) did not reproduce in the matrix.
Existing failures reported by `qa_gate/run_gate.py --no-run` before this work (not mine): CAP-017, PHN-007, OPT-002, ACC-006, plus the refresh status text test.

Added after the template change of the afternoon:
| role_height | Time logging and Story points (Filter open) | real data, 1440 px (and likely other widths) | Filter popover footer `.cvpf`: "Clear all" is 32 px high, "Done" is 40 px |
