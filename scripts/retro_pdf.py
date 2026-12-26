#!/usr/bin/env python3
"""Builds a sprint retrospective PDF from the dashboard's own data files (data/*.json), with no Jira call.

  python3 scripts/retro_pdf.py --sprint S25 --by Chetan          writes data/retrospectives/Sprint25_Retrospective_<yyyymmdd_hhmm>.pdf and updates index.json
  python3 scripts/retro_pdf.py --sprint S25 --html-only out.html  writes the HTML only (used by the tests)
  python3 scripts/retro_pdf.py --delete Sprint25_Retrospective_20261223.pdf --by Chetan   removes a generated file and its index line

Started by .github/workflows/retro.yml (page button -> api/retro-generate.js -> workflow_dispatch). The HTML is printed to A4 landscape with headless Chromium (playwright).
The closing rules are the status vocabulary of CLAUDE.md section 4 (tests/test_retro_pdf.py checks the lists against scripts/refresh.py).
Layout checks run on the rendered pages (text that does not fit, text over text, anything touching the footer); problems are printed and the script exits 1.
"""
import argparse, base64, datetime as dt, html, json, math, os, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STORY_CLOSED = ["Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"]
TASK_CLOSED = ["Done", "Fixed", "Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Invalid", "Deferred"]
EPIC_CLOSED = ["Done"]
OPEN_EPIC = ["Backlog", "In Progress", "In Testing", "In Documentation"]
OPEN_STORY = ["Backlog", "Research", "Spec_Completed", "Accepted by Developer", "Ready for Development", "In Progress", "Code_Review", "In Testing", "Technical Review", "In Documentation", "On-Hold"]
OPEN_TASK = OPEN_STORY + ["New", "Triaged", "ACTIVE", "Reopened"]
TEAM = ["Nikita", "Sumit", "Aditi", "Abhishek", "Rushikesh"]
DH = 8
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

NAVY, BLUE, CYAN, PALE, PALE2, SLATE, AMBER = "#051C2C", "#2251FF", "#00A9F4", "#E8F0FC", "#F3F7FE", "#6F7F94", "#D98E04"


# ------------------------------------------------------------------ small helpers
RAW_STATUS = {"Code_Review": "Code review", "Spec_Completed": "Spec completed"}
PLACEHOLDER = re.compile(r"Reason to be added[^.]*\.?|\b(?:TBD|TODO|lorem ipsum)\b", re.I)


def clean(s):
    """Text from Jira, safe for the page: no em dash and no three-dot ellipsis (house rules)."""
    s = "" if s is None else str(s)
    s = re.sub(r"\bonboarding\b", "Onboarding", s.replace("—", " - ").replace("…", "."))      # "Onboarding" always has a capital O (Chetan, 11 Dec 2026)
    s = re.sub(r"\.{3,}", ".", s)
    for raw, nice in RAW_STATUS.items(): s = re.sub(r"(?<![\w-])" + raw + r"(?![\w-])", nice, s)      # a raw Jira status never reaches the page (Code_Review is printed Code review)
    if PLACEHOLDER.search(s): s = PLACEHOLDER.sub("Reason not recorded.", s)      # a placeholder is never printed (27 Dec 2026)
    return s


NOBREAK = re.compile(r"(?<![\w-])([A-Za-z]{1,3}-\d{1,3})(?![\w-])")      # I-9, W-4: never broken at the hyphen
E = lambda s: NOBREAK.sub(r'<span class="nb">\1</span>', html.escape(clean(s), quote=True))
f1 = lambda x: (("%.1f" % x).rstrip("0").rstrip(".") if abs(x - round(x)) > 1e-9 else str(int(round(x))))
pct = lambda a, b: (a / b * 100.0) if b else 0.0


def dparse(s): return dt.date.fromisoformat(s)
def dshort(d): return f"{d.day} {MONTHS[d.month - 1]}"
def dlong(d): return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def ist(iso):
    t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return t.astimezone(IST)


def weekdays(a, b):
    out, d = [], dparse(a)
    while d <= dparse(b):
        if d.weekday() < 5: out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def load_json(name, default, base=None):
    try: return json.loads(((pathlib.Path(base) if base else DATA) / name).read_text())
    except Exception: return default


def load_data(root=None, india_team=True):
    """Every data file the report reads. india_team=False keeps everyone (only the tests use it, to compare with the older delivered decks)."""
    j = lambda n, d: load_json(n, d, root)
    D = {"map": j("map.json", {}), "bd": j("burndown.json", {}), "backlog": j("backlog.json", {"items": [], "sprints": {}}),
         "leave": j("leave.json", {}), "notes": j("backlog_notes.json", {}), "meta": j("meta.json", {}),
         "coverage": j("story_coverage.json", {}), "memory": j("board_memory.json", {}), "planned": j("retro_planned.json", {})}      # the last two are optional and not needed
    return india_only(D) if india_team else dict(D, gone=set())


# ------------------------------------------------------------------ only the India team counts (Chetan, 24 Dec 2026)
INDIA = ("Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek")
OUTSIDE = "Outside the India team"      # shown as the owner of an epic or user story that stays for its India work but belongs to someone else


def india(a):
    """True for an India team member and for unassigned work (it stays); False for anyone else (Edgar, Robert, any U.S. person)."""
    return a in (None, "") or a in INDIA


def india_only(D):
    """Keeps the India team's work in every file, once, so every page and number follows (Chetan, 24 Dec 2026).
    A user story owned by the India team counts with all its sub-tasks, whoever did them; under a story owned by someone else only India sub-tasks stay; a user story whose tasks all belong to others leaves with them;
    an epic owned by someone else leaves when no India user story is left under it. Unassigned work stays. People outside the team leave the hours pages."""
    L = lambda x: x if isinstance(x, list) else []
    Dc = lambda x: x if isinstance(x, dict) else {}
    M, B, BK, MEM, COV, PL = Dc(D["map"]), Dc(D["bd"]), Dc(D["backlog"]), Dc(D["memory"]), Dc(D["coverage"]), Dc(D["planned"])
    gone, kids, owner = set(), {}, {}      # gone: every key that leaves; kids: story -> its sub-task assignees; owner: story or epic -> its assignee
    for s in L(M.get("stories")):
        if not isinstance(s, dict): continue
        owner[s.get("key")] = s.get("a")
        for t in L(s.get("tasks")):
            if isinstance(t, dict): kids.setdefault(s.get("key"), {})[t.get("key")] = t.get("a")
    for r in L(MEM.get("rows")):
        if not isinstance(r, dict): continue
        if r.get("sub") and r.get("p"): kids.setdefault(r["p"], {}).setdefault(r.get("k"), r.get("a"))
        else: owner.setdefault(r.get("k"), r.get("a"))
    for i in L(BK.get("items")):
        if not isinstance(i, dict): continue
        owner.setdefault(i.get("k"), i.get("a"))
        for t in L(i.get("tasks")):
            if isinstance(t, dict): kids.setdefault(i.get("k"), {}).setdefault(t.get("k"), t.get("a"))
    for sp in PL.values():
        for m in L(Dc(sp).get("missing")):
            if not isinstance(m, dict): continue
            owner.setdefault(m.get("key"), m.get("a"))
            for t in L(m.get("tasks")):
                if isinstance(t, dict): kids.setdefault(m.get("key"), {}).setdefault(t.get("k"), t.get("a"))
    for p, ks in kids.items():
        if india(owner.get(p)): continue      # a story owned by the India team counts with ALL its sub-tasks, also those done by Edgar or Robert (Chetan, 24 Dec 2026)
        for k, a in ks.items():
            if not india(a): gone.add(k)
        if ks and all(not india(a) for a in ks.values()): gone.add(p)      # a story owned by others keeps only India sub-tasks; with none it leaves
    for k, a in owner.items():
        if k not in kids and not india(a): gone.add(k)      # a story with no sub-tasks is one task of its owner (epics are settled below)
    epic_of = {}
    for s in L(M.get("stories")):
        if isinstance(s, dict) and s.get("key") not in gone: epic_of.setdefault(s.get("epic"), []).append(s.get("key"))
    for r in L(MEM.get("rows")):
        if isinstance(r, dict) and r.get("ty") == "Story" and r.get("k") not in gone: epic_of.setdefault(r.get("ep"), []).append(r.get("k"))
    for i in L(BK.get("items")):
        if isinstance(i, dict) and i.get("k") not in gone: epic_of.setdefault(i.get("ep"), []).append(i.get("k"))
    epics = {e.get("key"): e.get("a") for e in L(M.get("epics")) if isinstance(e, dict)}
    epics.update({r.get("k"): r.get("a") for r in L(MEM.get("rows")) if isinstance(r, dict) and r.get("ty") == "Epic"})
    for k, a in epics.items():
        gone.discard(k)
        if not india(a) and not epic_of.get(k): gone.add(k)
    keep = lambda k: k not in gone
    if M:
        M["epics"] = [e for e in L(M.get("epics")) if isinstance(e, dict) and keep(e.get("key"))]
        M["stories"] = [dict(s, tasks=[t for t in L(s.get("tasks")) if isinstance(t, dict) and keep(t.get("key"))]) for s in L(M.get("stories")) if isinstance(s, dict) and keep(s.get("key"))]
    for k, v in B.items():
        if not isinstance(v, dict): continue
        for part in ("tasks", "stories", "epics"):
            if part in v: v[part] = [x for x in L(v[part]) if isinstance(x, dict) and keep(x.get("k"))]      # sub-tasks of an India story stay whoever did them
        if "lateLogs" in v: v["lateLogs"] = [x for x in L(v["lateLogs"]) if isinstance(x, dict) and india(x.get("a")) and keep(x.get("k"))]
        if isinstance(v.get("people"), dict): v["people"] = {p: x for p, x in v["people"].items() if p in INDIA}
    if BK: BK["items"] = [dict(i, tasks=[t for t in L(i.get("tasks")) if isinstance(t, dict) and keep(t.get("k"))]) for i in L(BK.get("items")) if isinstance(i, dict) and keep(i.get("k"))]
    if MEM: MEM["rows"] = [r for r in L(MEM.get("rows")) if isinstance(r, dict) and keep(r.get("k"))]
    for sp in Dc(COV.get("sprints")).values():
        if isinstance(sp, dict) and "stories" in sp: sp["stories"] = [x for x in L(sp["stories"]) if isinstance(x, dict) and keep(x.get("k"))]
    for sp in PL.values():
        if isinstance(sp, dict) and "missing" in sp:
            sp["missing"] = [dict(m, tasks=[t for t in L(m.get("tasks")) if isinstance(t, dict) and keep(t.get("k"))]) for m in L(sp["missing"]) if isinstance(m, dict) and keep(m.get("key"))]
    # an epic or user story kept for its India work but owned by someone else never shows that person's name
    mask = lambda x, f="a": x.__setitem__(f, OUTSIDE) if isinstance(x, dict) and not india(x.get(f)) else None
    for x in L(M.get("epics")) + L(M.get("stories")) + L(BK.get("items")) + L(MEM.get("rows")): mask(x)
    # a sub-task done outside the India team under an India story counts, but its assignee is never named either (the page's teamOnly does the same, 24 Dec 2026)
    for x in [t for s in L(M.get("stories")) if isinstance(s, dict) for t in L(s.get("tasks"))] + [t for i in L(BK.get("items")) if isinstance(i, dict) for t in L(i.get("tasks"))]: mask(x)
    for sp in Dc(COV.get("sprints")).values():
        for x in L(Dc(sp).get("stories")): mask(x)
    for v in B.values():
        for x in (L(v.get("stories")) + L(v.get("epics")) + L(v.get("tasks"))) if isinstance(v, dict) else []: mask(x)
    for sp in PL.values():
        for m in L(Dc(sp).get("missing")):
            mask(m); mask(m, "epic_a")
            for t in L(m.get("tasks") if isinstance(m, dict) else None): mask(t)
    D["gone"] = gone
    return D


# ------------------------------------------------------------------ the model: everything the pages say, worked out once
def sprint_state(D, n):
    return (D["backlog"].get("sprints") or {}).get(str(n), "")


def capacity_of(n, win):
    return len(weekdays(*win)) * DH if n >= 25 else 64      # Sprint 25 onwards: working days x 8 h (the first day is Sprint Planning and counts too in the window, as on the dashboard); older sprints 64 h


def leave_hours(D, win, person):
    days = set(weekdays(*win)); per = {}
    lv = D["leave"] or {}
    for lst in [v for k, v in lv.items() if k != "_all" and isinstance(v, list)] + [lv.get("_all") or []]:      # the Leave page's own list is read last and wins
        for x in lst:
            h = leave_ok(x)
            if h is not None and x["name"] == person and x["date"] in days: per[x["date"]] = min(DH, h)
    return sum(per.values())


