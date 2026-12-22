"""Pull Sprint data from Jira (REST) and write data/map.json, data/burndown.json, data/meta.json, data/runs.json.
Credentials: JIRA_BASE, JIRA_EMAIL, JIRA_TOKEN from the environment, or from a .env file (../.env or ./.env).
Run: python3 scripts/refresh.py            (stdlib only)"""
import base64, collections, datetime as dt, http.client, json, os, pathlib, re, socket, sys, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SPRINT_IDS = {"S16": 1059, "S17": 1060, "S18": 1093, "S19": 1126, "S20": 1159, "S21": 1160, "S22": 1193, "S23": 1194, "S24": 1195}
# working window per sprint for the burndown: Mon to Fri, 11:00 to 19:00 IST, 8 h a day; capacity = working days x 8 h (Sprint Planning is the first day and carries none)
WIN = {"S16": ("2026-06-21", "2026-07-06"), "S17": ("2026-07-07", "2026-07-21"), "S19": ("2026-08-24", "2026-09-07"), "S20": ("2026-09-08", "2026-09-21"),
       "S21": ("2026-09-28", "2026-10-09"), "S22": ("2026-10-12", "2026-10-23"), "S23": ("2026-10-26", "2026-11-06"), "S24": ("2026-11-11", "2026-11-20")}
# Sprint 20 ends Mon 21 Sep: Tue 8 to Mon 21 Sep is its ten working days (22 Sep would make 11, so the capacity facts said 11 days in a 10 day sprint)
SPRINT_START = {"S24": "2026-11-09"}         # real sprint start, used to split time logged in earlier sprints; sprints the board adds later take it from the board


class FromSprint:
    """A rule by sprint number, so a new sprint on the board is picked up without editing this file."""
    def __init__(self, n): self.n = n
    def __contains__(self, k): return isinstance(k, str) and k[:1] == "S" and k[1:].isdigit() and int(k[1:]) >= self.n


def end_day(end):
    """The last working day of a sprint, in IST. Jira's end is a moment: an end before the working day starts (11:00 AM IST) means the sprint finished the day before
    (Sprint 26 ends 30 Dec 05:30 IST, so its last day is Tue 29 Dec and it has 9 capacity days, 72 h a person)."""
    t = dt.datetime.strptime(end, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST)
    d = t.date() - dt.timedelta(1) if t.hour < 11 else t.date()
    while d.weekday() > 4: d -= dt.timedelta(1)
    return d.isoformat()


def tenth_working_day(start):
    """A sprint is ten working days counted from its start date: Sprint Planning on the first, then nine capacity days. Starting the sprint in Jira late in the day
    (Sprint 26 was started at 5:27 PM IST on 16 Dec and ends 30 Dec 5:27 PM IST) must not add an eleventh working day."""
    d = dt.datetime.strptime(start, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date(); n = 0
    while True:
        if d.weekday() < 5:
            n += 1
            if n == 10: return d.isoformat()
        d += dt.timedelta(1)


def after_planning(start):
    """Sprint Planning takes the first working day of a sprint and carries no capacity, so work starts on the second working day (9 capacity days, 72 h per person, in a 10 day sprint).
    Sprints up to Sprint 24 are fixed in WIN below (Sprint 24 had two planning days); every sprint the board adds later follows this one day rule."""
    d = dt.date.fromisoformat(start[:10])
    while d.weekday() > 4: d += dt.timedelta(1)          # a start on a weekend counts from Monday
    d += dt.timedelta(1)
    while d.weekday() > 4: d += dt.timedelta(1)
    return d.isoformat()

SHOW_BD = FromSprint(20)                      # sprints shown in the dashboard (Sprint 20 and every later one): status history is read for these
DESC_SPRINTS = FromSprint(22)                 # descriptions refreshed for these sprints (older ones are kept)
ROLLOVER_SPRINTS = FromSprint(24)                # hours rule: task hours = original estimate minus time logged before the sprint start
BOARD = 243
FIELDS = ["summary", "status", "assignee", "issuetype", "parent", "timeoriginalestimate", "worklog", "customfield_10044", "customfield_10020", "created", "updated", "statuscategorychangedate", "labels", "reporter", "duedate", "timespent", "issuelinks"]
EXTRA_FIELDS = ["attachment", "comment"]       # names of attached files and the comment history, shown in the ticket drawer (names only, no files are stored)
# What counts as closed (Chetan, 13 Nov 2026):
TASK_DONE = {"Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Fixed", "Done", "Invalid", "Deferred"}   # tasks: every sub-task type and any top-level Task, Bug or New Feature
STORY_DONE = {"Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"}                                                                                 # user stories
EPIC_DONE = {"Done"}                                                                                                                 # epics: the Epic workflow has no Deployed status, Done is its only closing status
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CUR = {}                                       # issues read per sprint in this pull


def load_env():
    e = dict(os.environ)
    for p in (ROOT / ".env", ROOT.parent / ".env"):
        if p.exists():
            for l in p.read_text().splitlines():
                if "=" in l and not l.lstrip().startswith("#"):
                    k, v = l.strip().split("=", 1)
                    e.setdefault(k, v.strip("\"'"))
    return e


ENV = load_env()
STAMP = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # one stamp for this pull: written into map.json and meta.json so the page can check they belong together
BASE = ENV.get("JIRA_BASE", "").rstrip("/")


def api(path, body=None, method=None):
    auth = base64.b64encode(f"{ENV['JIRA_EMAIL']}:{ENV['JIRA_TOKEN']}".encode()).decode()
    for attempt in range(6):
        req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None,
                                     {"Authorization": "Basic " + auth, "Content-Type": "application/json", "Accept": "application/json"}, method=method)
        try:
            return json.load(urllib.request.urlopen(req, timeout=120))
        except urllib.error.HTTPError as ex:
            if ex.code in (429, 500, 502, 503, 504) and attempt < 5:
                time.sleep(int(ex.headers.get("Retry-After", 3 * (attempt + 1))))
                continue
            raise
        except (urllib.error.URLError, socket.timeout, ConnectionError, http.client.HTTPException) as ex:      # a dropped connection or a timeout is retried like a busy Jira (HTTPError is a URLError, but it is handled above)
            if attempt < 5:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def fix_status(x):
    """Jira names the new status DEPLOYED TO TEST in capitals; the dashboard writes it Deployed to Test, in the status and in the change log."""
    st = ((x.get("fields") or {}).get("status") or {})
    if str(st.get("name", "")).upper() == "DEPLOYED TO TEST": st["name"] = "Deployed to Test"
    for h in (x.get("changelog") or {}).get("histories", []):
        for it in h.get("items", []):
            if it.get("field") == "status":
                for k in ("fromString", "toString"):
                    if str(it.get(k) or "").upper() == "DEPLOYED TO TEST": it[k] = "Deployed to Test"
    return x


