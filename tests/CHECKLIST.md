# Dashboard checks: run these after every change, before every deploy

## Before EVERY deploy: `tests/predeploy.sh`
One command. It builds the page, runs the full suite on sample data, then the real-data checks, and ends with SAFE TO DEPLOY or DO NOT DEPLOY.

| Command | What it runs | Time |
|---|---|---|
| `tests/predeploy.sh` | build, full suite (about 900 tests), real-data checks | about 15 to 20 min |
| `tests/predeploy.sh --quick` | build, maths checks, real-data numbers | a few minutes |
| `tests/predeploy.sh --live` | the above plus read-only checks against Jira and the live Vercel site | add about 3 min |

Set `DASH_PASSWORD` to the team password to include the sign-in tests (without it they are skipped and the summary says so).

Real-data checks (`tests/test_predeploy_realdata.py`, run by the script with the current `data/` files):
| Check | What it protects |
|---|---|
| Every real sprint against the independent model (`tests/test_math_realdata.py`) | For Sprints 22 onwards and every person: Burndown table cells, every line of every math panel, the chart's two lines on every day, the Overall bars and the (i) Calculation rows, and the Capacity page, equal the independent model in `tests/mathmodel.py` |
| Scrum, Capacity and Burndown agree | For S24 onwards and every person: tasks listed, tasks closed and original estimate on Scrum equal an independent count from the raw data; Capacity and Burndown show the same estimate and capacity |
| Backlog totals | Every person's stories, open tasks and remaining hours equal an independent count; the people add up to Everyone |
| Ten times the data | Every page still draws in under 2 seconds with 10x the stories, without errors |
| Random clicks | 300 random actions (pages, sprints, people, views, drawers, Escape, (i) hovers) leave no errors, no stuck drawer or sheet, no sideways scroll |
| Desktop layout | 1024, 1280, 1440, 1920 px, light and dark, every page and Scrum view: no sideways scroll, nothing off screen, no overlapping cells, no (i) touching its label, no clipped text |
| Phone quality ("like a trading app") | 320, 360, 390, 430 px, light and dark: the same, plus every tap target at least 44 px (calendar days 44 px tall, 36 px wide), text at least 11 px, no card touching the screen edge |


Run `tests/run_checks.sh all` (or `math`, `guard`, `quick`). Every check below is an automated Playwright test. If one fails, do not deploy.

## Maths checks (`math`): the numbers must add up in every situation
Independent model in `tests/test_burndown_math.py`; the page is compared with it row by row.

| Check | What it protects |
|---|---|
| Plan and logging tables match the model | Original estimate, remaining estimate, time left, verdict, logged, over estimate, expected log, missing log, leave and flag for every person, in 8 situations |
| Totals row equals the sum of the people | No row is dropped or counted twice |
| Identities | Original estimate = hours burned + remaining; logged = burned + over; used + left = capacity |
| Capacity bars and the "How this is worked out" box | Used + left = capacity; every line of the working-out is itself correct; the remaining-estimate bar is amber when it fits and red when it does not |
| Chart lines | The blue line never goes up; its end equals the team remaining estimate; the ideal pace is straight from the total down to 0; one dot only |
| Hover card numbers | Ideal pace, remaining estimate, ahead or behind and ticket counts for any day |
| Verdict wording | "Not achievable, short by X h" and "Achievable, room of X h" use the same difference as the tables |
| Overtime | A developer who logs 30 h on 18 h of work shows 12 h over, 0 h left, and does not hide anyone else's open work |
| Leave | Leave lowers capacity, expected log by now and time left only; original and remaining estimates never change |
| Expected log by now | (working hours passed) minus (leave): 24 h minus 4 h = 20 h |
| Capacity page | Leave column and capacity after leave; over or under uses the capacity after leave |
| Leave page | Capacity table and the days on leave equal the data; the Burndown page gives the same numbers |
| Scenarios | Sprint over (Completed / Not completed), sprint not started (nothing used), leave in the future |

## Break-the-maths checks (`math`): hundreds of made-up sprints against an independent model
`tests/mathmodel.py` is written from the rules (CLAUDE.md), not from the page. `tests/test_math_fuzz.py` puts random sprints on the page (Sprint 23, 24, 25 and 26 shapes, 1 to 6 people with odd names, estimates, logs, leave in halves, clock times from before the sprint to after it, open tasks, corrupt leave entries) and compares everything the page prints. Run `FUZZ_N=3000 python3 -m pytest tests/test_math_fuzz.py` before a release; a failure prints the seed, `FUZZ_SEED=<n> FUZZ_N=1` replays it.

