"""Two rules checked on the REAL data in data/ (polish pass, 24 Dec 2026, Chetan's rules):
1. People outside the India team (anyone but Nikita, Nitin, Chetan, Sumit, Aditi, Rushikesh, Abhishek) are never shown by name. Their sub-tasks under India
   stories count, and the assignee shows as 'Outside the India team' (the retrospective's wording). Reporters and comment authors follow the same rule.
   Free text written in Jira (titles, descriptions, comment bodies) is quoted as written, so the test blanks the names in those texts on its copy of the
   data first: every name that is still on the page then came from an assignee, reporter or author field.
2. With no saved choice the page opens on the sprint whose dates hold today (IST); between sprints the latest started one; never a sprint without dates."""
import json, pathlib, re, shutil, subprocess, sys, tempfile
import pytest
from conftest import ROOT
import mockserver

TEAM = {"Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek"}
FREE = {"t", "title", "epT", "desc"}      # fields holding text written in Jira, quoted as written


def raw(name):
    try: return json.loads((ROOT / "data" / f"{name}.json").read_text())
    except Exception: return {}


def outside_names():
    """First names of everyone outside the team who appears in an assignee, reporter or comment author field of the real data."""
    out = set()
    def add(v):
        if isinstance(v, str) and v.strip():
            f = v.strip().split()[0]
            if f not in TEAM and f.lower() not in {t.lower() for t in TEAM} and f not in ("Outside", "Unassigned", "Unknown"): out.add(f)
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("a", "rp", "epic_a"): add(v)
                walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    for n in ("map", "burndown", "backlog", "story_coverage"): walk(raw(n))
    return sorted(out)


NAMES = outside_names()
NAME_RE = re.compile(r"\b(" + "|".join(map(re.escape, NAMES)) + r")\b", re.I) if NAMES else None


def scrub(o, key=None):
    """Blanks the outside names in free text only (titles, descriptions, comment bodies); assignee fields stay as Jira wrote them."""
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if key in ("desc", "free"): out[k] = scrub(v, "free")
            elif k == "desc": out[k] = scrub(v, "desc")
            elif k == "cm": out[k] = [dict(c, t=NAME_RE.sub("someone", c.get("t") or "")) if isinstance(c, dict) else c for c in v] if isinstance(v, list) else v
            elif k in FREE and isinstance(v, str): out[k] = NAME_RE.sub("someone", v)
            else: out[k] = scrub(v, k)
        return out
    if isinstance(o, list): return [scrub(v, key) for v in o]
    if isinstance(o, str) and key in ("free", "desc"): return NAME_RE.sub("someone", o)
    return o


@pytest.fixture(scope="module")
def site():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); pristine = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pristine)
    if NAME_RE:
        for f in pristine.glob("*.json"):
            try: d = json.loads(f.read_text())
            except Exception: continue
            f.write_text(json.dumps(scrub(d, "free") if f.name == "backlog_notes.json" else scrub(d)))      # backlog reasons are free text too
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, pristine); m.reset(); yield m; m.srv.shutdown()