def full_changelog(x):
    """Jira's search returns at most 40 change log entries per ticket (the newest). A busy ticket has more, and the oldest ones hold its first sprint and status moves, so the rest is read from the ticket's own change log (paged)."""
    cl = x.get("changelog") or {}
    have = cl.get("histories") or []
    if not x.get("key") or cl.get("total", 0) <= len(have): return x
    got, at = [], 0
    while True:
        pg = api(f"/rest/api/3/issue/{x['key']}/changelog?startAt={at}&maxResults=100")
        vals = pg.get("values", [])
        got += vals; at += len(vals)
        if pg.get("isLast", True) or not vals: break
    if len(got) >= len(have): cl["histories"] = got
    return x


def search(jql, fields, expand=None):
    out, tok = [], None
    while True:
        body = {"jql": jql, "fields": fields, "maxResults": 100}
        if expand:
            body["expand"] = expand
        if tok:
            body["nextPageToken"] = tok
        d = api("/rest/api/3/search/jql", body)
        out += [fix_status(full_changelog(x)) for x in d.get("issues", [])]
        tok = d.get("nextPageToken")
        if d.get("isLast", True) or not tok:
            return out


SEEN_LOGS, SCANNED = set(), set()     # worklog ids and issue ids read in this pull, for the check against Jira's own worklog feed


WL_CACHE = {}       # every worklog list is read from Jira once per pull, even when two parts of the pull need it


def full_worklogs(x):
    w = x["fields"].get("worklog") or {}
    wl = w.get("worklogs", [])
    if w.get("total", 0) > len(wl):
        if x["key"] not in WL_CACHE: WL_CACHE[x["key"]] = api(f"/rest/api/3/issue/{x['key']}/worklog?maxResults=1000").get("worklogs", [])
        wl = WL_CACHE[x["key"]]
    SCANNED.add(str(x.get("id", ""))); SEEN_LOGS.update(str(l["id"]) for l in wl)
    return wl


def missing_logs(minutes=20):
    """Worklogs Jira changed in the last few minutes, on issues this pull read, that the pull did not see. Returns (missing ids, newest worklog time or None).
    Jira's worklog feed is the source of truth: if it lists a log the pull missed, the pull read Jira too early and is repeated."""
    since = int((time.time() - minutes * 60) * 1000)
    ids = [str(v["worklogId"]) for v in api(f"/rest/api/3/worklog/updated?since={since}").get("values", [])]
    if not ids: return [], None
    rows = api("/rest/api/3/worklog/list", {"ids": [int(i) for i in ids]})
    mine = [l for l in rows if str(l.get("issueId")) in SCANNED]
    newest = max((l.get("updated") or l.get("created") for l in mine), default=None)
    return [str(l["id"]) for l in mine if str(l["id"]) not in SEEN_LOGS], newest


def first(a):
    return a["displayName"].split()[0] if a else None


def clean(s):
    s = re.sub(r"^(User Story|Epic):\s*", "", s or "")
    return re.sub(r"\s*--\s*Sprint\s*\d+(\s+Backlog)?\s*$", "", s).strip()


def adf_md(n, depth=0):
    if n is None:
        return ""
    if isinstance(n, str):
        return n
    t = n.get("type")
    kids = lambda sep="": sep.join(adf_md(c, depth) for c in n.get("content", []))
    if t == "text":
        s = n.get("text", "")
        for m in n.get("marks", []):
            if m["type"] == "strong": s = f"**{s}**"
            elif m["type"] == "code": s = f"`{s}`"
            elif m["type"] == "link": s = f"[{s}]({m['attrs'].get('href', '')})"
        return s
    if t == "paragraph": return kids() + "\n\n"
    if t == "heading": return "#" * min(6, n["attrs"].get("level", 2)) + " " + kids() + "\n\n"
    if t == "hardBreak": return "\n"
    if t in ("bulletList", "orderedList"):
        return "".join(("- " if t == "bulletList" else f"{i + 1}. ") + adf_md(li, depth + 1).strip() + "\n" for i, li in enumerate(n.get("content", []))) + "\n"
    if t == "listItem": return kids()
    if t == "taskList": return "".join("- " + adf_md(li, depth + 1).strip() + "\n" for li in n.get("content", [])) + "\n"      # Jira checklists (acceptance criteria): one line each, never glued together
    if t == "taskItem": return kids()
    if t == "codeBlock": return "```\n" + kids() + "\n```\n\n"
    if t in ("table", "tableRow"): return kids("\n" if t == "table" else " | ") + ("\n" if t == "table" else "")
    if t in ("tableCell", "tableHeader"): return kids().strip()
    if t in ("mention", "emoji", "inlineCard", "status"):
        a = n.get("attrs", {}); return a.get("text") or a.get("url") or a.get("shortName") or ""
    return kids()


def log_date(l):
    """Date (IST) a worklog belongs to. Jira writes `started` in the API user's own zone (US Eastern, -0500), so the raw text date can be a day off."""
    try: return ist_date(l["started"])
    except Exception: return l["started"][:10]