def leave_ok(x):
    """The page's rule (lvOk in template.html): a name, a real date and a finite positive number of hours (a number or numeric text, never true or false). Returns the hours or None."""
    if not isinstance(x, dict) or not isinstance(x.get("name"), str) or not x["name"] or not isinstance(x.get("date"), str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["date"]): return None
    try: dparse(x["date"])
    except ValueError: return None
    h = x.get("hours")
    if isinstance(h, bool) or not isinstance(h, (int, float, str)) or (isinstance(h, str) and not h.strip()): return None
    try: h = float(h)
    except (TypeError, ValueError): return None
    return h if math.isfinite(h) and h > 0 else None


def num(x):
    if isinstance(x, bool): return 0.0
    try: x = float(x)
    except (TypeError, ValueError): return 0.0
    return x if math.isfinite(x) else 0.0


def task_is_closed(status, kind):
    return status in (STORY_CLOSED if kind == "Story" else TASK_CLOSED)


def model_now(D, sprint):
    if not re.fullmatch(r"S\d{1,3}", sprint or ""): raise SystemExit("Bad sprint: " + str(sprint))
    n = int(sprint[1:]); B = (D["bd"] or {}).get(sprint)
    if not B: raise SystemExit(f"No data for {sprint} in data/burndown.json")
    state = sprint_state(D, n)
    if state == "future": raise SystemExit(f"{sprint} has not started")
    so_far = state == "active"
    M = D["map"]; st_map = {s["key"]: s for s in M.get("stories", [])}; ep_map = {e["key"]: e for e in M.get("epics", [])}
    tk_map = {t["key"]: (t, s) for s in M.get("stories", []) for t in s.get("tasks", [])}
    left = [i for i in D["backlog"].get("items", []) if i.get("left") == n]
    bk = {i["k"]: i for i in left}
    skeys = [s["k"] for s in B.get("stories", [])] + [k for k in bk if k not in {s["k"] for s in B.get("stories", [])}]
    stories = {}
    for k in skeys:
        s, b = st_map.get(k), bk.get(k)
        if s: info = dict(key=k, title=s["title"], epic=s.get("epic"), a=s.get("a"), sp=s.get("sp"), s=s["s"], h=s.get("own") or 0)
        elif b: info = dict(key=k, title=b["t"], epic=b.get("ep"), a=b.get("a"), sp=b.get("sp"), s=b["s"], h=b.get("eo") or 0)
        else: continue
        info["moved"] = k in bk; info["now"] = (bk.get(k) or {}).get("now") or []; info["leftOn"] = (bk.get(k) or {}).get("leftOn"); stories[k] = info
    tasks = {}
    for t in B.get("tasks", []):
        k = t["k"]; kind = "Story" if t.get("ty") == "Story" else "Task"
        if k in tk_map: x, par = tk_map[k]; tasks[k] = dict(key=k, title=x["t"], a=x.get("a") or t.get("a"), s=x["s"], story=par["key"], h=x.get("h") or t.get("e") or 0, kind=kind, ty=x.get("ty") or t.get("ty"))
        elif k in st_map: x = st_map[k]; tasks[k] = dict(key=k, title=x["title"], a=x.get("a") or t.get("a"), s=x["s"], story=k, h=x.get("own") or t.get("e") or 0, kind="Story", ty="Story")
        else: continue
    for k, b in bk.items():      # open tasks that left the sprint with their story
        for t in b.get("tasks", []):
            if t["k"] not in tasks: tasks[t["k"]] = dict(key=t["k"], title=t["t"], a=t.get("a"), s=t["s"], story=k, h=t.get("h") or 0, kind="Task", ty="Sub-task", rem=t.get("r"))
        if not b.get("tasks") and k not in tasks: tasks[k] = dict(key=k, title=b["t"], a=b.get("a"), s=b["s"], story=k, h=b.get("eo") or 0, kind="Story", ty="Story", rem=b.get("rem"))
    for k, s in stories.items():      # a user story with no sub-tasks counts as one task
        if not any(t["story"] == k for t in tasks.values()): tasks[k] = dict(key=k, title=s["title"], a=s["a"], s=s["s"], story=k, h=s["h"], kind="Story", ty="Story")
    for t in tasks.values():
        t["closed"] = task_is_closed(t["s"], t["kind"])
        if "rem" not in t or t["rem"] is None: t["rem"] = 0.0 if t["closed"] else float(t["h"] or 0)
        if t["story"] not in stories and t["story"] in st_map:      # a task whose story is not listed in the sprint block: add the story
            s = st_map[t["story"]]; stories[t["story"]] = dict(key=s["key"], title=s["title"], epic=s.get("epic"), a=s.get("a"), sp=s.get("sp"), s=s["s"], h=s.get("own") or 0, moved=False, now=[], leftOn=None)
    for k, s in stories.items():
        mine = [t for t in tasks.values() if t["story"] == k]; s["n"] = len(mine); s["c"] = sum(t["closed"] for t in mine); s["closed"] = s["s"] in STORY_CLOSED
    ekeys = []
    for s in stories.values():
        if s["epic"] and s["epic"] not in ekeys: ekeys.append(s["epic"])
    for e in B.get("epics", []):
        if e["k"] not in ekeys: ekeys.append(e["k"])
    epics = {}
    for k in ekeys:
        e = ep_map.get(k); bi = next((i for i in left if i.get("ep") == k), None)
        epics[k] = dict(key=k, title=(e or {}).get("title") or (bi or {}).get("epT") or k, a=(e or {}).get("a"), s=(e or {}).get("s") or "", closed=((e or {}).get("s") in EPIC_CLOSED))
    for k, e in epics.items():
        ss = [s for s in stories.values() if s["epic"] == k]; e["stories"] = [s["key"] for s in ss]; e["n"] = sum(s["n"] for s in ss); e["c"] = sum(s["c"] for s in ss); e["sp"] = sum(s["sp"] or 0 for s in ss)
    win = B.get("win") or [B["start"], B["end"]]; cap = capacity_of(n, win)
    people = []
    names = [p for p in TEAM] + [p for p in (B.get("people") or {}) if p not in TEAM and (B["people"][p].get("E") or sum((B["people"][p].get("logs") or {}).values()))]
    for p in names:
        v = (B.get("people") or {}).get(p) or {}
        # One source of truth with the Burndown page: people.logs already holds the hours on tickets that moved on (people.moved is only the page's note) and the logs after
        # the sprint's end (lateLogs with c true): time belongs to the ticket's sprint also after Jira closes it (Chetan, 23 Dec 2026). refresh.py writes only c true now;
        # an entry with c false can come only from an older data file and is printed as a note.
        cut = sum(num(x.get("h")) for x in (B.get("lateLogs") or []) if isinstance(x, dict) and x.get("a") == p and not x.get("c"))
        lg = sum(num(h) for h in (v.get("logs") or {}).values()); es = num(v.get("E"))
        if p in TEAM or es or lg: people.append(dict(name=p, cap=max(0.0, cap - leave_hours(D, win, p)), est=es, logged=lg, late=0.0, cut=cut, leave=leave_hours(D, win, p)))
    pull = ist((D["meta"] or {}).get("refreshedAt") or M.get("asOf") or "2026-01-01T00:00:00Z")
    nt = len(tasks); nc = sum(t["closed"] for t in tasks.values())
    for s in stories.values(): s["shown"] = s["s"]
    for e in epics.values(): e["shown"] = e["s"]
    lg = logged_now(D)
    for t in tasks.values():
        if not t["closed"] and t["key"] in lg: t["rem"] = max(0.0, float(t["h"] or 0) - lg[t["key"]])
    pl = (D.get("planned") or {}).get(sprint) or {}
    return dict(late_tasks=[], late_stories=[], planned=pl, bdtasks={t["k"]: (t.get("a"), num(t.get("e"))) for t in B.get("tasks", []) if isinstance(t, dict)}, n=n, sprint=sprint, so_far=so_far, state=state, stories=stories, epics=epics, tasks=tasks, people=people, cap=cap, win=win, start=B.get("start") or win[0], end=B.get("end"),
                pull=pull, committed=nt, closed=nc, open=nt - nc, rate=pct(nc, nt), notes=D["notes"] or {}, titles={**{k: v["title"] for k, v in st_map.items()}, **{k: v["title"] for k, v in ep_map.items()}, **{k: t["t"] for k, (t, _) in tk_map.items()}})


def logged_now(D):
    """Hours logged on each task to the Jira pull: map.json info (lg), else the backlog list (l). Remaining hours = original estimate minus these, never below 0."""
    out = {}
    for i in (D["backlog"] or {}).get("items", []) or []:
        for t in i.get("tasks", []) or []:
            if isinstance(t, dict) and t.get("l") is not None: out[t["k"]] = num(t["l"])
        if not i.get("tasks") and i.get("lg") is not None: out[i["k"]] = num(i["lg"])
    for k, v in ((D["map"] or {}).get("info") or {}).items():
        if isinstance(v, dict) and v.get("lg") is not None: out[k] = num(v["lg"])
    return out


# ------------------------------------------------------------------ the sprint as it was at its end (board_memory.json holds each ticket's change events)
def T(s): return dt.datetime.fromisoformat(s)
NORM = lambda x: "Deployed to Test" if str(x or "").upper() == "DEPLOYED TO TEST" else x


def status_at(r, t):
    ev = sorted([e for e in r["ev"] if e["kind"] == "status"], key=lambda e: e["at"]); st = NORM(ev[0]["from"]) if ev else NORM(r["s"])
    for e in ev:
        if T(e["at"]) <= t: st = NORM(e["to"])
    return st


def created_at(r):
    c = [T(e["at"]) for e in r["ev"] if e["kind"] == "entered" and e.get("to") == "at creation"]
    return c[0] if c else None


def member_at(r, sp, t):
    """In the sprint at time t. Jira writes no Sprint history for a ticket created straight into a sprint, so that entry counts whenever it happened (as the delivered retrospectives do)."""
    on = False
    for e in sorted([e for e in r["ev"] if e["kind"] in ("entered", "left") and e.get("sprint") == sp], key=lambda e: e["at"]):
        if T(e["at"]) <= t or e.get("to") == "at creation": on = e["kind"] == "entered"
    return on


def closed_after(r, t, ok):
    """The first time after t (the sprint end) that the ticket reached a closing status: (IST datetime, that status), or None (late delivery counts, Chetan, 24 Dec 2026)."""
    ev = sorted([e for e in (r or {}).get("ev", []) if e["kind"] == "status" and T(e["at"]) > t and NORM(e.get("to")) in ok], key=lambda e: e["at"])
    return (T(ev[0]["at"]).astimezone(IST), NORM(ev[0]["to"])) if ev else None


def left_on(r, sp):
    ev = [e for e in r["ev"] if e["kind"] == "left" and e.get("sprint") == sp]
    return max(ev, key=lambda e: e["at"])["at"][:10] if ev else None