| Check | What it protects |
|---|---|
| Burndown tables | Capacity, original estimate, remaining estimate, time left, verdict (with the open-task rule), logged, over estimate, pace target, pace gap, leave and flag for every person; Everyone row equals the sum; Everyone is Not achievable when any person is short |
| Math panels | Each block's value equals the table cell; the days named as passed and left, and "N days of X h", are the model's; the leave block lists the leave that counts and the leave that does not, with the reason |
| Every printed sum adds up | Each line with an equals sign (panels, Overall list, (i) Calculation rows, the fixed examples in every (i) box) is evaluated from the numbers as printed with exact decimals; a number rounded on its own fails |
| Chart | Ideal pace and remaining estimate on every sprint day equal the model; no NaN, Infinity or undefined anywhere in the page, including SVG paths |
| Overall view | The three bars and their percentages, and every line of "How this is worked out" |
| Capacity page | Estimate, leave and capacity per person and for the team; the leave chips add up to the leave; the same leave gives the same capacity as Burndown |
| Corrupt leave data | Negative, zero, text, null, junk, bad dates, over 8 h a day, two entries for one day: ignored or capped the same way everywhere, never a crash |
| The checks are not empty | The fuzz must fail on a page that rounds each number on its own, and on a page that forgets leave; the arithmetic checker must tell a wrong sum from a right one |
| Math panels in use (`tests/test_math_panels.py`) | Row click opens and closes, hover tint and arrow, keyboard (Enter, Space, focus ring), open panels survive a redraw and a new pull, Leave number opens the leave block, odd names and markup stay text, a phone's Math pill has a 44 px touch area, grouped "Days on leave" rows, the Sprint success box layout |
| Backlog search (`tests/test_backlog_search.py`) | Words in any order and case across story and task fields; numbers match whole numbers ("26" is not 2026); "sprint 26" is one phrase; matches marked, text escaped; the box is never replaced while typing; a long list is searched quickly; a phone's box is full width, 16 px, 44 px tall |

## Guardrail checks (`guard`): layout, alignment, wording, safety
| Check | What it protects |
|---|---|
| Every (i) button | Same size (16 px), on the same line as its label, never alone on the next line, at 360, 390, 430, 768, 1024, 1280 and 1440 px |
| No sideways scroll | No page, table, chart or card scrolls sideways or runs off the screen, light and dark, phone to desktop |
| Table headers | One line, equal height, header text ends where the numbers end |
| Cards in a row | The three "what starts GitHub Actions" cards are equal size and spaced; stacked on a phone |
| Tooltips | Never cover their own button, never leave the screen; the status pop-up has two buttons (Statuses, Counted as closed) |
| Phone layout | Bottom navigation, labelled cards instead of tables, chart sized to the screen, 44 px touch targets, tap a day for its summary |
| Wording | Epics, user stories, sub-tasks (four kinds); no Task, Bug or New Feature in these texts; no paragraphs in (i) texts |
| Refresh card | One 75 s countdown, then "Finishing up", never a second count; words from the approved list only |
| Relay | A cron-job.org call within 30 minutes of 10:50 AM or 6:50 PM IST is a scheduled pull; a click is not |
| Refresh script | A pull started by either timer is recorded as scheduled; retries stand down once a pull worked |
| Big sprint | 300 stories and 1,800 sub-tasks still load quickly |
| Guided tour | Guide button, 14 steps that open the right pages, highlight the right part, keep the card on screen; Leave guide, Escape and Done return to the page, view and person; phone sheet with big buttons |
| Phone map | Epics / User stories choice, numbered flow (1, 1.1), laptop map unchanged |
| Tap the label | On a phone the field label (dotted underline) opens a sheet above the tab bar; no circle beside every label |
| Vulnerabilities | Hostile text from Jira, leave data and the browser store stays text; no javascript: links; no secrets in the page; relay refuses GET and foreign origins |
| Timers | Both timers at 10:50 AM and 6:50 PM IST; the relay input matches the workflow; warm-up and catch-up modes |
| Sign-in and session | Needs the team password |