def ist_date(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat()


def is_story_like(x):
    """User stories and epics close only when deployed; every other ticket type is a task: Sub-task, Story sub-task, Bug sub-task, New Feature sub-task, and top-level Task, Bug or New Feature."""
    return (not x["fields"]["issuetype"].get("subtask")) and x["fields"]["issuetype"]["name"] in ("Story", "Epic")


DOC_LABEL = "documentationtask"   # Jira labels cannot contain spaces: documentation-task, documentation_task and DocumentationTask all match (19 Nov 2026)


def doc_task(x):
    """A ticket carrying the label documentation-task: an audit or report. It closes at Done like any other task; the label only says what kind of work it was."""
    return any(re.sub(r"[\s_-]", "", str(l)).lower() == DOC_LABEL for l in (x["fields"].get("labels") or []))


def done_set(x):
    """Statuses that close a ticket (Chetan, 17 Dec 2026). A user story is finished only at Done or Deployed (Test, UAT or Prod). Done means the work needed no deployment;
    a task with the label documentation-task closes at Done too (an audit or report). Technical Review and In Documentation never close anything. An epic closes at Done."""
    if is_story_like(x): return EPIC_DONE if x["fields"]["issuetype"]["name"] == "Epic" else STORY_DONE
    return TASK_DONE


def finished(x):
    return x["fields"]["status"]["name"] in done_set(x)


def done_date(x):
    """Date (IST) the ticket entered its current closed state; None while it is still open."""
    if not finished(x):
        return None
    ds, since = done_set(x), None
    for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
        for it in h.get("items", []):
            if it.get("field") == "status":
                if it.get("toString") in ds: since = since or h["created"]
                else: since = None
    f = x["fields"]
    try:
        return ist_date(since or f.get("statuscategorychangedate") or f["updated"])
    except Exception:
        return (since or f.get("statuscategorychangedate") or f["updated"])[:10]


def extras(x):
    f = x["fields"]
    att = [a["filename"] for a in (f.get("attachment") or [])]
    cms = []
    for c in ((f.get("comment") or {}).get("comments") or [])[-10:]:
        txt = adf_md(c.get("body")).strip() if isinstance(c.get("body"), dict) else str(c.get("body") or "")
        cms.append({"a": (c.get("author") or {}).get("displayName", "Unknown"), "at": c.get("created", ""), "t": txt[:800]})
    return {"att": att, "cm": cms} if (att or cms) else None


def infox(x):
    """What the ticket panel shows besides the description: reporter, labels, due date, original estimate and time logged in Jira (raw, in hours), and linked work items."""
    f = x["fields"]; lk = []
    for l in (f.get("issuelinks") or [])[:12]:
        t = l.get("type") or {}
        if l.get("outwardIssue"): how, o = t.get("outward") or "relates to", l["outwardIssue"]
        elif l.get("inwardIssue"): how, o = t.get("inward") or "relates to", l["inwardIssue"]
        else: continue
        of = o.get("fields") or {}
        lk.append({"t": how, "k": o.get("key"), "s": (of.get("summary") or "")[:140], "st": (of.get("status") or {}).get("name", "")})
    rp = f.get("reporter") or {}
    return {"rp": rp.get("displayName"), "lb": [str(l) for l in (f.get("labels") or [])], "du": f.get("duedate"),
            "oe": round((f.get("timeoriginalestimate") or 0) / 3600, 2), "lg": round((f.get("timespent") or 0) / 3600, 2), "lk": lk}


def scope_names():
    """The Jira space and board these tickets live in, as Jira names them (falls back to the known names if a call fails)."""
    out = {"space": "Product Development", "spaceKey": "PROD", "board": "PROD board", "boardId": 243}
    try: out["space"] = api("/rest/api/3/project/PROD").get("name") or out["space"]
    except Exception: pass
    try: out["board"] = api("/rest/agile/1.0/board/243").get("name") or out["board"]
    except Exception: pass
    return out


def week_days(a, b):
    d, e = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    return [d + dt.timedelta(i) for i in range((e - d).days + 1) if (d + dt.timedelta(i)).weekday() < 5]


ACTIVE = set()       # ids of the sprints Jira still lists as active: work logged after their end date still counts, because the work is not closed in Jira yet
SPANS = []          # real start, end and name of every sprint on the board, read in this pull


def sprint_label(date_str):
    started = [x for x in sorted(SPANS) if x[0] <= date_str]      # the board's own dates first (the latest sprint that has started; days between two sprints belong to the earlier one); the two week rule below is only a fallback
    if started: return started[-1][2]
    starts = [("S22", "2026-10-12"), ("S23", "2026-10-26"), ("S24", "2026-11-09"), ("S25", "2026-11-30")]
    n, s = 25, dt.date.fromisoformat("2026-11-30")
    while s < dt.date.fromisoformat(date_str):
        n += 1; s += dt.timedelta(14); starts.append((f"S{n}", s.isoformat()))
    lab = ""
    for k, s in starts:
        if s <= date_str: lab = k
    return lab.replace("S", "Sprint ")


def split_logs(worklogs, start, end, active, cut=None):
    """Splits a ticket's time logs by their date (IST): before the sprint start (pre), counted for the sprint (inwin) and left out (late hours).
    Time belongs to the sprint its ticket is in, not to the sprint that happens to be running on the day it was logged: a sprint Jira still lists as active
    counts every log to date, so work that is finished and logged is never shown as pending. When the ticket also sits in a later sprint (it was carried over),
    logs from that sprint's start (cut) belong to the later sprint, so no hour is counted twice."""
    pre, inwin, late = 0.0, [], 0.0
    for l in worklogs:
        d = log_date(l); h = l["timeSpentSeconds"] / 3600
        if d < start: pre += h
        elif cut and d >= cut: late += h
        elif d <= end or active: inwin.append((d, h, first(l["author"])))
        else: late += h
    return pre, inwin, late


def moved_on_logs(start, end, in_sprint):
    """[(date, hours, person)] logged between start and end on tickets that are not in this sprint any more because they moved to a later one.
    Jira keeps no Sprint history for a ticket that was moved without a change-log entry, so the move is placed where the later sprint begins:
    a log dated before that start belongs to the sprint it was worked in, a log dated from then on to the later sprint (which already counts it)."""
    out = []
    for x in search('project = PROD AND issuetype != Epic AND worklogDate >= "%s" AND worklogDate <= "%s" ORDER BY key' % (start, end), FIELDS + ["subtasks"]):
        f = x["fields"]
        if x["key"] in in_sprint or f.get("subtasks") or not f.get("assignee"): continue
        starts = []
        for sp in f.get("customfield_10020") or []:
            try: starts.append(dt.datetime.strptime(sp["startDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat())
            except Exception: pass
        if not starts or min(starts) <= end: continue                   # only a ticket whose every sprint starts after this one is over
        for l in full_worklogs(x):
            d = log_date(l)
            if start <= d <= end and d < min(starts): out.append((d, l["timeSpentSeconds"] / 3600, first(f["assignee"])))
    return out


def later_start(sprint_field, start):
    """Start date (IST) of the earliest sprint on the ticket that begins after this sprint's start, or None."""
    out = []
    for sp in sprint_field or []:
        try:
            d = dt.datetime.strptime(sp["startDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat()
        except Exception:
            continue
        if d > start: out.append(d)
    return min(out) if out else None


LAST_FIXED = max(int(k[1:]) for k in SPRINT_IDS)


def board_sprints(sprints, names):
    """Adds every sprint named "Sprint N" (after the last one in SPRINT_IDS) that the board lists as active, future or closed, with or without dates, so a new sprint shows the moment it is created (a sprint without dates has no burndown window until its dates are set)."""
    try:
        at = 0
        while True:
            pg = api(f"/rest/agile/1.0/board/{BOARD}/sprint?state=active,future,closed&startAt={at}&maxResults=50")      # closed too: a sprint must not vanish the day it is completed in Jira
            for sp in pg.get("values", []):
                m = re.match(r"\s*Sprint\s+(\d+)\s*$", sp["name"])
                if m and int(m.group(1)) > LAST_FIXED and f"S{m.group(1)}" not in sprints:      # Sprint 16 to 24 are listed in SPRINT_IDS; older closed sprints stay out
                    k = f"S{m.group(1)}"; sprints[k] = sp["id"]; names[k] = {"id": k, "name": f"Sprint {m.group(1)}", "r": ""}
                    if sp.get("startDate") and sp.get("endDate"): WIN[k] = (after_planning(sp["startDate"]), min(end_day(sp["endDate"]), tenth_working_day(sp["startDate"])))      # a sprint without dates has no burndown window until its dates are set
            if pg.get("isLast", True) or not pg.get("values"): break
            at += 50
    except Exception as ex:
        print("board lookup skipped:", ex)


def main():
    me = api("/rest/api/3/myself")           # a bad or revoked token fails here (Jira would otherwise return empty results)
    print("signed in as", me.get("displayName"))
    old = json.loads((DATA / "map.json").read_text())
    sprints = {k: v for k, v in SPRINT_IDS.items()}
    names = {s["id"]: s for s in old["sprints"]}
    board_sprints(sprints, names)
    spdates = {}; SPANS.clear(); ACTIVE.clear()
    try:   # real start and end of every sprint, from the board
        at = 0
        while True:
            pg = api(f"/rest/agile/1.0/board/{BOARD}/sprint?state=active,future,closed&startAt={at}&maxResults=50")
            for sp in pg.get("values", []):
                if sp.get("state") == "active": ACTIVE.add(sp["id"])
                if sp.get("startDate") and sp.get("endDate"):
                    mm = re.match(r"\s*Sprint\s+(\d+)\s*$", sp["name"])
                    if mm: SPANS.append((dt.datetime.strptime(sp["startDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat(), dt.datetime.strptime(sp["endDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat(), "Sprint " + mm.group(1)))
                    spdates[sp["id"]] = (dt.datetime.strptime(sp["startDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat(),
                                         dt.datetime.strptime(sp["endDate"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(IST).date().isoformat())
            if pg.get("isLast", True) or not pg.get("values"): break
            at += 50
    except Exception as ex:
        print("sprint dates skipped:", ex)
    for k_, sid_ in sprints.items():
        if sid_ in spdates: SPRINT_START.setdefault(k_, spdates[sid_][0])
    extra, info = {}, {}
    keys = sorted(sprints, key=lambda k: int(k[1:]))
    stories, epics, desc = {}, {}, {}
    bd = {}
    total = 0
    for sk in keys:
        sid = sprints[sk]
        fields = FIELDS + (["description"] if sk in DESC_SPRINTS else []) + (EXTRA_FIELDS if sk in SHOW_BD else [])
        iss = {x["key"]: x for x in search(f"project = PROD AND sprint = {sid} AND issuetype != Epic ORDER BY key", fields, "changelog" if sk in SHOW_BD else None)}
        total += len(iss); CUR[sk] = len(iss)
        parents = {(x["fields"].get("parent") or {}).get("key") for x in iss.values()}
        # ---------- burndown
        if sk in WIN:
            st, en = WIN[sk]; ss = min(st, SPRINT_START.get(sk, st))      # one start for the chart window and the log split: Sprint 22 was started in Jira on 16 Oct but worked from 12 Oct, so its first days keep their logs
            ppl = collections.defaultdict(lambda: {"E": 0.0, "logs": collections.defaultdict(float), "burn": collections.defaultdict(float), "moved": collections.defaultdict(float), "over": 0.0})
            tl = []; late_list = []
            audit = {"noEstimate": [], "unassigned": [], "overrun": [], "afterWindow": 0.0}
            sl = [{"k": k, "a": first(x["fields"].get("assignee")), "d": done_date(x)} for k, x in sorted(iss.items()) if sk in SHOW_BD and is_story_like(x)]
            for k, x in iss.items():
                if k in parents:
                    continue
                f = x["fields"]
                wls = full_worklogs(x); cut = later_start(f.get("customfield_10020"), max(ss, SPRINT_START.get(sk, ss)));      # a later sprint starts after this sprint's own Jira start (Sprint 22 itself starts on the board after its window opens)
                pre, inwin, late = split_logs(wls, ss, en, sid in ACTIVE, cut)
                audit["afterWindow"] += late
                for l in wls:                                    # time logged after the sprint's last working day (the end the chart shows): listed on the page with the day it was logged
                    if log_date(l) > en and not (cut and log_date(l) >= cut): late_list.append({"k": k, "a": first(l["author"]), "d": log_date(l), "h": round(l["timeSpentSeconds"] / 3600, 2), "c": sid in ACTIVE})
                raw = (f.get("timeoriginalestimate") or 0) / 3600
                e_ = max(0.0, raw - pre) if sk in ROLLOVER_SPRINTS else raw      # the rollover rule (minus time logged before the start) applies from Sprint 24, as on the Map and Capacity pages
                if not f.get("assignee"):
                    audit["unassigned"].append({"k": k, "e": round(e_, 2)}); continue      # no owner, so no person line: listed under Data checks
                if not raw: audit["noEstimate"].append(k)
                who = first(f["assignee"]); left = e_; lg = 0.0
                for d, h, au in sorted(inwin):
                    ppl[who]["logs"][d] += h; lg += h                 # time logged: counted for the ticket's owner (sub-task assignee) and log date, like its estimate, burn and overrun, so a person's row adds up
                    cr = min(h, left); left -= cr                     # burn: hours that reduce this task's estimate; hours beyond the estimate do not reduce other tasks
                    ppl[who]["burn"][d] += cr
                if lg > e_ + 0.005:
                    ppl[who]["over"] += lg - e_; audit["overrun"].append({"k": k, "a": who, "e": round(e_, 2), "l": round(lg, 2)})
                ppl[who]["E"] += e_
                if sk in SHOW_BD: tl.append({"k": k, "a": who, "e": round(e_, 2), "d": done_date(x), "ty": x["fields"]["issuetype"]["name"], **({"y": 1} if is_story_like(x) else {})})
            if sk in SHOW_BD:      # time logged in this sprint's window on tickets that have since moved to a later sprint: before the move it belongs here, after it to the later sprint (Chetan, 21 Dec 2026)
                for d, h, who in moved_on_logs(ss, en, set(iss)):
                    ppl[who]["moved"][d] += h                     # also kept apart, so the page can say how much of Logged is time on tickets that moved on
                    ppl[who]["logs"][d] += h                      # shown as time logged only: the ticket's estimate stays with the sprint it sits in now, so remaining estimate and over estimate do not change
            eks = sorted({(x["fields"].get("parent") or {}).get("key") for x in iss.values() if not x["fields"]["issuetype"].get("subtask")
                          and ((x["fields"].get("parent") or {}).get("fields", {}).get("issuetype", {}).get("name") == "Epic")}) if sk in SHOW_BD else []
            el_ = [{"k": e["key"], "a": first(e["fields"].get("assignee")), "d": done_date(e)} for e in (search("key in (%s)" % ",".join(eks), ["summary", "assignee", "status", "issuetype", "created", "updated", "statuscategorychangedate"], "changelog") if eks else [])]
            sd = spdates.get(sid, (ss, en))
            bd[sk] = {"name": names.get(sk, {}).get("name", sk.replace("S", "Sprint ")), "win": [st, en], "start": sd[0], "end": sd[1], "tasks": sorted(tl, key=lambda r: r["k"]), "stories": sl, "epics": sorted(el_, key=lambda r: r["k"]),
                      "audit": {**audit, "afterWindow": round(audit["afterWindow"], 2)}, "lateLogs": sorted(late_list, key=lambda x: (x["d"], x["a"], x["k"])),
                      "people": {p: {"E": round(v["E"], 2), "logs": {d: round(h, 2) for d, h in sorted(v["logs"].items())}, "burn": {d: round(h, 2) for d, h in sorted(v["burn"].items())}, "over": round(v["over"], 2), **({"moved": {d: round(h, 2) for d, h in sorted(v["moved"].items())}} if v["moved"] else {})} for p, v in ppl.items() if v["E"] > 0 or v["logs"]}}
            if sk not in ("S24", "S25"): bd[sk]["note"] = "Shows only work still attached to the sprint in Jira; tasks moved out at closure are not included."
        else:
            bd[sk] = {"name": names.get(sk, {}).get("name", sk.replace("S", "Sprint ")), "win": None, "people": {}}
        # ---------- map: stories and their tasks in this sprint
        subs = [x for x in iss.values() if x["fields"]["issuetype"].get("subtask")]
        tops = {k: x for k, x in iss.items() if not x["fields"]["issuetype"].get("subtask")}
        need = {x["fields"]["parent"]["key"] for x in subs if x["fields"].get("parent")} - set(tops)
        if need:
            for x in search("key in (%s)" % ",".join(sorted(need)), [f for f in fields if f != "worklog"]):
                tops[x["key"]] = x
        for k, x in tops.items():
            f = x["fields"]; par = f.get("parent") or {}
            ep = par.get("key") if (par.get("fields", {}).get("issuetype", {}).get("name") == "Epic") else None
            tasks = []
            for s in sorted((y for y in subs if (y["fields"].get("parent") or {}).get("key") == k), key=lambda y: y["key"]):
                sf = s["fields"]; oe = (sf.get("timeoriginalestimate") or 0) / 3600; pre = 0.0
                if sk in ROLLOVER_SPRINTS:
                    pre = sum(l["timeSpentSeconds"] / 3600 for l in full_worklogs(s) if log_date(l) < SPRINT_START.get(sk, "0000"))
                    oe = max(0.0, oe - pre)
                tasks.append({"key": s["key"], "t": sf["summary"], "a": first(sf.get("assignee")), "h": round(oe, 2), "s": sf["status"]["name"], "ty": sf["issuetype"]["name"],
                              **({"lp": round(pre, 2)} if pre > 0.004 else {})})      # lp: hours logged before this sprint started, so the ticket panel's time bar uses the same sprint figure as its estimate
                if sk in DESC_SPRINTS and sf.get("description"): desc[s["key"]] = adf_md(sf["description"]).strip()
                if sk in SHOW_BD and extras(s): extra[s["key"]] = extras(s)
                info[s["key"]] = infox(s)
            own = round((f.get("timeoriginalestimate") or 0) / 3600, 2) if not tasks else 0
            sp = f.get("customfield_10044")
            stories[k] = {"key": k, "title": clean(f["summary"]), "epic": ep, "sprint": sk, "a": first(f.get("assignee")), "sp": int(sp) if sp else None, "own": own, "s": f["status"]["name"], "tasks": tasks}
            if ep:
                epics.setdefault(ep, {"key": ep, "title": clean(par["fields"]["summary"]), "a": None})
            if sk in DESC_SPRINTS and f.get("description"): desc[k] = adf_md(f["description"]).strip()
            if sk in SHOW_BD and extras(x): extra[k] = extras(x)
            info[k] = infox(x)
    if total < 200 or not any(s['sprint'] in SHOW_BD for s in stories.values()):
        raise RuntimeError(f"Jira returned too little data ({total} issues); data files left unchanged")
    # epics: assignee and description
    if epics:
        for x in search("key in (%s)" % ",".join(sorted(epics)), ["summary", "assignee", "status", "description", "reporter", "labels", "duedate", "issuelinks"] + EXTRA_FIELDS):
            info[x["key"]] = infox(x)
            epics[x["key"]].update({"title": clean(x["fields"]["summary"]), "a": first(x["fields"].get("assignee")), "s": x["fields"]["status"]["name"]})
            if x["fields"].get("description"): desc[x["key"]] = adf_md(x["fields"]["description"]).strip()
            if extras(x): extra[x["key"]] = extras(x)
    for s in old["stories"]:                   # backlog / next-sprint cards are kept as they were
        if s["sprint"] == "NEXT" and s["key"] not in stories:
            stories[s["key"]] = s
            if s.get("epic") and s["epic"] not in epics:
                e = next((e for e in old["epics"] if e["key"] == s["epic"]), None)
                if e: epics[e["key"]] = e
    for e in old["epics"]:
        if e["key"] not in epics and any(s.get("epic") == e["key"] for s in stories.values()): epics[e["key"]] = e
    merged_desc = {k: v for k, v in old["desc"].items() if k in stories or k in epics or any(k == t["key"] for s in stories.values() for t in s["tasks"])}
    merged_desc.update(desc)
    link_sprints(info)
    sp_list = [names[k] if k in names else {"id": k, "name": k.replace("S", "Sprint "), "r": ""} for k in keys] + [names.get("NEXT", {"id": "NEXT", "name": "Sprint 25 and backlog", "r": "To be planned"})]
    out = {"sprints": sp_list, "epics": sorted(epics.values(), key=lambda e: e["key"]), "stories": sorted(stories.values(), key=lambda s: (s["sprint"], s["key"])), "desc": merged_desc}
    keep = {k: v for k, v in (old.get("extra") or {}).items() if k in stories or k in epics or any(k == tk["key"] for s in stories.values() for tk in s["tasks"])}
    keep.update(extra); out["extra"] = keep
    ik = {k: v for k, v in (old.get("info") or {}).items() if k in stories or k in epics or any(k == tk["key"] for s in stories.values() for tk in s["tasks"])}
    ik.update(info); out["info"] = ik
    out["scope"] = scope_names()
    out["asOf"] = STAMP
    for v in bd.values(): v["asOf"] = STAMP          # the page checks map, burndown and meta carry the same stamp before it says "Data refreshed"
    (DATA / "map.json").write_text(json.dumps(out, separators=(",", ":")))
    (DATA / "burndown.json").write_text(json.dumps(bd, separators=(",", ":")))
    return total

BACKLOG_FROM = 20                    # Backlog section: work that left Sprint 20 or any later sprint without being finished
MISMOVE_H = 2                         # hours: a sprint added and removed again within this time was a mistake put right (a real re-plan, such as PROD-3767 leaving Sprint 26 after 16 h, is longer)
BL_CLOSED = set()      # since 17 Dec 2026 Technical Review and In Documentation do not finish anything, so those tickets are listed like any other open work
BL_FIELDS = ["summary", "status", "assignee", "issuetype", "parent", "timeoriginalestimate", "timespent", "customfield_10044", "customfield_10020", "labels", "created"]


def link_sprints(info):
    """Each linked work item shows where it is: the active or coming sprint it sits in, read live from Jira, so a ticket in Sprint 26 whose Jira status is Backlog is never mistaken for a backlog ticket."""
    keys = sorted({l["k"] for i in info.values() for l in i.get("lk", []) if l.get("k")})
    where = {}
    for j in range(0, len(keys), 60):
        try:
            for x in search("key in (%s)" % ",".join(keys[j:j + 60]), ["customfield_10020"]):
                where[x["key"]] = ", ".join("Sprint %d" % n for n in sorted({sprint_no(sp.get("name")) for sp in (x["fields"].get("customfield_10020") or []) if sp.get("state") in ("active", "future")} - {None}))
        except Exception as e:
            print("link sprints skipped:", e)
    for i in info.values():
        for l in i.get("lk", []):
            if l.get("k") in where: l["sp"] = where[l["k"]]


def sprint_no(name):
    m = re.search(r"Sprint\s+(\d+)", name or "")
    return int(m.group(1)) if m else None


def shift(when, days):
    """A Jira timestamp moved on by a number of days, in the same format."""
    t = dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", when.replace("Z", "+00:00"))) + dt.timedelta(days=days)
    return t.isoformat()


def ist_date_any(s):
    """IST date of a Jira timestamp in either form (issue fields use 2026-11-23T11:12:00.000+0530, the sprint field 2026-11-23T05:42:00.000Z)."""
    try: return dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", s.replace("Z", "+00:00"))).astimezone(IST).date().isoformat()
    except Exception: return ""


def began(start, when):
    """True when a change made at `when` happened on or after the planned start of a sprint (both are Jira timestamps)."""
    try:
        f = lambda v: dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", v.replace("Z", "+00:00")))
        return bool(start) and f(when) >= f(start)
    except Exception:
        return False


def build_backlog():
    """data/backlog.json: user stories (and stand-alone tasks) that were in Sprint 20 or later, left it unfinished and are still open.
    The sprint field of an issue loses its history when the sprint is cleared, so the history is read from the change log (JQL 'Sprint was in')."""
    ids, names, starts, at = {}, {}, {}, 0
    while True:
        pg = api(f"/rest/agile/1.0/board/{BOARD}/sprint?state=active,future,closed&startAt={at}&maxResults=50")
        for sp in pg.get("values", []):
            n = sprint_no(sp.get("name"))
            if n is not None and n >= BACKLOG_FROM: ids[sp["id"]] = n; names[n] = sp.get("state")
            if n is not None and sp.get("startDate"): starts[n] = sp["startDate"]
        if pg.get("isLast", True) or not pg.get("values"): break
        at += 50
    if not ids: raise RuntimeError("no sprints found for the backlog list")
    for n in range(BACKLOG_FROM, max(names) + 1): names.setdefault(n, "closed")      # Sprint 20 and 21 are not on this board: they are closed
    ign_p = DATA / "backlog_ignore.json"
    ign = json.loads(ign_p.read_text()) if ign_p.exists() else {}
    ignore, exclude = set(ign.get("sprint25", [])), set(ign.get("exclude", []))   # ignore: issues that sat in Sprint 25 by mistake and were cleared on 11 Dec 2026; exclude: tickets that are not shown at all
    # Jira's "Sprint was in" search returns nothing on this site, so every open top-level ticket created since Sprint 20 started is read with its change log
    # only statuses that finish every ticket type are left out here; finished(x) decides the rest per type (Jira files In Documentation under Done, yet it is open work)
    jql = 'project = PROD AND issuetype in standardIssueTypes() AND issuetype != Epic AND status not in (Done, "DEPLOYED TO TEST", "Deployed to UAT", "Deployed to Prod") AND created >= 2026-08-24'
    top = [x for x in search(jql, BL_FIELDS, "changelog") if not x["fields"]["issuetype"].get("subtask")]
    keys = [x["key"] for x in top]
    subs = []
    for i in range(0, len(keys), 60):
        subs += search("parent in (%s)" % ",".join(keys[i:i + 60]), BL_FIELDS)
    by_par = {}
    for y in subs: by_par.setdefault((y["fields"].get("parent") or {}).get("key"), []).append(y)
    epic_keys = sorted({(x["fields"].get("parent") or {}).get("key") for x in top} - {None})
    epic_t = {}
    for i in range(0, len(epic_keys), 60):
        for e in search("key in (%s)" % ",".join(epic_keys[i:i + 60]), ["summary", "status"]):
            epic_t[e["key"]] = clean(e["fields"]["summary"])
    items = []
    for x in top:
        f, k = x["fields"], x["key"]
        cur = {sprint_no(sp["name"]) for sp in (f.get("customfield_10020") or []) if sp.get("state") in ("active", "future")} - {None}
        added, last = {}, None                            # walk the Sprint changes in time order
        for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
            for it in h.get("items", []):
                if it.get("field") != "Sprint": continue
                before = {sprint_no(n) for n in (it.get("fromString") or "").split(",")} - {None}
                after = {sprint_no(n) for n in (it.get("toString") or "").split(",")} - {None}
                for n in after - before: added[n] = h["created"]
                for n in before - after:
                    if n < BACKLOG_FROM or (names.get(n) == "future" and not began(starts.get(n), h["created"])): continue
                    if added.get(n) and not began(shift(added[n], MISMOVE_H / 24), h["created"]): continue      # added and taken out again within two hours: a mis-move put right, not work leaving the sprint (PROD-3269: 9 minutes in Sprint 20 on 15 Sep)          # a sprint that never started is only re-planning; Jira can still call a sprint future after its planned start date has passed (nobody pressed Start), and then a removal is a real move
                    if k in ignore and ist_date(h["created"]) == "2026-12-11":               # the clean-up of Sprint 25: the date and Sprint 25 itself are not the real move
                        if n != 25: last = (n, "")
                    else: last = (n, ist_date(h["created"]))
        if not cur:                                       # in no active or coming sprint but still holding closed sprints (Complete sprint leaves them on the ticket): it left the last of them
            done_sp = [(sprint_no(sp["name"]), sp.get("completeDate") or sp.get("endDate")) for sp in (f.get("customfield_10020") or []) if sp.get("state") == "closed"]
            done_sp = [(n, d) for n, d in done_sp if n is not None and n >= BACKLOG_FROM]
            if done_sp:
                n, d = max(done_sp, key=lambda v: v[0])
                if not last or n > last[0]: last = (n, ist_date_any(d) if d else "")
        if not last:
            m = re.search(r"--\s*Sprint\s+(\d+)\s+Backlog\s*$", f["summary"])
            if m and int(m.group(1)) >= BACKLOG_FROM: last = (int(m.group(1)), ist_date(f["created"]))
        if not last: continue
        left_no, left_on = last
        if left_no in cur and len(cur) == 1: continue      # back in the sprint it left: not a backlog item
        kids = by_par.get(k, [])
        opens = [y for y in kids if not finished(y) and y['fields']['status']['name'] not in BL_CLOSED]
        if kids and not opens: continue                   # every task is closed: nothing left to do
        if finished(x) or k in exclude or f["status"]["name"] in BL_CLOSED: continue
        def hrs(y):
            oe = (y["fields"].get("timeoriginalestimate") or 0) / 3600; lg = (y["fields"].get("timespent") or 0) / 3600
            return round(oe, 2), round(lg, 2), round(max(0.0, oe - lg), 2)
        tasks = [{"k": y["key"], "t": clean(y["fields"]["summary"]), "a": first(y["fields"].get("assignee")), "s": y["fields"]["status"]["name"], "h": hrs(y)[0], "l": hrs(y)[1], "r": hrs(y)[2]} for y in sorted(opens, key=lambda y: y["key"])]
        if not kids: oe, lg, rem = hrs(x)
        else: oe, lg, rem = [round(sum(t[c] for t in tasks), 2) for c in ("h", "l", "r")]
        par = (f.get("parent") or {}).get("key"); sp = f.get("customfield_10044")
        items.append({"k": k, "t": clean(f["summary"]), "ty": f["issuetype"]["name"], "ep": par, "epT": epic_t.get(par, ""), "a": first(f.get("assignee")), "sp": int(sp) if sp else None,
                      "s": f["status"]["name"], "cr": ist_date(f["created"]), "lab": f.get("labels") or [], "left": left_no, "leftOn": left_on, "now": sorted(cur), "tasks": tasks, "nt": len(tasks), "eo": oe, "lg": lg, "rem": rem})
    items.sort(key=lambda i: (-i["left"], i["k"]))
    (DATA / "backlog.json").write_text(json.dumps({"asOf": STAMP, "from": BACKLOG_FROM, "sprints": {str(n): st for n, st in sorted(names.items())}, "items": items}, separators=(",", ":")))
    return len(items)



PULL_SLOTS = [(10, 50), (18, 50)]      # the two daily slots, IST (GitHub crons 20 5 and 20 13 UTC, and the cron-job.org timer)


def scheduled_pull_done_recently(now=None):
    """The timetable tries each slot three times (GitHub can drop or delay a run); once one scheduled pull has worked since the current slot began, the retries stand down.
    The slot is the latest one that began (10 minutes of slack for an early timer), so a retry that GitHub delays by hours finds the slot already pulled and does not become a third scheduled pull of the day."""
    p = DATA / "runs.json"
    if not p.exists(): return False
    now = now or dt.datetime.now(dt.timezone.utc)
    ist = now.astimezone(IST)
    slots = [ist.replace(hour=h, minute=m, second=0, microsecond=0) + dt.timedelta(days=d) for d in (-1, 0) for h, m in PULL_SLOTS]
    begun = [x for x in slots if x - dt.timedelta(minutes=10) <= ist]
    since = (max(begun) - dt.timedelta(minutes=10)) if begun else ist - dt.timedelta(hours=24)
    for r in json.loads(p.read_text()):
        if r.get("trigger") == "schedule" and r.get("ok") and dt.datetime.fromisoformat(r["at"].replace("Z", "+00:00")) >= since: return True
    return False


def is_scheduled():
    """A pull is a scheduled pull when GitHub's own schedule started it, or when the cron-job.org timer did (the relay passes source=cron-job.org only inside a slot window)."""
    return ENV.get("GITHUB_EVENT_NAME") == "schedule" or (ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and ENV.get("PULL_SOURCE") == "cron-job.org")


LATEST_LOG = [None]


def record(ok, issues, err=""):
    now = dt.datetime.now(dt.timezone.utc)
    ist = (now + dt.timedelta(hours=5, minutes=30)).date().isoformat()
    trig = "schedule" if is_scheduled() else "manual"
    by = "Scheduler" if trig == "schedule" else (ENV.get("GITHUB_ACTOR") or "Local run")
    rec = {"at": STAMP if ok else now.strftime("%Y-%m-%dT%H:%M:%SZ"), "trigger": trig, "ok": ok, "issues": issues, "sprint": sprint_label(ist), "by": by}
    if err: rec["error"] = err[:200]
    p = DATA / "runs.json"
    runs = json.loads(p.read_text()) if p.exists() else []
    runs.append(rec)
    p.write_text(json.dumps(runs[-2000:], separators=(",", ":")))
    if ok:
        (DATA / "meta.json").write_text(json.dumps({"refreshedAt": rec["at"], "trigger": trig, "issues": issues, "sprint": rec["sprint"], "sprintIssues": CUR.get(rec["sprint"].replace("Sprint ", "S")), "by": by, "latestLogAt": LATEST_LOG[0]}))


if __name__ == "__main__":
    if not all(ENV.get(k) for k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN")):
        sys.exit("Missing JIRA_BASE, JIRA_EMAIL or JIRA_TOKEN")
    if ENV.get("GITHUB_EVENT_NAME") == "schedule" and scheduled_pull_done_recently():      # only GitHub's own retries stand down; a run started through the relay (a click, or the cron-job.org timer that a click may have joined) always reads Jira
        print("skipped: this slot already has a scheduled pull"); sys.exit(0)
    try:
        n = main(); newest, tries = None, 0
        for tries in range(3):               # safety net: repeat the pull while Jira's worklog feed lists a log this pull did not see
            try: miss, newest = missing_logs()
            except Exception as ex: print("worklog check skipped:", ex); break
            if not miss: break
            print("pull missed", len(miss), "worklog(s); reading Jira again"); time.sleep(15); SEEN_LOGS.clear(); SCANNED.clear(); WL_CACHE.clear(); n = main()
    except Exception as ex:
        record(False, None, str(ex)); raise
    try: print('backlog list:', build_backlog(), 'items')
    except Exception as ex: print('backlog list skipped:', ex)      # never stops the main pull
    LATEST_LOG[0] = newest; record(True, n)
    print("refreshed, issues pulled:", n)