def model(D, sprint):
    M = model_now(D, sprint); rows = {r["k"]: r for r in ((D.get("memory") or {}).get("rows") or []) if isinstance(r, dict) and "ev" in r}
    B = D["bd"][sprint]
    if M["so_far"] or not rows or not B.get("end"): M["basis"] = "now"; return M
    n = M["n"]; sp = sprint; t = dt.datetime.combine(dparse(B["end"]), dt.time(23, 59, 59), tzinfo=IST)
    pl = (D.get("planned") or {}).get(sprint) or {}; extra = [k for k in (pl.get("stories") or []) if k in rows]
    skeys = [k for k, r in rows.items() if r["ty"] == "Story" and (member_at(r, sp, t) or k in extra)]
    info, sprint_titles = D["map"].get("info") or {}, M["titles"]
    st_map = {s["key"]: s for s in D["map"].get("stories", [])}; ep_map = {e["key"]: e for e in D["map"].get("epics", [])}; bk = {i["k"]: i for i in D["backlog"].get("items", [])}
    kids = {}
    for k, r in rows.items():
        if r["sub"] and r.get("p"): kids.setdefault(r["p"], []).append(k)
    stories, tasks = {}, {}
    for k in skeys:
        r = rows[k]; s0 = st_map.get(k) or {}; b0 = bk.get(k) or {}
        stories[k] = dict(key=k, title=M["titles"].get(k) or r["t"], epic=r.get("ep"), a=r.get("a"), sp=s0.get("sp", b0.get("sp")), s=NORM(r["s"]), h=r.get("oe") or 0, moved=sp not in [f"S{x}" for x in r.get("sn", [])],
                          now=[f"S{x}" for x in r.get("sn", []) if f"S{x}" != sp], leftOn=left_on(r, sp))
        for c in sorted(kids.get(k, [])): tasks[c] = dict(key=c, title=M["titles"].get(c) or rows[c]["t"], a=rows[c].get("a"), story=k, h=rows[c].get("oe") or 0, kind="Task", ty=rows[c]["ty"])
        if not kids.get(k) and b0.get("tasks"):      # the story left every sprint, so the board memory holds no history for its tasks: the backlog list has them, at their status now
            for t0 in b0["tasks"]: tasks[t0["k"]] = dict(key=t0["k"], title=t0["t"], a=t0.get("a"), story=k, h=t0.get("h") or 0, kind="Task", ty="Sub-task", now=NORM(t0["s"]))
        elif not kids.get(k): tasks[k] = dict(key=k, title=M["titles"].get(k) or r["t"], a=r.get("a"), story=k, h=r.get("oe") or 0, kind="Story", ty="Story")
    for m in pl.get("missing") or []:      # stories no dashboard data holds any more
        if m["key"] in stories: continue
        stories[m["key"]] = dict(key=m["key"], title=m["title"], epic=m.get("epic"), a=m.get("a"), sp=m.get("sp"), s=m["s"], h=0, moved=True, now=[], leftOn=None)
        for t0 in m.get("tasks", []): tasks[t0["k"]] = dict(key=t0["k"], title=t0["t"], a=t0.get("a"), story=m["key"], h=t0.get("h") or 0, kind="Task", ty="Sub-task", now=NORM(t0["s"]))
    # Membership is the sprint at its end. Delivered counts work closed by the latest Jira pull, also after the sprint ended (Chetan, 24 Dec 2026):
    # a ticket is closed when it was at a closing status at the end, reached one at any time after the end, or is at one now. Open work shows its status now.
    now_of = {tk["key"]: NORM(tk.get("s")) for s0 in D["map"].get("stories", []) for tk in s0.get("tasks", [])}
    now_of.update({s0["key"]: NORM(s0.get("s")) for s0 in D["map"].get("stories", [])})
    for k, x in tasks.items():
        ok = STORY_CLOSED if x["kind"] == "Story" else TASK_CLOSED
        r = rows.get(k) or {"ev": [], "s": x.get("now"), "ty": x["ty"]}; c = created_at(r); st = "Backlog" if c and c > t else (x["now"] if "now" in x else status_at(r, t))      # a ticket created after the end had not started
        lb = ((info.get(k) or {}).get("lb")) or []; doc = any(re.sub(r"[\s_-]", "", str(l)).lower() == "documentationtask" for l in lb)
        if k in (pl.get("closed_at_end") or []): st = "Done"
        st = (pl.get("status_at_end") or {}).get(k, st)      # the full Jira history, where the board memory starts after the end
        now = x["now"] if "now" in x else (now_of.get(k) or NORM(r.get("s")) or st)
        x["end"] = st; x["closed_end"] = st in ok or (x["kind"] == "Task" and doc and st == "Done")
        after = None if x["closed_end"] else closed_after(r, t, ok)
        x["closed"] = x["closed_end"] or after is not None or now in ok
        x["late"] = x["closed"] and not x["closed_end"]; x["closedOn"] = after[0] if after else None
        x["s"] = st if x["closed_end"] else now if (now in ok or not after) else after[1]      # closed: the status it reached; open: its status now
        x["rem"] = 0.0 if x["closed"] else float(x["h"] or 0)
    for k, s in stories.items():
        mine = [x for x in tasks.values() if x["story"] == k]; s["n"] = len(mine); s["c"] = sum(x["closed"] for x in mine); s["allclosed"] = s["c"] == s["n"]
        s["end"] = (pl.get("status_at_end") or {}).get(k) or (status_at(rows[k], t) if k in rows else s["s"])
        after = closed_after(rows.get(k), t, STORY_CLOSED) if s["end"] not in STORY_CLOSED else None
        s["closed"] = s["end"] in STORY_CLOSED or after is not None or s["s"] in STORY_CLOSED      # delivered: at Done or a Deployed status at the end, or reached one by the latest Jira pull
        s["late"] = s["closed"] and s["end"] not in STORY_CLOSED; s["closedOn"] = after[0] if after else None; s["reached"] = after[1] if after else None
    ekeys = []
    for s in stories.values():
        if s["epic"] and s["epic"] not in ekeys: ekeys.append(s["epic"])
    epics = {}
    for k in ekeys:
        r = rows.get(k) or {}; e = ep_map.get(k) or {}
        ov = next((m for m in (pl.get("missing") or []) if m.get("epic") == k), {})
        epics[k] = dict(key=k, title=e.get("title") or M["titles"].get(k) or ov.get("epic_title") or r.get("t") or k, a=e.get("a") or r.get("a") or ov.get("epic_a"), s=e.get("s") or NORM(r.get("s")) or ov.get("epic_s") or "", closed=(e.get("s") or NORM(r.get("s")) or ov.get("epic_s")) in EPIC_CLOSED)
        ss = [x for x in stories.values() if x["epic"] == k]; epics[k].update(stories=[x["key"] for x in ss], n=sum(x["n"] for x in ss), c=sum(x["c"] for x in ss), sp=sum(x["sp"] or 0 for x in ss))
    for s in stories.values(): s["shown"] = (s["end"] if s["end"] in STORY_CLOSED else s["s"] if s["s"] in STORY_CLOSED else s["reached"]) if s["closed"] else s["s"]      # delivered: the status it reached; not delivered: its status now
    for k, e in epics.items():
        now = e["s"]
        if k in rows or k in (pl.get("status_at_end") or {}): e["s"] = (pl.get("status_at_end") or {}).get(k) or NORM(status_at(rows[k], t)) or e["s"]
        e["closed"] = e["s"] in EPIC_CLOSED or now in EPIC_CLOSED or closed_after(rows.get(k), t, EPIC_CLOSED) is not None
        e["shown"] = "Done" if e["closed"] else now
    lg = logged_now(D)
    for x in tasks.values():
        if not x["closed"] and x["key"] in lg: x["rem"] = max(0.0, float(x["h"] or 0) - lg[x["key"]])
    nt = len(tasks); nc = sum(x["closed"] for x in tasks.values())
    M.update(stories=stories, epics=epics, tasks=tasks, committed=nt, closed=nc, open=nt - nc, rate=pct(nc, nt), basis="end", cut=t,
             late_tasks=sorted(k for k, x in tasks.items() if x["late"]), late_stories=sorted(k for k, s in stories.items() if s["late"]),
             titles={**M["titles"], **{k: v["title"] for k, v in stories.items()}, **{k: v["title"] for k, v in epics.items()}, **{k: v["title"] for k, v in tasks.items()}})
    return M


def success_of(D, sprint):
    """Sprint success, worked out ONCE (24 Dec 2026, F01): the retrospective's model is the reference, and refresh.py writes this into burndown.json for the dashboard.
    committed = membership at the sprint end (planned tasks count even after they moved out), closed = closed by the latest Jira pull (late delivery counts),
    India team with the story-owner rule (load_data). A running sprint is marked soFar: its rate is a count so far, never a final result. None when it cannot be worked out."""
    try: M = model(D, sprint)
    except (SystemExit, KeyError, TypeError, ValueError): return None
    nt, nc = int(M["committed"]), int(M["closed"])
    return {"committed": nt, "closed": nc, "late": len(M.get("late_tasks") or []), "rate": round(nc / nt * 100, 1) if nt else None, "soFar": bool(M["so_far"]), "basis": M.get("basis") or "now"}


def success_all(root=None):
    """{sprint id: success_of(...)} for every sprint in burndown.json that has dates (refresh.py writes it after every pull)."""
    D = load_data(root)
    out = {}
    for sp, v in (D["bd"] or {}).items():
        if not (isinstance(v, dict) and re.fullmatch(r"S\d{1,3}", sp) and (v.get("win") or (v.get("start") and v.get("end")))): continue
        s = success_of(D, sp)
        if s is not None: out[sp] = s
    return out


def label_keys(text, M):
    """Every PROD key in running text is written with its label: PROD-3981 (Care Advantage). 'Care Advantage (PROD-3981)' is turned round; a bare key gets its title from the data."""
    text = clean(text)
    text = re.sub(r"((?:[A-Z][\w&/-]*)(?: [A-Z][\w&/-]*)*) \((PROD-\d+)\)", r"\2 (\1)", text)
    return re.sub(r"(PROD-\d+)(?!\d)(?! \()", lambda m: f"{m.group(1)} ({M['titles'].get(m.group(1), 'Jira ticket')})", text)


plural = lambda n, one, many=None: f"{n} " + (one if n == 1 else (many or one + "s"))
hr = lambda x: "hour" if x == 1 else "hours"


def where_now(s):
    """Where a user story that was not delivered is now: the sprint it sits in, the backlog, or the closing status it reached since."""
    if s["s"] in STORY_CLOSED and not s.get("now"): return s["s"] + " since"
    return ", ".join(sprint_name(x) for x in s["now"]) if s.get("now") else "Backlog"


def sprint_name(x): return "Sprint " + str(x)[1:] if re.fullmatch(r"S\d+", str(x)) else str(x)


def reason(M, s):
    r = (M["notes"].get(s["key"]) or {}).get(M["sprint"]) or ((M.get("planned") or {}).get("reasons") or {}).get(s["key"])      # Chetan's reason (dashboard Backlog notes, then the retrospective's own list) before any worked-out one
    if r: return label_keys(r.replace("First carried over from", "First moved from").replace("carried over", "moved"), M)
    n, openn, N = s["n"], s["n"] - s["c"], M["n"]
    if M["so_far"]: return f"{openn} of {plural(n, 'task')} {'is' if openn == 1 else 'are'} open at the Jira pull of {dlong(M['pull'].date())}." if openn else f"All tasks are closed. The story is at {s['s']}, not at Done or a Deployed status."
    if not openn: return f"Every task is closed. The story is at {s['s']}, not at Done or a Deployed status."
    out = ""
    if s.get("moved"):
        out = (f"Left Sprint {N} on {dlong(dparse(s['leftOn']))}. " if s.get("leftOn") else f"Not in Sprint {N} any more. ") + ("Now in " + ", ".join(sprint_name(x) for x in s["now"]) + ". " if s.get("now") else "Now in the backlog. ")
    if s['s'] in STORY_CLOSED: tail = f"the story reached {s['s']} after the sprint ended."      # such a story is delivered (late delivery counts), so the report never lists it; kept for callers of reason()
    elif s.get('now'): tail = f"{'it continues' if openn == 1 else 'they continue'} in " + ", ".join(sprint_name(x) for x in s['now']) + "."
    else: tail = f"{'it is' if openn == 1 else 'they are'} moving to the backlog."
    when = f"at the Jira pull of {dlong(M['pull'].date())}" if M.get("pull") else "now"
    return f"{out}{openn} of {plural(n, 'task')} {'is' if openn == 1 else 'are'} still open {when}; {tail}"


def late_line(M):
    """The plain sentence on how late delivery counts, with the split (Chetan, 24 Dec 2026). Empty while a sprint is running."""
    if M.get("basis") != "end": return ""
    lt, ls = len(M.get("late_tasks") or []), len(M.get("late_stories") or []); end = dlong(M["cut"].date())
    return (f"Delivered counts work closed by the Jira pull of {dlong(M['pull'].date())}, also after the sprint ended "
            f"({plural(lt, 'task')} and {plural(ls, 'user story', 'user stories')} closed after {end}).")


# ------------------------------------------------------------------ pagination
def lines(text, px, fs=12):
    cap = max(4, int(px / (fs * 0.56)))      # average Arial character is about half the font size; deliberately a little wide so rows never overflow
    words, n, cur = clean(text).split(), 1, 0
    for w in words:
        if cur == 0: cur = len(w)
        elif cur + 1 + len(w) <= cap: cur += 1 + len(w)
        else: n += 1; cur = len(w)
        while cur > cap: n += 1; cur -= cap
    return n


def paginate(rows, cost, budget):
    pages, cur, used = [], [], 0
    for r in rows:
        c = cost(r)
        if cur and used + c > budget: pages.append(cur); cur, used = [], 0
        cur.append(r); used += c
    if cur or not pages: pages.append(cur)
    if len(pages) > 1:      # spread the rows evenly over the same number of pages, so the last page is never a single row
        k, total = len(pages), sum(cost(r) for r in rows); tgt = min(budget, total / k * 1.12 + 1)
        flat = [r for pg in pages for r in pg]; even, cur, used = [], [], 0
        for r in flat:
            c = cost(r)
            if cur and used + c > tgt and len(even) < k - 1: even.append(cur); cur, used = [], 0
            cur.append(r); used += c
        even.append(cur)
        if len(even) == k and all(sum(cost(r) for r in pg) <= budget for pg in even): return even
    return pages


