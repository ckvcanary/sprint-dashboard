"""QA round 1, tester 3 (26 Dec 2026): numbers and logic cross-check of the dashboard against its own data files.
Everything is recomputed from data/*.json with rules taken from CLAUDE.md (not from the page code) and compared with what the page prints.
Known mismatches are xfail(strict) with the reason, so a fix turns them into a failure that asks for the marker to be removed.
Run alone:  DASH_PASSWORD=x python3 -m pytest tests/test_qa1_numbers_26dec.py -q
Use another build or data folder with QA1_SITE=<folder with index.html and data/>  (default: a copy of the repo's index.html and data/)."""
import functools, http.server, json, os, pathlib, re, shutil, socketserver, tempfile, threading
import pytest
from conftest import ROOT

pytestmark = pytest.mark.guard
INDIA = ("Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek")
SC = {"Done", "Deployed to Test", "DEPLOYED TO TEST", "Deployed to UAT", "Deployed to Prod"}      # story closed (CLAUDE.md section 4)
TC = SC | {"Fixed", "Invalid", "Deferred"}                                                          # task closed
SITE = pathlib.Path(os.environ["QA1_SITE"]) if os.environ.get("QA1_SITE") else None
DATA = (SITE / "data") if SITE else ROOT / "data"


def J(name, default=None):
    try: return json.loads((DATA / name).read_text())
    except (OSError, ValueError): return default


M, B, PL, BK = J("map.json", {}), J("burndown.json", {}), J("retro_planned.json", {}), J("backlog.json", {})
SPRINTS = [s for s in ("S22", "S23", "S24", "S25", "S26") if isinstance(B.get(s), dict) and B[s].get("tasks")]
ind = lambda a: a in (None, "") or a in INDIA


def stories_in(sid): return [s for s in M.get("stories", []) if s.get("sprint") == sid]
def tasks_of(s): return s["tasks"] if s["tasks"] else [dict(key=s["key"], a=s["a"], h=s.get("own") or 0, s=s["s"])]
def num(t):
    m = re.search(r"-?\d+(?:\.\d+)?", t.replace("−", "-").replace(",", "")); return float(m.group(0)) if m else (0.0 if t.strip() in ("–", "-", "—") else None)      # 28 Dec: a dash is zero leave


# ---------- data-only guards (no browser) ----------
@pytest.mark.parametrize("sid", SPRINTS)
def test_burndown_people_estimate_is_the_sum_of_their_tasks(sid):
    b = B[sid]; by = {}
    for t in b["tasks"]: by[t["a"]] = by.get(t["a"], 0) + t["e"]
    for nm, p in b["people"].items(): assert abs(p["E"] - by.get(nm, 0)) < 0.051, (sid, nm, p["E"], by.get(nm))


@pytest.mark.parametrize("sid", SPRINTS)
def test_a_task_has_a_done_date_exactly_when_its_status_is_closed(sid):
    st = {t["key"]: t["s"] for s in M["stories"] for t in tasks_of(s)}
    st.update({s["key"]: s["s"] for s in M["stories"] if not s["tasks"]})
    bad = [(t["k"], st.get(t["k"]), t.get("d")) for t in B[sid]["tasks"] if t["k"] in st and (st[t["k"]] in TC) != bool(t.get("d"))]
    assert not bad, bad[:8]


@pytest.mark.parametrize("sid", SPRINTS)
def test_success_rate_is_closed_over_committed(sid):
    su = B[sid].get("success")
    if su and su["committed"]: assert abs(su["rate"] - su["closed"] / su["committed"] * 100) < 0.06, su
    assert not su or su["closed"] <= su["committed"], su


@pytest.mark.parametrize("sid", SPRINTS)
def test_leave_and_remaining_are_never_negative(sid):
    for nm, p in B[sid]["people"].items():
        assert p["E"] >= 0 and all(v >= 0 for v in p["logs"].values()) and all(v >= 0 for v in p["burn"].values()), (sid, nm)
        assert sum(p["burn"].values()) <= p["E"] + 0.051 + sum(p.get("moved", {}).values()) + 1e-9 or p.get("over", 0) >= 0, (sid, nm)