def open_page(browser, site, clock=None, saved=None):
    c = browser.new_context(viewport={"width": 1440, "height": 900})
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d');" + (f"localStorage.setItem('sprintdash.one','{saved}');" if saved else "localStorage.removeItem('sprintdash.one');"))
    pg = c.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    if clock: pg.clock.set_fixed_time(clock)
    pg.goto(site.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    return c, pg, errs


@pytest.mark.skipif(not NAMES, reason="no one outside the India team in the data")
def test_no_page_panel_or_drawer_says_outside_the_india_team(browser, site):      # 25 Dec 2026 (Chetan): the label is gone; owners of sub-tasks under an India story are shown by name
    c, pg, errs = open_page(browser, site); found = []
    def look(where):
        t = pg.evaluate("() => document.body.innerText")
        if "Outside the India team" in t: found.append(f"{where}: Outside the India team")
    # the data the page keeps in memory: every assignee, reporter and comment author field
    left = pg.evaluate("""() => { const out = [], seen = new WeakSet(); const walk = (o, p) => { if (!o || typeof o !== 'object' || seen.has(o)) return; seen.add(o);
        for (const [k, v] of Object.entries(o)) { if (['a', 'rp', 'epic_a'].includes(k) && typeof v === 'string') out.push(p + '.' + k + '=' + v); if (v && typeof v === 'object') walk(v, p + '.' + k); } };
        walk(D, 'map'); walk(BD, 'burndown'); try { walk(BK, 'backlog'); } catch (e) {} try { walk(COV, 'coverage'); } catch (e) {} return out; }""")
    bad = [x for x in left if x.split("=", 1)[1] == "Outside the India team"]
    assert not bad, bad[:10]
    sprints = pg.evaluate("SP.map(s => s.id).filter(id => /^S\\d+$/.test(id) && +id.slice(1) >= 22)")
    tabs = pg.evaluate("[...new Set([...document.querySelectorAll('[data-tab]')].map(x => x.dataset.tab))]")
    for sp in sprints:
        for tb in tabs:
            pg.evaluate("([sp, tb]) => { selOne = sp; selMap = [sp]; tab = tb; show(); }", [sp, tb]); pg.wait_for_timeout(60); look(f"{sp} {tb}")
        pg.evaluate("sp => { selOne = sp; pplWho = 'Everyone'; pplView = 'tree'; pplAll = true; tab = 'people'; show(); }", sp); pg.wait_for_timeout(60); look(f"{sp} Scrum, all levels open")
        pg.evaluate("sp => { selOne = sp; tab = 'bd'; bdView = 'person'; bdWho = 'Team'; show(); }", sp); pg.wait_for_timeout(60)
        n = pg.evaluate("() => BDV && document.querySelector('#dayd') ? BDV.slots : 0")      # a sprint with no one in it draws no chart
        for k in range(n):      # every day panel, every group ticked
            pg.evaluate("k => { bdFilt = { today: true, closed: true, open: true }; bdDay = null; pinK(k); }", k); pg.wait_for_timeout(20); look(f"{sp} Burndown day {k}")
    # every ticket panel of a ticket whose assignee, reporter or comment author is outside the team in the raw data
    keys = set()
    m = raw("map")
    for s in m.get("stories", []):
        if NAME_RE.search(str(s.get("a") or "")): keys.add(("s", s["key"]))
        for t in s.get("tasks", []):
            if NAME_RE.search(str(t.get("a") or "")): keys.add(("s", s["key"])); keys.add(("t", t["key"]))
    for e in m.get("epics", []):
        if NAME_RE.search(str(e.get("a") or "")): keys.add(("e", e["key"]))
    for k, i in (m.get("info") or {}).items():
        if NAME_RE.search(str(i.get("rp") or "")): keys.add(("t" if any(t["key"] == k for s in m.get("stories", []) for t in s.get("tasks", [])) else "s", k))
    for k, x in (m.get("extra") or {}).items():
        if any(NAME_RE.search(str(c.get("a") or "")) for c in x.get("cm", [])): keys.add(("t" if any(t["key"] == k for s in m.get("stories", []) for t in s.get("tasks", [])) else "s", k))
    shown = pg.evaluate("Object.keys(TK)")
    for kind, key in sorted(keys):
        if key not in shown: continue
        pg.evaluate("([k, key]) => { try { closeD(); } catch (e) {} openItem(k, key); }", [kind, key]); pg.wait_for_timeout(40); look(f"panel {key}")
    pg.evaluate("() => { try { closeD(); } catch (e) {} }")
    c.close()
    assert not errs, errs[:3]
    assert not found, sorted(set(found))[:20]


def _dates():
    bd = raw("burndown"); out = {}
    for k, v in bd.items():
        if isinstance(v, dict) and k.startswith("S"):
            a = v.get("start") or (v.get("win") or [None])[0]; z = v.get("end") or (v.get("win") or [None, None])[1]
            if a and z: out[k] = (a, z)
    return out


def _want(today, shown):
    d = {k: v for k, v in _dates().items() if k in shown}
    inn = [k for k, (a, z) in d.items() if a <= today <= z]; began = [k for k, (a, z) in d.items() if a <= today]
    key = lambda k: int(k[1:])
    return max(inn, key=key) if inn else max(began, key=key) if began else min(d, key=key)


@pytest.mark.parametrize("clock, today", [("2026-12-24T06:00:00Z", "2026-12-24"), ("2026-12-14T20:00:00Z", "2026-12-15"), ("2026-12-01T05:00:00Z", "2026-12-01"), ("2030-01-01T05:00:00Z", "2030-01-01")])
def test_default_sprint_is_the_running_one_never_one_without_dates(browser, site, clock, today):
    """A fake clock: today inside Sprint 26 (24 Dec), between Sprint 25 and 26 in IST (15 Dec, which is still 14 Dec in UTC), inside Sprint 25 (1 Dec), and long after the last dated sprint."""
    c, pg, errs = open_page(browser, site, clock=clock)
    got, shown = pg.evaluate("[selOne, SP.map(s => s.id)]")
    want = _want(today, shown); dated = _dates()
    c.close()
    assert not errs, errs[:3]
    assert got == want and got in dated, (clock, got, want)


def test_a_saved_choice_still_wins(browser, site):
    c, pg, errs = open_page(browser, site, clock="2026-12-24T06:00:00Z", saved="S24")
    got = pg.evaluate("selOne"); c.close()
    assert got == "S24" and not errs