def paginate_groups(units, cost, budget):
    """Units (an epic with its user stories) stay together on a page when they fit; pages are spread evenly. A unit taller than a page is split by rows."""
    def greedy(b):
        pages, cur, used = [], [], 0
        for u in units:
            c = sum(cost(r) for r in u)
            if c > b:      # too tall for one page: split its rows
                for r in u:
                    rc = cost(r)
                    if cur and used + rc > b: pages.append(cur); cur, used = [], 0
                    cur.append(r); used += rc
                continue
            if cur and used + c > b: pages.append(cur); cur, used = [], 0
            cur.extend(u); used += c
        if cur or not pages: pages.append(cur)
        return pages
    base = greedy(budget); k = len(base)
    if k == 1: return base
    lo, hi, best = 0.0, float(budget), base
    for _ in range(14):
        mid = (lo + hi) / 2; t = greedy(mid)
        if len(t) <= k and all(sum(cost(r) for r in pg) <= budget for pg in t): best, hi = t, mid
        else: lo = mid
    return best


BODY_H = 548      # pixels available under the header rule and above the footer
ROW_PAD, LINE_H = 14, 15


def norm(cols):
    tot = sum(w for _, w, _ in cols); return [(t, round(w * 1011.0 / tot, 1), a) for t, w, a in cols]


def table_html(cols, rows, cls=""):
    th = "".join(f'<th style="width:{w}px;text-align:{a}">{E(t)}</th>' for t, w, a in cols)
    body = ""
    for r in rows:
        rc = r.get("cls", "")
        body += f'<tr class="{rc}">' + "".join(f'<td style="text-align:{cols[i][2]}" class="{c.get("cls", "")}">{c["h"]}</td>' for i, c in enumerate(r["cells"])) + "</tr>"
    return f'<table class="t {cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def cell(text="", h=None, cls=""): return {"t": clean(text), "h": h if h is not None else E(text), "cls": (cls + " st").strip() if h and h.startswith('<span class="dot') else cls}


def row_cost(cols, r, fs=12):
    return ROW_PAD + LINE_H * max(1 if c.get("cls") == "key" else lines(c["t"], cols[i][1] - 16, fs) for i, c in enumerate(r["cells"]))


def dot(status, closed):
    return f'<span class="dot {"c" if closed else "o"}"></span>{E(status)}'


# ------------------------------------------------------------------ page parts
def hrs(x):
    """Hours as printed everywhere: whole numbers plain, otherwise one decimal; thousands get a comma (1,240.5)."""
    v = f1(x)
    if "." in v: a, b = v.split("."); return f"{int(a):,}.{b}"
    return f"{int(v):,}"


def tl(k, M, kind=None):
    """A ticket with its label: PROD-3981 (Care Advantage Views I-9 Status and Audit Reports)."""
    return f"{k} ({M['titles'].get(k, 'Jira ticket')})"


def even_pages(items, cost, budget, fixed_k=None):
    """Greedy pages, then the smallest budget that keeps the same page count, so pages come out evenly filled (no last page with one row)."""
    def greedy(b):
        pages, cur, used = [], [], 0
        for it in items:
            c = cost(it)
            if cur and used + c > b: pages.append(cur); cur, used = [], 0
            cur.append(it); used += c
        if cur or not pages: pages.append(cur)
        return pages
    base = greedy(budget); k = len(base)
    if k == 1: return base
    lo, hi, best = 0.0, float(budget), base
    for _ in range(16):
        mid = (lo + hi) / 2; t = greedy(mid)
        if len(t) <= k: best, hi = t, mid
        else: lo = mid
    return best


def group_pages(groups, cols, budget):
    """Groups of rows (a group header row, then its rows) cut into pages. A group that runs over a page starts again on the next page under a '(continued)' header;
    a header is never the last row on a page, and the pages are evenly filled."""
    cost = lambda r: row_cost(cols, r)
    def lay(b, keep=True):
        pages, cur, used = [], [], 0
        for head, rows in groups:
            hc = cost(head); whole = hc + sum(cost(r) for r in rows)
            if cur and (used + hc + (cost(rows[0]) if rows else 0) > b or (keep and whole <= b and used + whole > b)): pages.append(cur); cur, used = [], 0      # keep: a group that fits on a page is not split
            cur.append(head); used += hc
            for r in rows:
                c = cost(r)
                if used + c > b and len(cur) > 1:
                    pages.append(cur); cont = dict(head, cells=[dict(head["cells"][0])] + [dict(head["cells"][1], h=(head["cells"][1]["h"].replace('<span class="cnt">', ' (continued)<span class="cnt">', 1) if '<span class="cnt">' in head["cells"][1]["h"] else head["cells"][1]["h"] + " (continued)"), t=head["cells"][1]["t"] + " (continued)")] + [dict(x) for x in head["cells"][2:]])
                    cur, used = [cont], cost(cont)
                cur.append(r); used += c
        if cur or not pages: pages.append(cur)
        return pages
    keep = len(lay(budget, True)) <= len(lay(budget, False))      # split a group only when that saves a page
    base = lay(budget, keep); k = len(base)
    if k == 1: return base
    lo, hi, best = 0.0, float(budget), base
    for _ in range(16):
        mid = (lo + hi) / 2; t = lay(mid, keep)
        if len(t) <= k and all(sum(cost(r) for r in pg) <= budget for pg in t): best, hi = t, mid
        else: lo = mid
    return best