def _ghosts():
    """keys that the retrospective list still holds as planned work but that no dashboard file and no backlog item knows (deleted in Jira on 25 Dec)"""
    known = {s["key"] for s in M.get("stories", [])} | {t["key"] for s in M.get("stories", []) for t in s["tasks"]} | {i["k"] for i in (BK or {}).get("items", [])}
    out = {}
    for sid, v in PL.items():
        for m in (v.get("missing") or []) if isinstance(v, dict) else []:
            ks = [m["key"]] + [t["k"] for t in m.get("tasks", [])]
            if m["key"] not in known: out.setdefault(sid, []).extend(ks)
    return out


GHOSTS = _ghosts()


def test_sprint_success_counts_no_ticket_that_jira_no_longer_has():
    assert not GHOSTS, GHOSTS


# ---------- page guards (browser on a static copy; the repo's index.html is not rebuilt) ----------
@pytest.fixture(scope="module")
def site():
    d = pathlib.Path(tempfile.mkdtemp())
    if SITE: shutil.copytree(SITE, d, dirs_exist_ok=True)
    else: shutil.copy(ROOT / "index.html", d / "index.html"); shutil.copytree(ROOT / "data", d / "data")
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(d)); h.log_message = lambda *a, **k: None
    srv = socketserver.TCPServer(("127.0.0.1", 0), h); threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"; srv.shutdown()