def build_pages(M):
    n, so = M["n"], M["so_far"]
    pages = []      # each: dict(sec=section id, title, html)
    S, T, EP = M["stories"], M["tasks"], M["epics"]; pl = M.get("planned") or {}
    open_tasks = [t for t in T.values() if not t["closed"]]
    open_stories = sorted([s for s in S.values() if not s["closed"]], key=lambda s: (s["epic"] or "~", s["key"]))
    delivered = [s for s in S.values() if s["closed"]]
    pts = lambda L: sum(s["sp"] or 0 for s in L)
    rate = M["rate"]; word = "IN PROGRESS" if so else ("NO TASKS" if not M["committed"] else "SUCCESS" if rate >= 100.0 - 1e-9 else "FAILURE")
    rank = {"Deployed to Prod": 0, "Deployed to UAT": 1, "Deployed to Test": 2, "Done": 3}

    # ---- 1 how work is classified
    def chips(lst, cls): return "".join(f'<span class="chip {cls}">{E(x)}</span>' for x in lst)
    lane = lambda name, sub, op, cl, extra="": f'<div class="lane"><div class="lname"><b>{E(name)}</b><small>{E(sub)}</small></div><div class="lopen">{chips(op, "o")}</div><div class="lclosed">{chips(cl, "c")}{extra}</div></div>'
    cond = '<span class="chip x">Fixed (Bug sub-task only)</span>'
    basis = (f"Membership is as at the sprint's end date in Jira ({M['cut'].strftime('%a')} {dlong(M['cut'].date())}). {late_line(M)} A user story is delivered when it reached Done or a Deployed status." if M.get("basis") == "end"
             else f"Status is as at the Jira pull of {dlong(M['pull'].date())}.")
    cls_html = f'''<div class="lanehead"><span></span><span>OPEN</span><span class="b">CLOSED</span></div>
      {lane("Epic", "Closed at Done", OPEN_EPIC, EPIC_CLOSED)}
      {lane("User story", "Closed at Done or Deployed", OPEN_STORY, STORY_CLOSED)}
      {lane("Sub-task", "Sub-task, Story sub-task, Bug sub-task, New Feature sub-task", OPEN_TASK, [x for x in TASK_CLOSED if x != "Fixed"], cond)}
      <div class="rules"><div><b>Done</b> means the work does not involve any deployment. <b>Deployed</b> means the work shipped (Deployed to Test, Deployed to UAT or Deployed to Prod).</div>
      <div><b>Technical Review</b> and <b>In Documentation</b> are open work. They never close a user story or a sub-task.</div>
      <div><b>Fixed</b> closes a Bug sub-task. A user story with no sub-tasks counts as one task and closes like a user story.</div>
      <div>The Jira label <b>documentation-task</b> marks documentation, reporting or audit work. It closes at Done like any other ticket.</div>
      <div class="wide">{E(basis)} Only work assigned to the India team (Nikita, Nitin, Chetan, Sumit, Aditi, Rushikesh, Abhishek) or not yet assigned is shown and counted.</div></div>'''
    pages.append(dict(sec="class", title="Every sprint report classifies work the same way", html=cls_html))

    # ---- 2 executive summary: the hero numbers, then one table that names every epic and user story by ticket
    hero = [(len(delivered), "User stories delivered"), (len(S) - len(delivered), "User stories not delivered"), (M["closed"], "Tasks closed"), (M["open"], "Tasks open" if not so else "Tasks open so far")]
    hero_html = "".join(f'<div class="hc"><b>{v}</b><span>{E(l)}</span></div>' for v, l in hero)
    hero_html += f'<div class="hc hv"><b>{rate:.0f}%</b><span>{"of committed tasks closed so far" if so else "of committed tasks closed (bar 100%)"}</span><em class="{"ok" if word == "SUCCESS" else "no" if word == "FAILURE" else "run"}">{E(word)}</em></div>'
    ep_list = sorted(EP.values(), key=lambda e: e["key"])
    out_rows = [("Epics done", [e for e in ep_list if e["closed"]]), ("Epics not done", [e for e in ep_list if not e["closed"]])]
    for st_, lab in (("Deployed to Prod", "User stories deployed to Prod"), ("Deployed to UAT", "User stories deployed to UAT"), ("Deployed to Test", "User stories deployed to Test"), ("Done", "User stories closed at Done (no deployment)")):
        out_rows.append((lab, sorted([s for s in delivered if s["shown"] == st_], key=lambda s: s["key"])))
    out_rows.append(("User stories not delivered" if not so else "User stories open so far", sorted(open_stories, key=lambda s: s["key"])))
    cols = norm([("OUTCOME", 230, "left"), ("COUNT", 70, "right"), ("TICKETS", 711, "left")])
    CAPN = 8      # an executive summary names at most 8 tickets per outcome; the rest are counted and listed in their own section
    more = lambda lab: "section 6" if "not delivered" in lab or "open so far" in lab else "section 5"
    rows = [dict(cells=[cell(lab), cell(str(len(L))), cell("; ".join(f"{x['key']} ({x['title']})" for x in L[:CAPN]) + (f"; and {len(L) - CAPN} more, listed in {more(lab)}" if len(L) > CAPN else ""))]) for lab, L in out_rows if L]
    ep_ = even_pages(rows, lambda r: row_cost(cols, r), BODY_H - 150 - (28 if late_line(M) else 0)) if rows else [[]]
    for i, rs in enumerate(ep_):
        head = (f'<div class="hero">{hero_html}</div>' + (f'<p class="lateln">{E(late_line(M))}</p>' if late_line(M) else "")) if i == 0 else ""
        pages.append(dict(sec="exec", title=(f"{len(delivered)} user {'story' if len(delivered) == 1 else 'stories'} delivered; {len(S) - len(delivered)} not delivered" + (" so far" if so else "")), part=(i + 1, len(ep_)),
                          html=head + (table_html(cols, rs) if rs else '<div class="empty">No epic or user story is attached to this sprint.</div>')))

    # ---- 3 themes: one card per epic, then the user stories under no epic
    themes = []
    for k, e in sorted(EP.items(), key=lambda kv: (-len(kv[1]["stories"]), kv[0])):
        ss = sorted([S[x] for x in e["stories"]], key=lambda s: (not s["closed"], s["key"]))
        if ss: themes.append((e["title"], f"{k} (epic) · {e['a'] or 'Unassigned'} · {e['shown'] or 'Not recorded'}", ss, e["c"], e["n"]))
    noep = sorted([s for s in S.values() if not s["epic"] or s["epic"] not in EP], key=lambda s: (not s["closed"], s["key"]))
    if noep: themes.append(("User stories under no epic", "Work that sits under no epic", noep, sum(s["c"] for s in noep), sum(s["n"] for s in noep)))
    CW = 486
    def card_cost(cd): return 50 + LINE_H * (lines(cd[0], CW - 30, 14) - 1) + sum(LINE_H * lines(f"{s['key']} ({s['title']})", CW - 30 - 120, 12) + 7 for s in cd[2]) + 14
    def pack(budget):
        pgs = [[[], []]]; used = [0, 0]
        for cd in themes:
            c = card_cost(cd); col = 0 if used[0] <= used[1] else 1
            if used[col] + c > budget:
                col = 1 - col
                if used[col] + c > budget: pgs.append([[], []]); used = [0, 0]; col = 0
            pgs[-1][col].append(cd); used[col] += c
        return pgs
    colpages = pack(BODY_H - 34) if themes else []
    colpages_flat = [cd for cp in colpages for col in cp for cd in col]
    def card_html(cd):
        ttl, sub, ss, c, nn = cd
        rows_ = "".join(f'<li><span class="dot {"c" if s["closed"] else "o"}"></span><span class="lt">{E(s["key"])} ({E(s["title"])})</span><span class="ls">{E(s["shown"])}</span></li>' for s in ss)
        return f'<div class="card"><h4>{E(ttl)}</h4><div class="subrow"><span>{E(sub)}</span><span>{c} of {plural(nn, "task")} closed</span></div><div class="mini"><i style="width:{pct(c, nn):.1f}%"></i></div><ul>{rows_}</ul></div>'
    any_open_story = so or any(not s["closed"] for cd in colpages_flat for s in cd[2])      # QA3-M R3-03: the "Not delivered" key shows only when a story is not delivered
    undel = ('<span><span class="dot o"></span>' + ("Open so far" if so else "Not delivered: the status now") + "</span>") if any_open_story else ""
    legend = f'<div class="keyline"><span><span class="dot c"></span>Delivered: the status it reached</span>{undel}</div>'
    if not themes: pages.append(dict(sec="themes", title=f"Sprint {n} has no user stories", html='<div class="empty">No user story is attached to this sprint in the dashboard data.</div>'))
    for i, cp in enumerate(colpages):
        h = f'<div class="two">' + "".join(f'<div>{"".join(card_html(x) for x in col)}</div>' for col in cp) + f'</div>{legend}'
        pages.append(dict(sec="themes", title=f"Sprint {n} work ran across {plural(len(themes), 'theme')}", part=(i + 1, len(colpages)), html=h))

    # ---- 4 capacity, original estimate, time logged (the dashboard's Burndown numbers)
    P = M["people"]; mx = max([1.0] + [max(p["cap"], p["est"], p["logged"]) for p in P]); W = 470
    tot = lambda k: sum(p[k] for p in P)
    bars = ""
    for p in P:
        bar = lambda v, c: f'<div class="brow"><i class="bar {c}" style="width:{max(2.0, v / mx * W):.1f}px"></i><span class="bv">{hrs(v)}</span></div>'
        note = (f'<small>{hrs(p["leave"])} h on leave</small>' if p["leave"] else "")
        bars += f'<div class="prow"><div class="pname"><b>{E(p["name"])}</b>{note}</div><div class="bars">{bar(p["cap"], "pale")}{bar(p["est"], "blue")}{bar(p["logged"], "cyan")}</div></div>'
    bd = M.get("bdtasks") or {}
    gone = [t for t in T.values() if t["key"] not in bd]; extra = [k for k in bd if k not in T]
    scope = ""
    if gone: scope += f" {plural(len(gone), 'committed task')} ({hrs(sum(float(t['h'] or 0) for t in gone))} hours of original estimate) left the sprint in Jira and {'is' if len(gone) == 1 else 'are'} not in the estimate bars."
    if extra and sum(e for _, e in (bd[k] for k in extra)): scope += f" The estimate bars also hold {plural(len(extra), 'task')} ({hrs(sum(e for _, e in (bd[k] for k in extra)))} hours) that the dashboard still counts in Sprint {n} but that had left it by the end."
    cap_html = f'''<div class="legend"><span><i class="sw pale"></i>Capacity after leave</span><span><i class="sw blue"></i>Original estimate</span><span><i class="sw cyan"></i>Time logged</span><span class="unit">All values in hours</span></div>
      <div class="capwrap"><div class="plist">{bars}</div>
      <div class="side"><div class="big"><b>{hrs(tot("cap"))}</b><small>{hr(tot("cap"))} of capacity after leave ({hrs(M["cap"])} per person)</small></div><div class="big"><b>{hrs(tot("est"))}</b><small>{hr(tot("est"))} of original estimate</small></div><div class="big"><b>{hrs(tot("logged"))}</b><small>{hr(tot("logged"))} logged ({pct(tot("logged"), tot("cap")):.0f}% of capacity)</small></div></div></div>
      <p class="foot2">The same numbers as the dashboard's Burndown page. Time logged counts from {dshort(dparse(M["win"][0]))} to {dshort(dparse(M["win"][1]))}, plus time logged in the sprint on tickets that later moved to another sprint, plus time logged later on this sprint's own tickets.{scope}</p>'''
    pages.append(dict(sec="cap", title=f"The team logged {hrs(tot('logged'))} {hr(tot('logged'))} against {hrs(tot('cap'))} {hr(tot('cap'))} of capacity and {hrs(tot('est'))} {hr(tot('est'))} of original estimate", html=cap_html))

    # ---- 5 epics and user stories (grouped table), then the delivered user stories by status
    cols = norm([("TICKET", 170, "left"), ("TITLE", 330, "left"), ("OWNER", 86, "left"), ("STATUS", 140, "left"), ("TASKS CLOSED", 112, "right"), ("POINTS", 80, "right")])
    groups = []
    def srow(s): return dict(cells=[cell(f"{s['key']} (user story)", cls="key"), cell(s["title"], cls="ind"), cell(s["a"] or "Unassigned"), cell(s["shown"], dot(s["shown"], s["closed"])), cell(f"{s['c']} of {s['n']}"), cell("-" if s["sp"] is None else str(s["sp"]))])
    for k, e in sorted(EP.items(), key=lambda kv: kv[0]):
        if not e["stories"]: continue
        groups.append((dict(cls="grp", cells=[cell(f"{k} (epic)", cls="key"), cell(e["title"]), cell(e["a"] or "Unassigned"), cell(e["shown"] or "Not recorded", dot(e["shown"] or "Not recorded", e["closed"])), cell(f"{e['c']} of {e['n']}"), cell(str(e["sp"]) if e["sp"] else "-")]),
                       [srow(S[x]) for x in sorted(e["stories"], key=lambda x: (not S[x]["closed"], x))]))
    if noep: groups.append((dict(cls="grp", cells=[cell("No epic", cls="key"), cell("User stories under no epic"), cell("-"), cell("-"), cell(f"{sum(s['c'] for s in noep)} of {sum(s['n'] for s in noep)}"), cell(str(pts(noep)) if pts(noep) else "-")]), [srow(s) for s in noep]))
    tp = group_pages(groups, cols, BODY_H - 64) if groups else [[]]
    for i, rs in enumerate(tp):
        pages.append(dict(sec="epics", title=f"{len(delivered)} of {plural(len(S), 'user story', 'user stories')} delivered, {M['closed']} of {plural(M['committed'], 'task')} closed", part=(i + 1, len(tp)),
                          html=(table_html(cols, rs) if rs else '<div class="empty">No user story is attached to this sprint.</div>') + (f'<p class="foot2">Epics in Sprint {n} with the user stories under them. Story points are as set in Jira: {pts(S.values())} in total. A user story with no sub-tasks counts as one task.</p>' if i == len(tp) - 1 else "")))
    if delivered and not so:
        cols = norm([("TICKET", 160, "left"), ("USER STORY", 262, "left"), ("EPIC", 310, "left"), ("STATUS", 128, "left"), ("OWNER", 80, "left"), ("TASKS CLOSED", 112, "right"), ("POINTS", 70, "right")])      # QA3-M R3-02: a wide Epic column keeps each row to two lines, so the delivered stories fit one page
        rows = [dict(cells=[cell(f"{s['key']} (user story)", cls="key"), cell(s["title"]), cell(tl(s["epic"], M) if s["epic"] else "-"), cell(s["shown"], dot(s["shown"], True)), cell(s["a"] or "Unassigned"), cell(f"{s['c']} of {s['n']}"), cell("-" if s["sp"] is None else str(s["sp"]))])
                for s in sorted(delivered, key=lambda s: (rank.get(s["shown"], 9), s["key"]))]
        small = sum(row_cost(cols, r) for r in rows) > BODY_H - 44      # a slightly smaller type keeps the table on one page when it would just run over
        dp = even_pages(rows, lambda r: row_cost(cols, r, 11 if small else 12) * 0.8, BODY_H - 44)      # QA3-M R3-02: the row estimate is cautious (a two-line row measures 36 px, not 44, and a three-line row about 50, not 59), so eleven stories fit one page instead of two half-empty ones
        for i, rs in enumerate(dp):
            pages.append(dict(sec="epics", title=f"The {plural(len(delivered), 'user story', 'user stories')} delivered in Sprint {n}: {plural(pts(delivered), 'story point')}", part=(i + 1, len(dp)), html=table_html(cols, rs, "small" if small else "")))

    ep_pages = [p for p in pages if p["sec"] == "epics"]      # the epics table and the delivered-stories table are ONE section: one running "PART x OF y"
    for j, p in enumerate(ep_pages): p["part"] = (j + 1, len(ep_pages))

    # ---- 6 user stories not delivered, with the reason
    reasons = {s["key"]: reason(M, s) for s in open_stories}
    why = [label_keys(x, M) for x in (pl.get("why") or [])] if not so else []
    one_reason = bool(why) and len(set(reasons.values())) <= 1
    stc = "STATUS NOW" if not so else "STATUS"
    cols = norm([("TICKET", 168, "left"), ("USER STORY", 226, "left"), ("OWNER", 90, "left"), (stc, 130, "left"), ("OPEN TASKS", 96, "right"), ("POINTS", 66, "right"), ("NOW", 92, "left"), ("REASON", 278, "left")])
    rows = [dict(cells=[cell(f"{s['key']} (user story)", cls="key"), cell(s["title"]), cell(s["a"] or "Unassigned"), cell(s["shown"], dot(s["shown"], False)), cell(str(s["n"] - s["c"])), cell("-" if s["sp"] is None else str(s["sp"])), cell(where_now(s) if not so else sprint_name(M["sprint"])), cell(reasons[s["key"]])]) for s in open_stories]
    if one_reason:      # the reason is the same for every row and the WHY box below says it: the table gets the room instead
        cols = norm([("TICKET", 168, "left"), ("USER STORY", 270, "left"), ("OWNER", 90, "left"), (stc, 130, "left"), ("OPEN TASKS", 96, "right"), ("POINTS", 66, "right"), ("NOW", 100, "left"), ("EPIC", 250, "left")])
        rows = [dict(cells=r["cells"][:-1] + [cell(tl(s["epic"], M) if s["epic"] else "-")]) for r, s in zip(rows, open_stories)]
    strip = (f'<div class="whybox"><h5>WHY NOT DELIVERED</h5><ul>' + "".join(f"<li>{E(x)}</li>" for x in why) + "</ul></div>") if why and not so else ""
    sp_ = even_pages(rows, lambda r: row_cost(cols, r), BODY_H - 44 - (40 + 30 * len(why) if strip else 0)) if rows else [[]]
    for i, rs in enumerate(sp_ if rows else []):      # 26 Dec 2026 (Chetan): a page that only says 'No user story is open.' is a blank page: when every story is delivered the section is left out and the contents are renumbered
        pages.append(dict(sec="open", title=(f"{plural(len(open_stories), 'user story', 'user stories')} {'is' if len(open_stories) == 1 else 'are'} {'open so far' if so else 'not delivered'}: {plural(pts(open_stories), 'story point')}" if rows else "Every user story reached a closing status") , part=(i + 1, len(sp_)),
                          html=(table_html(cols, rs) if rows else '<div class="empty">No user story is open.</div>') + (strip if i == len(sp_) - 1 else "")))

    # ---- 7 open tasks moving to the backlog, grouped under their user story
    if open_tasks:
        cols = norm([("TASK", 150, "left"), ("TASK NAME", 470, "left"), ("STATUS NOW" if not so else "STATUS", 150, "left"), ("ASSIGNEE", 100, "left"), ("REMAINING HOURS", 141, "right")])
        groups = []
        for sk in sorted({t["story"] for t in open_tasks}, key=lambda k: (S[k]["epic"] or "~", k) if k in S else ("~", k)):
            ts = sorted([t for t in open_tasks if t["story"] == sk], key=lambda t: t["key"])
            ttl_ = (S[sk]["title"] if sk in S else sk); cnt = plural(len(ts), "open task")
            head = dict(cls="grp", cells=[cell(f"{sk} (user story)", cls="key"), cell(f"{ttl_} {cnt}", f'{E(ttl_)}<span class="cnt">{E(cnt)}</span>'), cell(""), cell(""), cell(hrs(sum(t["rem"] for t in ts)))])
            if len(ts) == 1 and ts[0]["key"] == sk: groups.append((head, [dict(cells=[cell(f"{sk} (user story)", cls="key"), cell("The user story has no sub-tasks and counts as one task"), cell(ts[0]["s"], dot(ts[0]["s"], False)), cell(ts[0]["a"] or "Unassigned"), cell(hrs(ts[0]["rem"]))])])); continue
            groups.append((head, [dict(cells=[cell(f"{t['key']} (task)", cls="key"), cell(t["title"]), cell(t["s"], dot(t["s"], False)), cell(t["a"] or "Unassigned"), cell(hrs(t["rem"]))]) for t in ts]))
        tpg = group_pages(groups, cols, BODY_H - 64)
        remain = sum(t["rem"] for t in open_tasks)
        for i, rs in enumerate(tpg):
            pages.append(dict(sec="tasks", title=f"{plural(len(open_tasks), 'open task')} " + (("is" if len(open_tasks) == 1 else "are") + " open so far" if so else ("moves" if len(open_tasks) == 1 else "move") + f" to the backlog: {hrs(remain)} remaining {hr(remain)}") , part=(i + 1, len(tpg)),
                              html=table_html(cols, rs) + (f'<p class="foot2">Grouped under their user story. Remaining hours = original estimate minus all time logged on the task up to the Jira pull, never below 0.</p>' if i == len(tpg) - 1 else "")))

    # ---- 8 verdict
    by_story = {}
    for t in open_tasks: by_story[t["story"]] = by_story.get(t["story"], 0) + 1
    order = sorted(by_story.items(), key=lambda kv: (-kv[1], kv[0])); top, rest = order[:5], order[5:]
    mxo = max([1] + [c for _, c in top] + [sum(c for _, c in rest)]); sits = ""
    for k, c in top: sits += f'<div class="srow"><span class="sl">{E(k)} ({E(S[k]["title"] if k in S else k)})</span><i class="bar blue" style="width:{c / mxo * 170:.1f}px"></i><b>{c}</b></div>'
    if rest: sits += f'<div class="srow"><span class="sl">{plural(len(rest), "other user story", "other user stories")}</span><i class="bar blue" style="width:{sum(c for _, c in rest) / mxo * 170:.1f}px"></i><b>{sum(c for _, c in rest)}</b></div>'
    if why: wl = [E(x) for x in why]
    else:
        grp = {}
        for s in open_stories: grp.setdefault(reasons[s["key"]], []).append(f"{s['key']} ({s['title']})")
        short = lambda ks: ks[0] + (f" and {plural(len(ks) - 1, 'other user story', 'other user stories')}" if len(ks) > 1 else "")
        gl = sorted(grp.items(), key=lambda kv: -len(kv[1]))
        wl = [f"<b>{E(short(ks))}:</b> {E(r_)}" for r_, ks in gl[:3]] + ([f"{plural(sum(len(ks) for _, ks in gl[3:]), 'more user story', 'more user stories')} {'has its own reason' if sum(len(ks) for _, ks in gl[3:]) == 1 else 'have their own reasons'} in section 6."] if len(gl) > 3 else [])
    if open_tasks and not so: wl.append(f"The {plural(len(open_tasks), 'task')} not closed {'is' if len(open_tasks) == 1 else 'are'} moving to the backlog.")
    if so: lead = f"Sprint {n} is running. {M['closed']} of {plural(M['committed'], 'committed task')} {'is' if M['closed'] == 1 else 'are'} closed at the Jira pull."
    elif word == "NO TASKS": lead = f"Sprint {n} had no committed tasks"
    elif word == "SUCCESS": lead = f"Sprint {n} met the 100% bar: all {plural(M['committed'], 'committed task')} closed"
    else: lead = f"Sprint {n} missed the 100% bar: {M['closed']} of {plural(M['committed'], 'committed task')} closed"
    note = pl.get("note")
    ver_html = f'''<div class="verd"><div class="vl"><small>VERDICT</small><div class="vw {"ok" if word == "SUCCESS" else "no" if word == "FAILURE" else "run"}">{word}</div>
        <div class="vr">{rate:.0f}%</div><small>closed divided by committed ({M["closed"]} / {M["committed"]})</small>
        <div class="vbar"><i style="width:{min(100.0, rate):.1f}%"></i><em></em></div><div class="vmark"><span>0%</span><span>100% bar</span></div>
        <div class="vfacts"><div><span>User stories delivered</span><b>{len(delivered)} of {len(S)}</b></div><div><span>Story points delivered</span><b>{pts(delivered)} of {pts(S.values())}</b></div>{f'<div><span>Tasks closed after the sprint ended</span><b>{len(M["late_tasks"])} of {M["closed"]}</b></div>' if M.get("basis") == "end" else ""}<div><span>Hours logged against capacity</span><b>{hrs(sum(p["logged"] for p in M["people"]))} of {hrs(sum(p["cap"] for p in M["people"]))}</b></div></div>
        {f'<div class="vnote"><small>{E(note["title"].upper())}</small><p>{E(note["text"])}</p></div>' if note and not so else ""}</div>
      <div class="vr2"><div class="stat hl"><span>Tasks committed in Sprint {n}</span><b>{M["committed"]}</b></div><div class="stat"><span>Tasks closed</span><b>{M["closed"]}</b></div><div class="stat"><span>Tasks not closed</span><b>{M["open"]}</b></div>{f'<p class="vlate">{E(late_line(M))}</p>' if late_line(M) else ""}
        {f'<div class="card sits"><h4>WHERE THE {len(open_tasks)}{" OPEN TASK SITS" if len(open_tasks) == 1 else " OPEN TASKS SIT"}</h4>{sits}</div>' if open_tasks else '<div class="card sits"><h4>NOTHING LEFT OPEN</h4><div class="sub">' + ("Every committed task is closed." if M["committed"] else "No task was committed.") + '</div></div>'}
        <div class="whybox v"><h5>{"WHY THE SPRINT IS NOT COMPLETE" if so else f"WHY SPRINT {n} MISSED THE BAR" if word == "FAILURE" else "NOTHING WAS COMMITTED" if word == "NO TASKS" else "HOW THE SPRINT MET THE BAR"}</h5><ul>{"".join(f"<li>{x}</li>" for x in wl) or ("<li>No task was committed.</li>" if not M["committed"] else "<li>Every committed task reached a closing status.</li>")}</ul></div></div></div>'''
    if word == "SUCCESS" and not open_tasks and not why:      # QA3-M R3-01: nothing was open and nothing needs explaining, so the second panel that only repeated the line above is left out
        ver_html = re.sub(r'<div class="whybox v">.*?</ul></div>(?=</div></div>$)', "", ver_html, flags=re.S)
    pages.append(dict(sec="verdict", title=lead, html=ver_html))
    return pages


SECTIONS = [("class", "How work is classified: closed and open"), ("exec", "Executive summary"), ("themes", "Themes and deliverables"), ("cap", "Capacity, original estimate and time logged"), ("epics", "Epics and user stories delivered"), ("open", "User stories not delivered"), ("tasks", "Open tasks moving to the backlog"), ("verdict", "Verdict")]
CAPS = {"class": "HOW WORK IS CLASSIFIED", "exec": "EXECUTIVE SUMMARY", "themes": "THEMES AND DELIVERABLES", "cap": "CAPACITY AND TIME LOGGED", "epics": "EPICS AND USER STORIES", "open": "NOT DELIVERED", "tasks": "MOVING TO THE BACKLOG", "verdict": "VERDICT"}
CSS = f"""
@page{{size:A4 landscape;margin:0}}
*{{box-sizing:border-box;margin:0;padding:0;overflow-wrap:anywhere}}
html,body{{background:#fff}}
body{{font-family:Arial,"Liberation Sans",Helvetica,sans-serif;color:#1F2E3D;font-size:12px;line-height:15px;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.page{{width:297mm;height:210mm;position:relative;overflow:hidden;page-break-after:always;background:linear-gradient(160deg,#EEF4FD 0%,{PALE} 55%,#DCE7FA 100%)}}
.page:last-child{{page-break-after:auto}}
.hd{{position:absolute;left:56px;right:56px;top:30px;height:100px;border-bottom:1px solid #B5C4DE}}
.num{{position:absolute;left:0;top:2px;font:700 46px/46px Cambria,Georgia,"Liberation Serif","Times New Roman",serif;color:{BLUE}}}
.cap{{position:absolute;left:0;top:56px;font-size:10px;line-height:13px;letter-spacing:.1em;color:#4A5B6C;width:190px}}
.ttl{{position:absolute;left:200px;right:140px;top:0;height:92px;display:flex;align-items:center;font:400 24px/29px Cambria,Georgia,"Liberation Serif","Times New Roman",serif;color:{NAVY}}}
.part{{position:absolute;left:0;top:73px;font-size:10px;line-height:13px;letter-spacing:.1em;color:{BLUE};font-weight:700}}
.nb{{white-space:nowrap}}
.hlogo{{position:absolute;right:0;top:14px;height:30px}}
.body{{position:absolute;left:56px;right:56px;top:146px;height:{BODY_H}px}}
.foot{{position:absolute;left:56px;right:56px;bottom:26px;height:22px;border-top:1px solid #B5C4DE;padding-top:6px;display:grid;grid-template-columns:1fr auto 1fr;font-size:10px;color:#4A5B6C}}
.foot span:nth-child(2){{text-align:center}}.foot span:last-child{{text-align:right}}
.t{{width:100%;border-collapse:collapse;table-layout:fixed;background:#fff}}
.t th{{white-space:nowrap;text-align:left;background:{NAVY};color:#fff;font-size:10px;letter-spacing:.08em;padding:8px;height:34px;font-weight:700;border:0}}
.t td{{padding:6px 8px;border:0;border-bottom:1px solid #D3DEF0;vertical-align:top;overflow-wrap:anywhere}}
.t tbody tr:nth-child(even) td{{background:{PALE2}}}
.t tr.grp td{{background:{PALE};font-weight:700;color:{NAVY}}}
.t td.key{{font-weight:700;color:{BLUE};white-space:nowrap}}.t tr.grp td.key{{color:{NAVY}}}.t td.st{{white-space:nowrap}}.t td.ind{{padding-left:20px}}
.cnt{{font-weight:400;color:#4A5B6C;margin-left:10px;white-space:nowrap}}
.t.small td{{font-size:11px;line-height:15px}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:baseline}}.dot.c{{background:{BLUE}}}.dot.o{{background:{AMBER}}}
.lanehead{{display:grid;grid-template-columns:210px 1fr 300px;gap:14px;padding:0 15px;font-size:10px;letter-spacing:.1em;color:#4A5B6C;margin-bottom:8px}}.lanehead .b{{color:{BLUE};font-weight:700}}
.lane{{display:grid;grid-template-columns:210px 1fr 300px;gap:14px;background:#fff;border:1px solid #D3DEF0;border-left:3px solid {BLUE};padding:14px 14px 8px;margin-bottom:12px}}
.lname b{{font:700 17px Cambria,Georgia,"Liberation Serif",serif;color:{NAVY};display:block;margin-bottom:4px}}.lname small{{color:#4A5B6C;font-size:11px;line-height:14px}}
.rules .wide{{grid-column:1 / span 2;border-top:1px solid #B5C4DE;padding-top:8px;color:#4A5B6C}}
.chip{{display:inline-block;padding:4px 11px;margin:0 7px 7px 0;border-radius:12px;font-size:12px;line-height:15px;border:1px solid #B5C4DE;color:#4A5B6C;background:#fff}}
.chip.c{{background:{BLUE};border-color:{BLUE};color:#fff}}.chip.x{{border-style:dashed;border-color:{BLUE};color:{BLUE}}}
.rules{{background:#fff;border:1px solid #D3DEF0;border-left:3px solid {BLUE};padding:14px 18px;display:grid;grid-template-columns:1fr 1fr;gap:10px 28px;font-size:12.5px;line-height:17px}}
.hero{{display:grid;grid-template-columns:repeat(4,1fr) 1.35fr;background:{NAVY};color:#fff;margin-bottom:16px}}
.hc{{padding:16px 20px 14px;border-right:1px solid #1E3A52}}.hc:last-child{{border-right:0}}.hc b{{display:block;font:700 40px/44px Cambria,Georgia,"Liberation Serif",serif}}.hc span{{font-size:12px;color:#C3D3F8}}
.hv{{position:relative;background:#0B2A40}}.hv em{{position:absolute;right:18px;top:18px;font:700 13px Arial,sans-serif;letter-spacing:.12em;font-style:normal}}.hv em.no{{color:#FFB4A8}}.hv em.ok{{color:#33C3FF}}.hv em.run{{color:#FFE29A}}
.legend{{display:flex;gap:26px;margin-bottom:10px;font-size:12px;color:#4A5B6C}}.legend .unit{{margin-left:auto;font-size:11px}}.sw{{display:inline-block;width:12px;height:12px;margin-right:7px;vertical-align:-1px}}
.navy{{background:{NAVY}}}.blue{{background:{BLUE}}}.cyan{{background:{CYAN}}}.pale{{background:#B9CCF3}}
.capwrap{{display:flex;gap:22px;align-items:flex-start}}.plist{{flex:1;background:#fff;border:1px solid #D3DEF0;padding:6px 18px}}
.prow{{display:flex;align-items:center;padding:6px 0;border-bottom:1px solid #E3EBF8;min-height:70px}}.prow:last-child{{border-bottom:0}}
.pname{{width:112px;flex:none}}.pname b{{display:block;font-size:13px;color:{NAVY}}}.pname small{{display:block;color:#4A5B6C;font-size:10px}}
.bars{{flex:1}}.brow{{display:flex;align-items:center;height:19px;margin:1px 0}}.bar{{display:block;height:14px}}.bv{{margin-left:8px;font-size:11px;font-weight:700;color:{NAVY};white-space:nowrap}}
.side{{width:220px;flex:none}}.big{{background:{NAVY};color:#fff;padding:14px 16px;margin-bottom:10px}}.big b{{display:block;font:700 34px/38px Cambria,Georgia,"Liberation Serif",serif}}.big small{{font-size:11px;line-height:14px;color:#C3D3F8}}
.lateln{{margin:-6px 0 12px;font-size:12px;line-height:16px;color:{NAVY}}}.vlate{{font-size:11px;line-height:15px;color:#1F2E3D;padding:0 2px}}
.foot2{{margin-top:10px;font-size:11px;line-height:15px;color:#4A5B6C}}
.two{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px;align-items:start}}
.card{{background:#fff;border:1px solid #D3DEF0;border-left:3px solid {BLUE};padding:11px 14px 8px;margin-bottom:12px}}
.card h4{{font:700 14px/18px Cambria,Georgia,"Liberation Serif",serif;color:{NAVY};margin-bottom:2px}}.card .sub{{font-size:11px;color:#4A5B6C;margin-bottom:5px}}
.subrow{{display:flex;justify-content:space-between;gap:12px;font-size:11px;color:#4A5B6C;margin:1px 0 5px}}.subrow span:last-child{{flex:none}}
.card ul{{list-style:none;margin-top:4px}}.card li{{display:flex;gap:6px;padding:3px 0;border-top:1px solid #E3EBF8}}.card li .dot{{margin-top:4px;flex:none}}.lt{{flex:1}}.ls{{width:112px;text-align:right;color:#4A5B6C;font-size:11px;flex:none}}
.mini{{height:4px;background:{PALE}}}.mini i{{display:block;height:4px;background:{BLUE}}}.card small{{font-size:10px;color:#4A5B6C}}
.keyline{{display:flex;gap:26px;font-size:11px;color:#4A5B6C;margin-top:2px}}
.whybox{{background:#fff;border:1px solid #D3DEF0;border-left:3px solid {AMBER};padding:10px 16px 8px;margin-top:14px}}.whybox h5{{font-size:10px;letter-spacing:.1em;color:{AMBER};margin-bottom:4px}}
.whybox ul{{margin-left:16px;font-size:12px;line-height:16px}}.whybox li{{padding:2px 0}}.whybox.v{{margin-top:0}}.whybox.v ul{{font-size:11px;line-height:15px}}
.verd{{display:flex;gap:18px}}.vl{{width:410px;flex:none;background:{NAVY};color:#fff;padding:20px 26px;height:{BODY_H - 6}px;position:relative}}.vl small{{font-size:10px;letter-spacing:.08em;color:#C3D3F8}}
.vw{{font:700 44px/50px Cambria,Georgia,"Liberation Serif",serif;margin:6px 0 10px}}.vw.ok{{color:#33C3FF}}.vw.no{{color:#FFB4A8}}.vw.run{{color:#FFE29A}}
.vr{{font:700 72px/76px Cambria,Georgia,"Liberation Serif",serif}}
.vbar{{position:relative;height:14px;background:#17364d;margin-top:22px}}.vbar i{{display:block;height:14px;background:{CYAN}}}.vbar em{{position:absolute;right:0;top:-6px;width:2px;height:26px;background:#fff}}
.vmark{{display:flex;justify-content:space-between;font-size:10px;color:#C3D3F8;margin-top:5px}}
.vfacts{{margin-top:26px;border-top:1px solid #1E3A52}}.vfacts div{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1E3A52;font-size:12px}}.vfacts span{{color:#C3D3F8}}.vfacts b{{font-size:13px}}
.vnote{{position:absolute;left:26px;right:26px;bottom:20px;border-top:1px solid #1E3A52;padding-top:10px}}.vnote small{{color:#33C3FF;font-weight:700}}.vnote p{{font-size:11px;line-height:15px;margin-top:4px}}
.vr2{{flex:1;display:flex;flex-direction:column;gap:8px;height:{BODY_H - 6}px}}.stat{{background:#fff;border:1px solid #D3DEF0;padding:7px 18px;display:flex;align-items:center;justify-content:space-between}}
.stat.hl{{background:#C3D3F8;border-color:#C3D3F8}}.stat b{{font:700 26px/30px Cambria,Georgia,"Liberation Serif",serif;color:{NAVY}}}.stat span{{font-size:13px;color:#1F2E3D}}.stat.hl span{{font-weight:700;color:{NAVY}}}
.sits{{margin:0}}.sits h4,.vr2 h4{{font:700 10px/14px Arial,sans-serif;letter-spacing:.1em;color:{BLUE};margin-bottom:4px}}
.srow{{display:flex;align-items:center;gap:10px;padding:3px 0;border-top:1px solid #E3EBF8}}.sl{{width:330px;flex:none;font-size:11px;line-height:14px}}.srow b{{font-size:12px;flex:none;white-space:nowrap}}.srow .bar{{flex:none;height:12px}}
.empty{{background:#fff;border:1px solid #D3DEF0;padding:30px;font-size:14px}}
.cover{{background:linear-gradient(125deg,#F4F8FE 0%,#E4EDFB 55%,#CFDDF7 100%)}}
.cover .ribbon{{position:absolute;right:0;top:0;width:100%;height:100%}}
.cover .clogo{{position:absolute;left:76px;top:56px;height:46px}}
.cover .eb{{position:absolute;left:76px;top:236px;font:700 18px Arial,sans-serif;letter-spacing:.04em;color:{BLUE}}}
.cover h1{{position:absolute;left:72px;top:270px;font:700 72px/84px Cambria,Georgia,"Liberation Serif",serif;color:{NAVY};white-space:nowrap}}
.cover .rule{{position:absolute;left:78px;top:384px;width:120px;height:4px;background:{BLUE}}}
.cover .meta{{position:absolute;left:76px;top:430px;display:flex;gap:0}}.cover .meta div{{width:300px}}.cover .meta small{{display:block;font-size:12px;letter-spacing:.06em;color:#4A5B6C;margin-bottom:8px}}.cover .meta b{{font:400 19px Arial,sans-serif;color:{NAVY}}}
.cover .based{{position:absolute;left:76px;bottom:52px;font-size:12px;color:#4A5B6C}}
.cover .sofar{{position:absolute;left:76px;top:206px;border:1px solid {BLUE};color:{BLUE};padding:3px 10px;font-size:11px;letter-spacing:.1em}}
.toc{{background:#fff;border:1px solid #D3DEF0;padding:4px 0}}.toc div{{display:flex;align-items:baseline;padding:11px 26px;border-bottom:1px solid #E3EBF8;font-size:16px}}.toc div:last-child{{border:0}}
.toc .n{{width:60px;font:700 26px Cambria,Georgia,"Liberation Serif",serif;color:{BLUE}}}.toc .tl{{flex:1;color:{NAVY}}}.toc .pg{{width:60px;text-align:right;color:#4A5B6C}}
.toch{{display:flex;padding:0 26px 6px;font-size:10px;letter-spacing:.1em;color:#4A5B6C}}.toch span:first-child{{width:60px}}.toch span:nth-child(2){{flex:1}}.toch span:last-child{{width:60px;text-align:right}}
"""