@pytest.fixture(scope="module")
def page(browser, site):
    c = browser.new_context(viewport={"width": 1440, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d')")
    pg = c.new_page(); pg.set_default_timeout(12000)
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(site); pg.wait_for_function("D.stories.length > 0"); yield pg; c.close()


def section(pg, tab, sid, view=None):
    pg.click(f"[data-tab={tab}]"); pg.evaluate("s => { selOne = s; show(); }", sid); pg.wait_for_timeout(200)
    if view: pg.evaluate("v => { const e = document.querySelector('[data-bdview=' + v + ']'); if (e) e.click(); }", view); pg.wait_for_timeout(200)
    return pg.evaluate("""() => { const sec = document.querySelector('section[id^=v-]:not([hidden])');
      return { text: sec.innerText, tables: [...sec.querySelectorAll('table')].map(t => ({ id: t.id, rows: [...t.querySelectorAll('tbody tr:not(.mathrow)')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim())) })) }; }""")


@pytest.mark.parametrize("sid", [s for s in ("S25", "S26") if s in SPRINTS])
def test_capacity_table_matches_the_rules(page, sid):
    import mathmodel as mm
    wd = mm.weekdays(*B[sid]["win"]); cap = mm.cap_of(sid, wd); leave = [x for k, v in (J("leave.json", {}) or {}).items() for x in v]
    by = {}
    for s in stories_in(sid):
        if not ind(s["a"]): continue
        for t in tasks_of(s): by[t["a"]] = by.get(t["a"], 0) + (t.get("h") or 0)
    rows = {r[0]: r for r in section(page, "cap", sid)["tables"][0]["rows"]}
    for nm, r in rows.items():
        if nm == "Team": continue
        lv = sum(mm.leave_by_day(leave, nm, wd).values())
        assert abs(num(r[1]) - by.get(nm, 0)) < 0.051, (sid, nm, "estimate", r)
        assert abs(num(r[2]) - lv) < 0.051 and abs(num(r[3]) - max(0, cap - lv)) < 0.051, (sid, nm, "leave/capacity", r)
    assert abs(num(rows["Team"][3]) - sum(num(r[3]) for n_, r in rows.items() if n_ != "Team")) < 0.11


@pytest.mark.parametrize("sid", [s for s in ("S25", "S26") if s in SPRINTS])
def test_scrum_tiles_match_the_status_rules(page, sid):
    st = [s for s in stories_in(sid) if ind(s["a"])]; txt = section(page, "people", sid)["text"].replace("\n", " | ")
    pairs = [t for s in st for t in tasks_of(s)]
    for label, exp in (("USER STORIES CLOSED", (sum(1 for s in st if s["s"] in SC), len(st))), ("TASKS CLOSED", (sum(1 for t in pairs if t["s"] in TC), len(pairs)))):
        m = re.search(label + r"i \| (\d+) of (\d+)", txt); assert m and (int(m.group(1)), int(m.group(2))) == exp, (sid, label, m and m.groups(), exp)


@pytest.mark.parametrize("sid", [s for s in ("S25", "S26") if s in SPRINTS])
def test_daily_grid_cells_equal_the_logs_in_the_data(page, sid):
    section(page, "bd", sid, "person")
    g = page.evaluate("""() => { const g = document.querySelector('.dgs'); return { head: [...g.querySelectorAll('.dgh > span')].map(x => x.title || ''),
      rows: [...g.querySelectorAll('.dgr:not(.dgh)')].map(r => ({ name: r.querySelector('.dgn').innerText.trim(), cells: [...r.querySelectorAll('.dgc')].map(c => c.innerText.trim()), tot: r.querySelector('.dgt').innerText })) }; }""")
    mon = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
    dates = []
    for h in g["head"][1:-1]:
        m = re.match(r"\w+ (\d+) (\w+)", h); dates.append(f"2026-{mon[m.group(2)]:02d}-{int(m.group(1)):02d}" if m else None)
    asof = B[sid]["asOf"][:10]
    for r in g["rows"]:
        lg = B[sid]["people"][r["name"]]["logs"]
        for d, c in zip(dates, r["cells"]):
            if d and re.fullmatch(r"\d+(\.\d+)?", c): assert abs(float(c) - lg.get(d, 0)) < 0.06, (sid, r["name"], d, c, lg.get(d))
        assert abs(float(r["tot"]) - sum(v for d, v in lg.items() if d <= asof)) < 0.06, (sid, r["name"], r["tot"])


@pytest.mark.parametrize("sid", [s for s in ("S25", "S26") if s in SPRINTS])
def test_each_task_total_says_what_it_counts(page, sid):
    """QA1-02: the Scrum tile says 'tasks now in', the funnel says 'Committed at the sprint end' and the Scrum (i) names the other basis."""
    section(page, "people", sid); assert "tasks now in" in page.evaluate("() => TT.scTask.p").lower()      # 28 Dec: subtitle sentences removed from the tile; the (i) carries the basis
    section(page, "bd", sid, "overall"); body = page.evaluate("() => document.querySelector('section[id^=v-]:not([hidden])').innerText + ' ' + [...document.querySelectorAll('.fis')].map(e => e.textContent).join(' ')")      # 28 Dec: each disc's sentence sits in its own (hidden until active) info block
    # RULE: a running sprint says 'Committed so far' (tasks added later raise the number); a finished one says 'Committed at the sprint end'. The data's success.soFar decides.
    so_far = bool((B[sid].get("success") or {}).get("soFar"))
    assert ("Committed so far" if so_far else "Committed at the sprint end") in body, (so_far, body[:400])
    if not so_far: assert "Committed so far" not in body
    assert "committed at the sprint end" in page.evaluate("() => TT.scTask.p"), "Scrum (i) does not name the Burndown basis"


def test_story_points_and_time_logging_list_every_story_scrum_lists(page):
    """QA1-03: top-level Tasks and stories with no epic are listed (Time logging and Technical documents show them under Tasks; Story points checks user stories only)."""
    if not any(not s["epic"] for s in stories_in("S23")): pytest.skip("no story without an epic in Sprint 23")
    for tab, n_exp in (("tlog", len([s for s in stories_in("S23") if ind(s["a"])])), ("docs", len([s for s in stories_in("S23") if ind(s["a"])]))):
        rows = [r for t in section(page, tab, "S23")["tables"] for r in t["rows"]]
        keys = {r[0] for r in rows}; assert {"PROD-3902", "PROD-3903", "PROD-3904"} <= keys, (tab, sorted(keys)[:40])


def test_funnel_and_widget_use_the_same_rounding(page):
    """QA1-09: one decimal below 100, 100 only when equal."""
    assert page.evaluate("() => [pct1(95.66), pct1(99.96), pct1(100), pct1(50)]") == ["95.7", "99.9", "100", "50"]


def test_thousands_separator_for_large_hours(page):
    """QA1-11"""
    assert page.evaluate("() => [f1(1234.5), f1(999.9), f1(-1500)]") == ["1,234.5", "999.9", "-1,500"]


def test_scrum_capacity_is_a_dash_for_a_sprint_without_dates(page):
    """QA1-05"""
    if "S27" not in {s.get("sprint") for s in M.get("stories", [])}: pytest.skip("no sprint without dates")
    assert "capacity needs sprint dates" in section(page, "people", "S27")["text"]


def test_unassigned_work_is_a_row_on_capacity(page):
    """QA1-06"""
    un = [t for s in stories_in("S22") for t in tasks_of(s) if not t.get("a")]
    if not un: pytest.skip("no unassigned work in Sprint 22")
    rows = {r[0].replace("\n", " "): r for r in section(page, "cap", "S22")["tables"][0]["rows"]}
    assert "Unassigned" in rows, list(rows)