RIBBON = """<svg class="ribbon" viewBox="0 0 1123 794" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
<path d="M560 794 C 760 690 860 520 960 380 C 1040 268 1090 160 1123 118 L 1123 196 C 1080 250 1040 330 990 410 C 890 570 800 700 690 794 Z" fill="#2251FF" opacity=".92"/>
<path d="M600 794 C 790 680 880 500 975 365 C 1045 265 1095 150 1123 100 L 1123 150 C 1088 210 1050 300 1000 380 C 900 545 820 690 720 794 Z" fill="#0F8BF0" opacity=".9"/>
<path d="M640 794 C 820 670 900 490 990 350 C 1050 255 1095 140 1123 86 L 1123 118 C 1092 178 1052 270 1010 345 C 920 505 850 670 770 794 Z" fill="#051C2C" opacity=".85"/>
<path d="M700 794 C 860 660 925 480 1005 345 C 1060 255 1100 160 1123 120 L 1123 132 C 1102 175 1064 262 1016 345 C 940 480 880 650 740 794 Z" fill="#33C3FF" opacity=".8"/>
</svg>"""


def logo_uri():
    p = ROOT / "assets" / "canary_logo.svg"
    return "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


def last_working(d):
    while d.weekday() >= 5: d -= dt.timedelta(days=1)
    return d


def period_text(M):
    a = dparse(M["start"]); b = last_working(dparse(M["end"])) if M.get("end") else dparse(M["win"][1])
    return f"{a.day} to {b.day} {MONTHS[b.month - 1]} {b.year}" if (a.month, a.year) == (b.month, b.year) else f"{a.day} {MONTHS[a.month - 1]} to {b.day} {MONTHS[b.month - 1]} {b.year}"


def build_html(M):
    n, so = M["n"], M["so_far"]; pages = build_pages(M); logo = logo_uri()
    footer_l = f"Source: Jira (PROD), {dlong(M['pull'].date())}"; footer_c = f"Sprint {n} Retrospective{' (so far)' if so else ''} | Engineering, India"
    first = {}
    for i, p in enumerate(pages):
        first.setdefault(p["sec"], i + 3)      # page 1 cover, page 2 contents
    secno = {k: i + 1 for i, k in enumerate(k for k, _ in SECTIONS if k in first)}      # numbers follow the sections that exist, so a left-out section leaves no gap
    total = len(pages) + 2
    cover = f'''<section class="page cover">{RIBBON}{f'<img class="clogo" alt="Canary" src="{logo}">' if logo else ""}{'<span class="sofar">SO FAR, BASED ON THE LATEST JIRA PULL</span>' if so else ""}
      <div class="eb">SPRINT {n}{" (SO FAR)" if so else ""}</div><h1>Sprint Retrospective</h1><div class="rule"></div>
      <div class="meta"><div><small>PERIOD</small><b>{E(period_text(M))}</b></div><div><small>VERTICAL</small><b>Engineering</b></div><div><small>TEAM</small><b>India</b></div></div>
      <p class="based">Based on the Jira pull of {dlong(M["pull"].date())}, {M["pull"].strftime("%I:%M %p").lstrip("0")} IST</p></section>'''
    toc = "".join(f'<div><span class="n">{secno[k]}</span><span class="tl">{E(t)}</span><span class="pg">{first[k]}</span></div>' for k, t in SECTIONS if k in first)
    lg = f'<img class="hlogo" alt="Canary" src="{logo}">' if logo else ""
    chrome = lambda num, cap, title, body, pg, part=(1, 1): f'''<section class="page"><div class="hd"><div class="num">{num}</div><div class="cap">{cap}</div>{f'<div class="part">PART {part[0]} OF {part[1]}</div>' if part[1] > 1 else ""}<div class="ttl">{E(title)}</div>{lg}</div><div class="body">{body}</div><div class="foot"><span>{E(footer_l)}</span><span>{E(footer_c)}</span><span>{pg}</span></div></section>'''
    out = [cover, chrome("", "CONTENTS", "Contents", f'<div class="toch"><span>SECTION</span><span>TITLE</span><span>PAGE</span></div><div class="toc">{toc}</div>', 2)]
    for i, p in enumerate(pages):
        out.append(chrome(secno[p["sec"]], CAPS[p["sec"]], p["title"], p["html"], i + 3, p.get("part", (1, 1))))
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{PRINT_CSP}"><title>Sprint {n} Retrospective</title><style>{CSS}</style></head><body>{"".join(out)}</body></html>', total


PRINT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"      # the printed page runs no script and fetches nothing (the logo is a data: URI); the layout check runs through the browser's own channel, which this does not block


CHECK_JS = r"""() => {
  const out = [], pages = [...document.querySelectorAll('.page')];
  pages.forEach((pg, i) => {
    const pr = pg.getBoundingClientRect(), ft = pg.querySelector('.foot'), ftTop = ft ? ft.getBoundingClientRect().top : pr.bottom;
    const say = m => out.push('page ' + (i + 1) + ': ' + m);
    if (pg.scrollHeight > pg.clientHeight + 1) say('content runs past the bottom of the page');
    pg.querySelectorAll('.body *, .hd *').forEach(e => {
      const cs = getComputedStyle(e); if (cs.display === 'inline') return;
      const r = e.getBoundingClientRect(); if (!r.width && !r.height) return;
      if (e.scrollWidth > e.clientWidth + 1) say('text wider than its box: ' + (e.textContent || '').trim().slice(0, 50));
      if (e.scrollHeight > e.clientHeight + 1 && e.clientHeight > 0 && cs.overflow !== 'visible') say('text taller than its box: ' + (e.textContent || '').trim().slice(0, 50));
    });
    const body = pg.querySelector('.body'); if (body) { const br = body.getBoundingClientRect(); body.querySelectorAll('*').forEach(e => { const r = e.getBoundingClientRect(); if (!r.height) return;
      if (r.bottom > ftTop - 4) say('touches the footer: ' + (e.textContent || '').trim().slice(0, 50));
      if (r.right > pr.right - 55 || r.left < pr.left + 55) say('outside the margins: ' + (e.textContent || '').trim().slice(0, 50)); }); }
    const hd = pg.querySelector('.ttl'); if (hd && hd.scrollHeight > hd.clientHeight + 1) say('headline does not fit');
    const bw = new Set([...pg.querySelectorAll('table.t td')].map(td => getComputedStyle(td).borderBottomWidth)); if (bw.size > 1) say('table borders of different weights: ' + [...bw].join(', '));
    pg.querySelectorAll('table.t').forEach(tb => {
      const rows = [...tb.querySelectorAll('tbody tr')]; if (rows.length && rows[rows.length - 1].classList.contains('grp') && rows.length > 1) say('a group header row is the last row of the page');
      const cols = {}; rows.filter(r => !r.classList.contains('grp')).forEach(r => [...r.children].forEach((td, i) => { const k = Math.round(td.getBoundingClientRect().left) + '|' + getComputedStyle(td).textAlign; (cols[i] = cols[i] || new Set()).add(k); }));
      Object.entries(cols).forEach(([i, set]) => { if (set.size > 1) say('column ' + (+i + 1) + ' is not aligned the same on every row'); });
      const heads = [...tb.querySelectorAll('thead th')]; rows.forEach(r => [...r.children].forEach((td, i) => { if (heads[i] && Math.abs(td.getBoundingClientRect().left - heads[i].getBoundingClientRect().left) > 1) say('a cell does not line up with its column header'); }));
    });
    pg.querySelectorAll('.nb').forEach(e => { if (e.getClientRects().length > 1) say('a short code is broken across lines: ' + e.textContent); });
    const boxes = [], w = document.createTreeWalker(pg, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const t = w.currentNode; if (!t.textContent.trim()) continue; const rg = document.createRange(); rg.selectNodeContents(t); const rs = [...rg.getClientRects()].filter(r => r.width > 1 && r.height > 1); if (rs.length) boxes.push({ t: t.textContent.trim().slice(0, 40), rs }); if (rs.length > 1 && /^\S{1,12}$/.test(t.textContent.trim())) say('a short word or number is broken across lines: ' + t.textContent.trim()); }
    for (let a = 0; a < boxes.length; a++) for (let b = a + 1; b < boxes.length; b++) for (const x of boxes[a].rs) for (const y of boxes[b].rs) {
      const ox = Math.min(x.right, y.right) - Math.max(x.left, y.left), oy = Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top);
      if (ox > 2 && oy > 3) say('text over text: "' + boxes[a].t + '" and "' + boxes[b].t + '"');
    }
  });
  return [...new Set(out)];
}"""


def text_problems(html_text):
    """House number and wording rules, measured on the page text: plurals agree, hours carry at most one decimal, numbers of 1,000 and more carry a comma,
    and a table that runs over several pages never leaves a page with a single row."""
    out = []
    for i, pg in enumerate(re.findall(r'<section class="page.*?</section>', html_text, flags=re.S), 1):
        t = re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", " ", pg, flags=re.S)); t = re.sub(r"\s+", " ", html.unescape(t))
        say = lambda m: out.append(f"page {i}: {m}")
        for m in re.finditer(r"(?<![\w.-])1 (tasks|hours|user stories|story points|themes|open tasks|committed tasks)\b", t): say("plural after 1: " + m.group(0))
        for m in re.finditer(r"(?<![\w.(-])(0|[2-9]|\d{2,}) (task|hour|user story|story point|theme|open task|committed task)(?![\w-])", t): say("singular after " + m.group(1) + ": " + m.group(0))
        for m in re.finditer(r"(?<![\w-])\d+\.\d{2,}(?![\d-])", t): say("more than one decimal: " + m.group(0))
        for m in re.finditer(r"(?<![\w.,-])\d{4,}(?:\.\d)?(?= ?(h|hours|hour)\b)", t): say("thousands without a comma: " + m.group(0))
        for m in re.finditer(r"(?<![\w.,-])\d{4,}(?:\.\d)?(?=</b><small>)", pg): say("thousands without a comma: " + m.group(0))
    pages = re.findall(r'<section class="page">.*?</section>', html_text, flags=re.S)
    for i, pg in enumerate(pages):
        part = re.search(r'<div class="part">PART (\d+) OF (\d+)</div>', pg)
        ttl = lambda x: (re.search(r'<div class="ttl">(.*?)</div>', x) or [None, ""])[1]
        cont = (i > 0 and ttl(pages[i - 1]) == ttl(pg)) or (i + 1 < len(pages) and ttl(pages[i + 1]) == ttl(pg))      # only a table that really runs over (same title on a neighbour) can leave one row alone; two tables of one section are not a continuation
        if part and cont and "<tbody>" in pg:
            n_rows = len(re.findall(r'<tr class="">', pg.split("<tbody>", 1)[1]))
            if n_rows < 2: out.append(f"page {i + 2}: a continued table page holds a single row")
    return out


def render(html_text, out_pdf):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ch = os.environ.get("RETRO_CHANNEL")
        tries = [dict(channel=ch)] if ch else [dict(), dict(channel="chrome")]
        b = None; err = None
        for kw in tries:
            try: b = p.chromium.launch(headless=True, **kw); break
            except Exception as e: err = e
        if not b: raise SystemExit(f"No Chromium to print with: {err}")
        pg = b.new_page(viewport={"width": 1123, "height": 794}); pg.set_content(html_text); pg.emulate_media(media="print"); pg.wait_for_timeout(200)
        problems = pg.evaluate(CHECK_JS) + text_problems(html_text)
        if out_pdf: pg.pdf(path=str(out_pdf), prefer_css_page_size=True, print_background=True)
        b.close()
    return problems


def all_keys(D):
    """Every ticket key the saved lists (hand-kept corrections, board memory, backlog list, coverage) could bring into a retrospective."""
    L, Dc = (lambda v: v if isinstance(v, list) else []), (lambda v: v if isinstance(v, dict) else {})
    ks = set()
    for sp in Dc(D.get("planned")).values():
        sp = Dc(sp)
        for m in L(sp.get("missing")):
            if isinstance(m, dict): ks.add(m.get("key")); ks.update(t.get("k") for t in L(m.get("tasks")) if isinstance(t, dict))
        ks.update(L(sp.get("stories")))
    ks.update(r.get("k") for r in L(Dc(D.get("memory")).get("rows")) if isinstance(r, dict))
    for i in L(Dc(D.get("backlog")).get("items")):
        if isinstance(i, dict): ks.add(i.get("k")); ks.update(t.get("k") for t in L(i.get("tasks")) if isinstance(t, dict))
    for sp in Dc(Dc(D.get("coverage")).get("sprints")).values():
        ks.update(x.get("k") for x in L(Dc(sp).get("stories")) if isinstance(x, dict))
    return {k for k in ks if isinstance(k, str) and re.fullmatch(r"[A-Z]+-\d+", k)}


def drop_keys(D, gone):
    """Remove tickets that no longer exist in Jira from every saved list (25 Dec 2026: Sprint 25's retrospective listed PROD-4039 and its three tasks, deleted in Jira, as failures)."""
    L, Dc = (lambda v: v if isinstance(v, list) else []), (lambda v: v if isinstance(v, dict) else {})
    n = 0
    for sp in Dc(D.get("planned")).values():
        sp = Dc(sp)
        if "missing" in sp:
            before = sum(1 + len(L(m.get("tasks"))) for m in L(sp["missing"]) if isinstance(m, dict))
            sp["missing"] = [dict(m, tasks=[t for t in L(m.get("tasks")) if isinstance(t, dict) and t.get("k") not in gone]) for m in L(sp["missing"]) if isinstance(m, dict) and m.get("key") not in gone]
            n += before - sum(1 + len(m["tasks"]) for m in sp["missing"])
        if "stories" in sp: sp["stories"] = [k for k in L(sp["stories"]) if k not in gone]
        for f in ("reasons", "closed_at_end", "status_at_end"):
            if isinstance(sp.get(f), dict): sp[f] = {k: v for k, v in sp[f].items() if k not in gone}
    mem = Dc(D.get("memory"))
    if "rows" in mem: mem["rows"] = [r for r in L(mem["rows"]) if not (isinstance(r, dict) and r.get("k") in gone)]
    bk = Dc(D.get("backlog"))
    if "items" in bk: bk["items"] = [dict(i, tasks=[t for t in L(i.get("tasks")) if isinstance(t, dict) and t.get("k") not in gone]) for i in L(bk["items"]) if isinstance(i, dict) and i.get("k") not in gone]
    for sp in Dc(Dc(D.get("coverage")).get("sprints")).values():
        if isinstance(sp, dict) and "stories" in sp: sp["stories"] = [x for x in L(sp["stories"]) if not (isinstance(x, dict) and x.get("k") in gone)]
    return n


def live_found(keys, search=None):
    """The keys Jira still has, asked live in batches. Any failure raises: a retrospective must never be built on an unchecked list."""
    if search is None:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); import refresh; search = refresh.search
    ks, found = sorted(keys), set()
    for i in range(0, len(ks), 80):
        for x in search("key in (%s)" % ",".join(ks[i:i + 80]), ["summary"]): found.add(x["key"])
    return found


def verify_live(D, search=None):
    """Check every key in the saved lists against Jira now and drop the ones Jira no longer has. Returns the dropped keys."""
    keys = all_keys(D); found = live_found(keys, search) if keys else set()
    gone = keys - found; drop_keys(D, gone)
    return sorted(gone)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--sprint"); ap.add_argument("--by", default="")
    ap.add_argument("--out-dir", default=str(DATA / "retrospectives")); ap.add_argument("--html-only"); ap.add_argument("--delete"); ap.add_argument("--keep", action="store_true"); ap.add_argument("--data", default=str(DATA)); ap.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv); out = pathlib.Path(a.out_dir); idx = out / "index.json"
    def read_index():
        try: return json.loads(idx.read_text())
        except Exception: return {"files": []}
    if a.delete:
        if not re.fullmatch(r"Sprint\d{1,3}_Retrospective_\d{8}(?:_\d{4})?\.pdf", a.delete): raise SystemExit("Bad file name")
        ix = read_index(); ix["files"] = [f for f in ix.get("files", []) if f.get("id") != a.delete]
        (out / a.delete).unlink(missing_ok=True); out.mkdir(parents=True, exist_ok=True); idx.write_text(json.dumps(ix, indent=1)); print("deleted", a.delete); return 0
    D = load_data(a.data)
    if a.verify:      # the Generate run asks Jira itself: tickets that no longer exist are dropped, and an unreachable Jira stops the run (nothing is built on an unchecked list)
        gone = verify_live(D); print("Checked against Jira now;", len(gone), "saved ticket(s) no longer exist and were left out:", ", ".join(gone) or "none")
    M = model(D, a.sprint); text, total = build_html(M)
    if a.html_only: pathlib.Path(a.html_only).write_text(text); print("html", total, "pages"); return 0
    today = dt.datetime.now(IST).strftime("%Y%m%d_%H%M"); name = f"Sprint{M['n']}_Retrospective_{today}.pdf"; out.mkdir(parents=True, exist_ok=True)
    problems = render(text, out / name)
    if problems:
        print("LAYOUT PROBLEMS:"); [print(" -", x) for x in problems]
        if not a.keep: (out / name).unlink(missing_ok=True)
        return 1
    ix = read_index(); ix["files"] = [f for f in ix.get("files", []) if f.get("id") != name]
    ix["files"].append({"id": name, "sprint": M["sprint"], "by": a.by or "", "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "size": (out / name).stat().st_size, "soFar": M["so_far"], "pull": (D["meta"] or {}).get("refreshedAt") or ""})
    ix["files"].sort(key=lambda f: f["at"], reverse=True); idx.write_text(json.dumps(ix, indent=1)); print("wrote", name, total, "pages"); return 0


if __name__ == "__main__":
    sys.exit(main())
