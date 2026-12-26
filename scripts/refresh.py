"""Pull Sprint data from Jira (REST) and write data/map.json, data/burndown.json, data/meta.json, data/runs.json.
Credentials: JIRA_BASE, JIRA_EMAIL, JIRA_TOKEN from the environment, or from a .env file (../.env or ./.env).
Run: python3 scripts/refresh.py            (stdlib only)"""
import base64, collections, concurrent.futures, copy, datetime as dt, gzip, hashlib, http.client, json, os, pathlib, re, socket, sys, threading, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ["DASH_DATA_DIR"]) if os.environ.get("DASH_DATA_DIR") else ROOT / "data"      # the Vercel pull (scripts/vercel_pull.py, 25 Dec 2026) runs this file on a read-only disk and points it at a folder under /tmp; GitHub Actions and a laptop keep data/
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tech_docs as TD      # noqa: E402  (safe link labels: no share keys in the public data files)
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


def jdt(s):
    """A Jira date and time in any of the forms Jira writes (with or without milliseconds, Z or +0530 or +05:30), as an aware datetime. Raises ValueError on text that is not a date."""
    t = dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", str(s).strip().replace("Z", "+00:00")))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def jday(s):
    """IST date (yyyy-mm-dd) of a Jira date and time."""
    return jdt(s).astimezone(IST).date().isoformat()


def scrub(o):
    """Every string in a data file loses the query string and fragment of any link it holds (claude.ai artifact share keys ?sk=..., sharing tokens): the data files are public."""
    if isinstance(o, str): return TD.strip_urls(o)
    if isinstance(o, list): return [scrub(v) for v in o]
    if isinstance(o, dict): return {k: scrub(v) for k, v in o.items()}
    return o


def dump(path, obj):
    path.write_text(json.dumps(scrub(obj), separators=(",", ":")))


safe_names = TD.safe_names


def end_day(end):
    """The last working day of a sprint, in IST. Jira's end is a moment: an end before the working day starts (11:00 AM IST) means the sprint finished the day before
    (Sprint 26 ends 30 Dec 05:30 IST, so its last day is Tue 29 Dec and it has 9 capacity days, 72 h a person)."""
    t = jdt(end).astimezone(IST)
    d = t.date() - dt.timedelta(1) if t.hour < 11 else t.date()
    while d.weekday() > 4: d -= dt.timedelta(1)
    return d.isoformat()


def tenth_working_day(start):
    """A sprint is ten working days counted from its start date: Sprint Planning on the first, then nine capacity days. Starting the sprint in Jira late in the day
    (Sprint 26 was started at 5:27 PM IST on 16 Dec and ends 30 Dec 5:27 PM IST) must not add an eleventh working day."""
    d = jdt(start).astimezone(IST).date(); n = 0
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
COV, COV_EPICS, LOGGED = {}, {}, {}           # per sprint: stories with their tasks, epics seen, hours logged per ticket (kept for data/story_coverage.json, so worklogs are not read twice)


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


JIRA_PAR = max(1, min(8, int(ENV.get("JIRA_PARALLEL") or 5)))      # Jira requests in flight at once (24 Dec 2026: 5 by default; a 429 still waits for Retry-After)
API_SEM = threading.BoundedSemaphore(JIRA_PAR)


def pmap(fn, items, n=None):
    """fn over items on a few threads, results in the same order as items. Only the HTTP call itself holds one of the JIRA_PAR slots, so nested pmap calls never deadlock."""
    items = list(items)
    if len(items) <= 1: return [fn(i) for i in items]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(n or JIRA_PAR, len(items))) as ex:
        return list(ex.map(fn, items))


def api(path, body=None, method=None):
    auth = base64.b64encode(f"{ENV['JIRA_EMAIL']}:{ENV['JIRA_TOKEN']}".encode()).decode()
    for attempt in range(6):
        req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None,
                                     {"Authorization": "Basic " + auth, "Content-Type": "application/json", "Accept": "application/json"}, method=method)
        try:
            with API_SEM: return json.load(urllib.request.urlopen(req, timeout=120))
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
        out += pmap(lambda x: fix_status(full_changelog(x)), d.get("issues", []))      # busy tickets' change logs are read on a few threads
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
    return jday(s)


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
    """Date (IST) the ticket FIRST reached a closed status of its type; None while it is still open.
    A ticket closed in time and later walked through open statuses to another closed status (for example a sub-task Done on one day, later walked Done > Backlog > ... > DEPLOYED TO TEST; note: PROD-4040's sub-tasks first closed on 17 Dec, after Sprint 25 ended, per the Jira change log)
    keeps its first closed date, so it stays delivered in the sprint where it was finished (Chetan, 23 Dec 2026). Never closed in the change log: the last status change date."""
    if not finished(x):
        return None
    ds, since = {d.upper() for d in done_set(x)}, None      # compared in capitals: the change log writes DEPLOYED TO TEST
    for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
        for it in h.get("items", []):
            if it.get("field") == "status" and str(it.get("toString") or "").upper() in ds:
                since = since or h["created"]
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


ACTIVE = set()       # ids of the sprints Jira still lists as active (only for the 'This sprint has ended' note): logs after a sprint's end count whether it is active or closed (Chetan, 23 Dec 2026)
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
    Time belongs to the sprint its ticket is in, not to the sprint that happens to be running on the day it was logged: a sprint, active or closed in Jira,
    counts every log to date, so work that is finished and logged is never shown as pending. When the ticket also sits in a later sprint (it was carried over),
    logs from that sprint's start (cut) belong to the later sprint, so no hour is counted twice. `active` no longer changes the split (23 Dec 2026: a closed sprint
    counts its late logs too); it stays in the signature for the callers and tests."""
    pre, inwin, late = 0.0, [], 0.0
    for l in worklogs:
        d = log_date(l); h = l["timeSpentSeconds"] / 3600
        if d < start: pre += h
        elif cut and d >= cut: late += h
        else: inwin.append((d, h, first(l["author"])))      # time belongs to the ticket's sprint, also after its end and also once Jira closed it (Chetan, 17 and 23 Dec 2026)
    return pre, inwin, late


def moved_on_logs(start, end, in_sprint, found=None):
    """[(date, hours, person)] logged between start and end on tickets that are not in this sprint any more because they moved to a later one.
    Jira keeps no Sprint history for a ticket that was moved without a change-log entry, so the move is placed where the later sprint begins:
    a log dated before that start belongs to the sprint it was worked in, a log dated from then on to the later sprint (which already counts it)."""
    out = []
    for x in (found if found is not None else search(window_jql(start, end), FIELDS + ["subtasks"])):
        f = x["fields"]
        if x["key"] in in_sprint or f.get("subtasks"): continue
        sps = [sp for sp in (f.get("customfield_10020") or []) if isinstance(sp, dict)]
        if not sps: continue                                            # in no sprint now: it went to the backlog, not to a later sprint
        starts = []
        for sp in sps:
            try: starts.append(jday(sp["startDate"]))
            except Exception: pass                                      # a sprint with no dates yet (a future sprint) begins after this one, so it counts as later
        if starts and min(starts) <= end: continue                      # only a ticket whose every sprint starts after this one is over
        for l in full_worklogs(x):
            d = log_date(l)
            if start <= d <= end and (not starts or d < min(starts)):
                who = first(f.get("assignee")) or first(l.get("author"))      # no owner: the person who logged it (24 Dec 2026)
                if who and (f.get("assignee") or who in TEAM): out.append((d, l["timeSpentSeconds"] / 3600, who))
    return out


def home_sprint(cands, last_log, starts):
    """A ticket Jira lists in several sprints (PROD-4040: delivered in Sprint 25, then moved to Sprint 27) belongs to the sprint in which its assignee last
    logged time: the latest of its sprints that had started by that day. With no time logged it stays in its latest sprint (Chetan, 23 Dec 2026)."""
    order = sorted(cands, key=lambda k: int(k[1:]))
    if not last_log: return order[-1]
    began = [k for k in order if starts.get(k) and starts[k] <= last_log]
    return began[-1] if began else order[0]


def drop_from_earlier(bd, key, home, cands, logged):
    """QA2-01 (26 Dec 2026): a ticket whose home is a later sprint (SUP-49: Sprint 25 and Sprint 27, home Sprint 27) is not an open task of the earlier sprint's burndown.
    It leaves that sprint's task list and its estimate leaves the owner's estimate. A ticket with hours logged inside the earlier sprint stays there, so a person's row still adds up (logged = burn + over + moved + free)."""
    for sk in cands:
        if sk == home: continue
        b = bd.get(sk)
        if not b or not b.get("tasks"): continue
        t = next((x for x in b["tasks"] if x["k"] == key), None)
        if not t or (logged.get(sk) or {}).get(key): continue
        b["tasks"] = [x for x in b["tasks"] if x["k"] != key]
        p = (b.get("people") or {}).get(t.get("a"))
        if p: p["E"] = round(max(0.0, p["E"] - (t.get("e") or 0)), 2)
        au = b.get("audit") or {}
        for name in ("noEstimate",):
            if key in (au.get(name) or []): au[name] = [x for x in au[name] if x != key]
        au["overrun"] = [x for x in au.get("overrun") or [] if x.get("k") != key]


CAND, LASTLOG = {}, {}      # story key -> {sprint: map row}; story key -> the last day its assignees logged time


def later_start(sprint_field, start):
    """Start date (IST) of the earliest sprint on the ticket that begins after this sprint's start, or None."""
    out = []
    for sp in sprint_field or []:
        try:
            d = jday(sp["startDate"])
        except Exception:
            continue
        if d > start: out.append(d)
    return min(out) if out else None


LAST_FIXED = max(int(k[1:]) for k in SPRINT_IDS)


def add_board_sprint(sp, sprints, names):
    m = re.match(r"\s*Sprint\s+(\d+)\s*$", str(sp.get("name") or ""))
    if m and int(m.group(1)) > LAST_FIXED and f"S{m.group(1)}" not in sprints:      # Sprint 16 to 24 are listed in SPRINT_IDS; older closed sprints stay out
        k = f"S{m.group(1)}"; sprints[k] = sp["id"]; names[k] = {"id": k, "name": f"Sprint {m.group(1)}", "r": ""}
        if sp.get("startDate") and sp.get("endDate"):      # a sprint without dates has no burndown window until its dates are set
            st, en = after_planning(sp["startDate"]), min(end_day(sp["endDate"]), tenth_working_day(sp["startDate"]))
            if st <= en: WIN[k] = (st, en)
            else: print(f"Sprint {m.group(1)}: no burndown window, its end ({en}) is before its first working day after planning ({st})")      # never a reversed window


def board_sprints(sprints, names, vals=None):
    """Adds every sprint named "Sprint N" (after the last one in SPRINT_IDS) that the board lists as active, future or closed, with or without dates, so a new sprint shows the moment it is created (a sprint without dates has no burndown window until its dates are set)."""
    try:
        for sp in (board_values() if vals is None else vals):      # closed too: a sprint must not vanish the day it is completed in Jira
            try: add_board_sprint(sp, sprints, names)
            except Exception as ex: print("board sprint skipped:", (sp or {}).get("name") if isinstance(sp, dict) else sp, ex)      # one odd sprint never hides the sprints after it
    except Exception as ex:
        print("board lookup skipped:", ex)


TEAM = {"Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek"}      # the India team (Chetan, 24 Dec 2026): hours logged by anyone else never count
CACHE = pathlib.Path(os.environ["DASH_CACHE_FILE"]) if os.environ.get("DASH_CACHE_FILE") else ROOT / ".cache" / "jira_raw.json.gz"      # (the Vercel pull keeps it in the private Blob store and passes a /tmp path)
# the previous pull's Jira reads, sprint by sprint (kept by GitHub Actions' cache between runs, never committed, never published)
CACHE_V = 3
REUSE = {"reused": [], "read": [], "why": "full"}      # what this pull did, for the log and for runs.json


def code_hash():
    """The cache is only valid for the same code: a change to the fields or rules in this file forces a full read."""
    return hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]


def board_values():
    """Every sprint on the board (active, future, closed), read once per pull."""
    out, at = [], 0
    while True:
        pg = api(f"/rest/agile/1.0/board/{BOARD}/sprint?state=active,future,closed&startAt={at}&maxResults=50")
        out += [v for v in pg.get("values", []) if isinstance(v, dict)]
        if pg.get("isLast", True) or not pg.get("values"): break
        at += 50
    return out


def board_fp(vals):
    """What the cache depends on besides the tickets: the board's sprints with their names, states and dates (completing or renaming a sprint changes it)."""
    return hashlib.sha256(json.dumps(sorted([[v.get("id"), v.get("name"), v.get("state"), v.get("startDate"), v.get("endDate"), v.get("completeDate")] for v in vals], key=str)).encode()).hexdigest()[:16]


def sprint_fields(sk):
    return FIELDS + (["description"] if sk in DESC_SPRINTS else []) + (EXTRA_FIELDS if sk in SHOW_BD else [])


def sprint_jql(sid):
    """Every ticket in the sprint, whatever its Jira project (SUP-49 is a SUP ticket worked in PROD sprints, 24 Dec 2026)."""
    return f"sprint = {sid} AND issuetype != Epic ORDER BY key"


def window_jql(start, end):
    """Jira reads worklogDate in the API user's zone (US Eastern), so a log made on the sprint's first morning in India (9:05 AM IST = 10:35 PM the day before in New York) is dated the day before.
    The search asks one day more on each side; the IST date of every log decides afterwards (24 Dec 2026)."""
    d = lambda s, n: (dt.date.fromisoformat(s) + dt.timedelta(n)).isoformat()
    return 'project = PROD AND issuetype != Epic AND worklogDate >= "%s" AND worklogDate <= "%s" ORDER BY key' % (d(start, -1), d(end, 1))


def more_worklogs(xs):
    """{key: every worklog} for the tickets whose search result holds only the first page of their worklogs, read on a few threads."""
    need = [x["key"] for x in xs if (x["fields"].get("worklog") or {}).get("total", 0) > len((x["fields"].get("worklog") or {}).get("worklogs", []))]
    return dict(zip(need, pmap(lambda k: api(f"/rest/api/3/issue/{k}/worklog?maxResults=1000").get("worklogs", []), need)))


def fetch_sprint(sk, sid, win):
    """Every Jira read one sprint needs, as one bundle: its tickets, the parents of its sub-tasks, its epics, the tickets with time logged in its window, and the full worklogs.
    The processing below reads only this bundle, so a bundle kept from the previous pull gives exactly the same numbers as a new read."""
    fields = sprint_fields(sk)
    iss = search(sprint_jql(sid), fields, "changelog" if sk in SHOW_BD else None)
    subs = [x for x in iss if x["fields"]["issuetype"].get("subtask")]
    tops = {x["key"] for x in iss if not x["fields"]["issuetype"].get("subtask")}
    need = sorted({x["fields"]["parent"]["key"] for x in subs if x["fields"].get("parent")} - tops)
    jobs = {"par": (lambda: search("key in (%s)" % ",".join(need), [f for f in fields if f != "worklog"])) if need else (lambda: [])}
    if win and sk in SHOW_BD:
        eks = sorted({(x["fields"].get("parent") or {}).get("key") for x in iss if not x["fields"]["issuetype"].get("subtask")
                      and ((x["fields"].get("parent") or {}).get("fields", {}).get("issuetype", {}).get("name") == "Epic")})
        jobs["ep"] = (lambda: search("key in (%s)" % ",".join(eks), ["summary", "assignee", "status", "issuetype", "created", "updated", "statuscategorychangedate"], "changelog")) if eks else (lambda: [])
        jobs["mv"] = lambda: search(window_jql(win[0], win[1]), FIELDS + ["subtasks"])
    names = list(jobs)
    got = dict(zip(names, pmap(lambda n: jobs[n](), names)))
    out = {"iss": iss, "par": got.get("par", []), "ep": got.get("ep", []), "mv": got.get("mv", [])}
    out["wl"] = more_worklogs(iss + out["mv"])
    return out


def bundle_keys(b):
    """Keys and ids of every ticket a bundle holds or names: a change to any of them makes the sprint be read again."""
    ks, ids = set(), set()
    for part in ("iss", "par", "ep", "mv"):
        for x in b.get(part, []):
            ks.add(x["key"]); ids.add(str(x.get("id", "")))
            p_ = (x["fields"].get("parent") or {}).get("key")
            if p_: ks.add(p_)
    return sorted(ks), sorted(ids - {""})


def load_cache():
    try:
        return json.loads(gzip.decompress(CACHE.read_bytes()))
    except Exception:
        return None


def save_cache(board, bundles, wins):
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        sp = {}
        for sk, (sid, state, b) in bundles.items():
            ks, ids = bundle_keys(b)
            sp[sk] = {"sid": sid, "state": state, "win": wins.get(sk), "fp": {x["key"]: x["fields"].get("updated") for x in b["iss"]}, "keys": ks, "ids": ids, "bundle": b}
        CACHE.write_bytes(gzip.compress(json.dumps({"v": CACHE_V, "code": code_hash(), "stamp": STAMP, "board": board, "sprints": sp}, separators=(",", ":")).encode(), 6))
    except Exception as ex:
        print("cache not saved:", ex)


def full_pull_wanted():
    """The 10:50 AM IST scheduled pull, a pull started by hand with FULL_PULL=1, and any pull without a usable cache read every sprint again."""
    if ENV.get("FULL_PULL") == "1": return "asked for a full read"
    if is_scheduled() and dt.datetime.now(IST).hour < 15: return "the morning scheduled pull reads everything"
    return ""


def changed_since(prev, sids):
    """Tickets Jira changed since the previous pull (10 minutes of overlap): (issues from JQL, worklogs changed, any worklog deleted)."""
    mins = int((dt.datetime.now(dt.timezone.utc) - jdt(prev["stamp"])).total_seconds() / 60) + 10
    if mins > 3 * 24 * 60: return None
    since = int((jdt(prev["stamp"]).timestamp() - 600) * 1000)
    def issues():
        xs = search(f"updated >= -{mins}m AND (project = PROD OR sprint in ({','.join(str(i) for i in sids)}))", ["customfield_10020", "parent", "worklog", "updated"])
        extra = more_worklogs(xs)
        for x in xs:
            if x["key"] in extra: x["fields"]["worklog"] = {"worklogs": extra[x["key"]], "total": len(extra[x["key"]])}
        return xs
    def logs():
        ids, url = [], f"/rest/api/3/worklog/updated?since={since}"
        while url:
            pg = api(url); ids += [v["worklogId"] for v in pg.get("values", [])]
            url = None if pg.get("lastPage", True) or not pg.get("nextPage") else pg["nextPage"].replace(BASE, "")
        rows = []
        for i in range(0, len(ids), 1000): rows += api("/rest/api/3/worklog/list", {"ids": [int(v) for v in ids[i:i + 1000]]}) or []
        return rows
    xs, rows, gone = pmap(lambda f: f(), [issues, logs, lambda: api(f"/rest/api/3/worklog/deleted?since={since}").get("values", [])], n=3)
    return xs, rows, bool(gone)


def reuse_candidates(prev, sprints, states):
    """Closed sprints the previous pull read. "gone": Sprint 16 to 21 are no longer on the board (Jira answers 404 for them), so they can never be active."""
    if not prev or not isinstance(prev.get("sprints"), dict): return []
    return [sk for sk, sid in sprints.items() if states.get(sid, "gone") in ("closed", "gone") and sk in prev["sprints"] and prev["sprints"][sk].get("sid") == sid]


def plan_reuse(prev, sprints, states, board):
    """Sprint keys whose bundle from the previous pull stands in for a new read. Only CLOSED sprints (or sprints no longer on the board) qualify (active and future sprints are always read),
    and only when nothing in them changed: no ticket of theirs (or a parent, epic or ticket with time in their window) was updated, no worklog dated in their window
    was added or changed, no worklog was deleted, and the sprint still holds exactly the same tickets with the same 'updated' time (this also catches a deleted ticket)."""
    why = full_pull_wanted()
    if why: return set(), why
    if not prev: return set(), "no previous pull to compare with"
    if prev.get("v") != CACHE_V or prev.get("code") != code_hash(): return set(), "the pull code changed"
    if prev.get("board") != board: return set(), "a sprint on the board was added, renamed, started, completed or re-dated"
    cand = reuse_candidates(prev, sprints, states)
    if not cand: return set(), "no closed sprint to keep"
    ch = changed_since(prev, sorted(set(sprints.values())))
    if ch is None: return set(), "the previous pull is too old"
    xs, wrows, deleted = ch
    if deleted: return set(), "a worklog was deleted"
    dirty = set()
    for sk in cand:
        e = prev["sprints"][sk]; keys, ids = set(e["keys"]), set(e["ids"]); sid = e["sid"]
        lo = hi = None
        if e.get("win"):
            lo = (dt.date.fromisoformat(e["win"][0]) - dt.timedelta(1)).isoformat(); hi = (dt.date.fromisoformat(e["win"][1]) + dt.timedelta(1)).isoformat()
        for x in xs:
            f = x["fields"]
            if x["key"] in keys or (f.get("parent") or {}).get("key") in keys or any(isinstance(sp, dict) and sp.get("id") == sid for sp in (f.get("customfield_10020") or [])) \
                    or (lo and any(lo <= log_date(l) <= hi for l in (f.get("worklog") or {}).get("worklogs", []))):
                dirty.add(sk); break
        if sk not in dirty:
            for r in wrows:
                if str(r.get("issueId")) in ids or (lo and r.get("started") and lo <= log_date(r) <= hi): dirty.add(sk); break
    rest = [sk for sk in cand if sk not in dirty]
    fps = pmap(lambda sk: {x["key"]: x["fields"].get("updated") for x in search(f"sprint = {prev['sprints'][sk]['sid']} AND issuetype != Epic", ["updated"])}, rest)      # the fingerprint: keys and 'updated' only, a small answer
    keep = {sk for sk, fp in zip(rest, fps) if fp == prev["sprints"][sk]["fp"]}
    return keep, ""


def sprint_timeline(x):
    """[(time or None, {sprint numbers})]: the sprints a ticket sat in over time, from the Sprint entries of its change log (the state before the first entry is that entry's 'from')."""
    ev = sorted(((h["created"], it) for h in (x.get("changelog") or {}).get("histories", []) for it in h.get("items", []) if it.get("field") == "Sprint"), key=lambda v: jdt(v[0]))
    nums = lambda t: {n for n in (sprint_no(v) for v in (t or "").split(",")) if n is not None}
    if not ev: return [(None, {n for n in (sprint_no(sp.get("name")) for sp in (x["fields"].get("customfield_10020") or []) if isinstance(sp, dict)) if n is not None})]
    return [(None, nums(ev[0][1].get("fromString")))] + [(jdt(t), nums(it.get("toString"))) for t, it in ev]


def at_time(tl, t):
    cur = tl[0][1]
    for when, st in tl[1:]:
        if when <= t: cur = st
    return cur


def parent_periods(x):
    """[(time or None, parent key)] for a sub-task: its parent over time, from the Parent entries of its change log."""
    ev = sorted(((h["created"], it) for h in (x.get("changelog") or {}).get("histories", []) for it in h.get("items", []) if it.get("field") in ("Parent", "IssueParentAssociation")), key=lambda v: jdt(v[0]))
    cur = (x["fields"].get("parent") or {}).get("key")
    if not ev: return [(None, cur)]
    out = [(None, _pkey(ev[0][1], "from"))] + [(jdt(t), _pkey(it, "to")) for t, it in ev]
    for i in range(len(out) - 1, -1, -1):      # a sub-task always has a parent: "no parent" is only the moment of creation, before Jira links it, so it takes the parent linked next
        if not out[i][1] and i + 1 < len(out): out[i] = (out[i][0], out[i + 1][1])
    return out


def window_sprint(d, wins):
    """The sprint whose window a day falls in (from its start until the next sprint starts), for time on a ticket whose sprint at that moment cannot be read
    (a sub-task whose parent at the time was deleted, such as the microservices tasks moved out of PROD-3774 in Sprint 23)."""
    best = None
    for sk, (st, _en) in sorted(wins.items(), key=lambda v: v[1][0]):
        if st <= d: best = sk
    return best


def left_logs(starts, wins):
    """{sprint: [(date, hours, person)]}: time logged on tickets that are in no sprint now (they went to the backlog) while they sat in a sprint (Chetan, 24 Dec 2026).
    The time counts as Logged in the sprint the ticket was in on the day the time was logged (a sub-task follows its parent at that time); the estimate stays with no sprint.
    Only hours logged by the India team count. A log before that sprint started is not counted (like time logged before a sprint starts on its own tickets).
    When the sprint at that moment cannot be read (the parent then was deleted), the sprint whose window holds the day is used."""
    first_day = min(st for st, _ in wins.values()) if wins else None
    if not first_day: return {}
    xs = search('project = PROD AND issuetype != Epic AND sprint is EMPTY AND worklogDate >= "%s" ORDER BY key' % (dt.date.fromisoformat(first_day) - dt.timedelta(1)).isoformat(), FIELDS + ["subtasks"], "changelog")      # one day early: Jira dates logs in US Eastern time
    xs = [x for x in xs if not x["fields"].get("subtasks")]      # a story with sub-tasks: its tasks carry the time
    pk = sorted({k for x in xs if x["fields"]["issuetype"].get("subtask") for _, k in parent_periods(x) if k and KEY_RE.match(k)})
    pars = {}
    for i in range(0, len(pk), 60):
        for y in search("key in (%s)" % ",".join(pk[i:i + 60]), ["customfield_10020", "issuetype"], "changelog"): pars[y["key"]] = y
    wl = more_worklogs(xs); out = {}
    for x in xs:
        f = x["fields"]; own = sprint_timeline(x) if not f["issuetype"].get("subtask") else None
        pp = parent_periods(x) if own is None else None
        for l in (wl.get(x["key"]) or (f.get("worklog") or {}).get("worklogs", [])):
            au = first(l.get("author")); d = log_date(l)
            if au not in TEAM: continue
            t = jdt(l["started"])
            if own is not None: inn = at_time(own, t)
            else:
                par = pp[0][1]
                for when, k in pp[1:]:
                    if when <= t: par = k
                inn = at_time(sprint_timeline(pars[par]), t) if par in pars else None
            if inn is None: sk = window_sprint(d, wins)
            else:
                cands = [n for n in inn if f"S{n}" in starts]
                sk = f"S{max(cands)}" if cands else None
            if not sk or sk not in starts or d < starts[sk]: continue
            who = first(f.get("assignee")) or au
            if who not in TEAM: who = au
            out.setdefault(sk, []).append((d, l["timeSpentSeconds"] / 3600, who))
    return out


def main():
    me = api("/rest/api/3/myself")           # a bad or revoked token fails here (Jira would otherwise return empty results)
    print("signed in as", me.get("displayName"))
    old = json.loads((DATA / "map.json").read_text())
    sprints = {k: v for k, v in SPRINT_IDS.items()}
    names = {s["id"]: s for s in old["sprints"]}
    try: vals = board_values()
    except Exception as ex: vals = []; print("board lookup skipped:", ex)
    board_sprints(sprints, names, vals)
    spdates = {}; SPANS.clear(); ACTIVE.clear(); states = {}
    for sp in vals:      # real start and end of every sprint, from the board
        try:
            states[sp.get("id")] = sp.get("state")
            if sp.get("state") == "active": ACTIVE.add(sp["id"])
            if sp.get("startDate") and sp.get("endDate"):
                a_, b_ = jday(sp["startDate"]), jday(sp["endDate"])
                mm = re.match(r"\s*Sprint\s+(\d+)\s*$", str(sp.get("name") or ""))
                if mm: SPANS.append((a_, b_, "Sprint " + mm.group(1)))
                spdates[sp["id"]] = (a_, b_)
        except Exception as ex: print("sprint dates skipped for", sp.get("name") if isinstance(sp, dict) else sp, ex)      # per sprint, so one odd date never drops the others
    for k_, sid_ in sprints.items():
        if sid_ in spdates: SPRINT_START.setdefault(k_, spdates[sid_][0])
    COV.clear(); COV_EPICS.clear(); LOGGED.clear()
    extra, info = {}, {}
    keys = sorted(sprints, key=lambda k: int(k[1:]))
    wins = {}
    for sk in keys:
        if sk in WIN: st, en = WIN[sk]; ss = min(st, SPRINT_START.get(sk, st)); wins[sk] = (ss, en)      # one start for the chart window and the log split: Sprint 22 was started in Jira on 16 Oct but worked from 12 Oct, so its first days keep their logs
    # ---------- read Jira: closed sprints that did not change come from the previous pull, every other sprint is read again (several at once)
    board = board_fp(vals); prev = load_cache()
    starts_bd = {sk: wins[sk][0] for sk in wins if sk in SHOW_BD}
    cand = set(reuse_candidates(prev, sprints, states)) if not full_pull_wanted() else set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:      # everything that does not wait on the change check starts at once (only JIRA_PAR requests are in flight)
        f_left = pool.submit(left_logs, starts_bd, {sk: wins[sk] for sk in starts_bd})
        f_scope = pool.submit(scope_names)
        futs = {sk: pool.submit(fetch_sprint, sk, sprints[sk], wins.get(sk)) for sk in keys if sk not in cand}      # active, future and new sprints are always read
        try: keep, why = plan_reuse(prev, sprints, states, board)
        except Exception as ex: keep, why = set(), f"change check failed ({ex})"
        keep &= cand
        futs.update({sk: pool.submit(fetch_sprint, sk, sprints[sk], wins.get(sk)) for sk in keys if sk not in futs and sk not in keep})
        got = {sk: f.result() for sk, f in futs.items()}      # a sprint search that fails stops the pull: nothing is written, the old data stays
        left, scope = f_left.result(), f_scope.result()
    todo = [sk for sk in keys if sk not in keep]
    bundles = {sk: (sprints[sk], states.get(sprints[sk]), got[sk] if sk in got else json.loads(json.dumps(prev["sprints"][sk]["bundle"]))) for sk in keys}
    REUSE.update({"reused": sorted(keep, key=lambda k: int(k[1:])), "read": todo, "why": why or ("incremental" if keep else "every closed sprint changed")})
    print("sprints kept from the previous pull:", ", ".join(REUSE["reused"]) or "none", "|", why or "incremental")
    stories, epics, desc = {}, {}, {}
    bd = {}
    total = 0
    for sk in keys:
        sid = sprints[sk]; B = bundles[sk][2]
        WL_CACHE.update(B["wl"])
        fields = sprint_fields(sk)
        iss = {x["key"]: x for x in B["iss"]}
        total += len(iss); CUR[sk] = len(iss)
        parents = {(x["fields"].get("parent") or {}).get("key") for x in iss.values()}
        # ---------- burndown
        if sk in WIN:
            st, en = WIN[sk]; ss = wins[sk][0]
            ppl = collections.defaultdict(lambda: {"E": 0.0, "logs": collections.defaultdict(float), "burn": collections.defaultdict(float), "moved": collections.defaultdict(float), "free": collections.defaultdict(float), "over": 0.0})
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
                LOGGED.setdefault(sk, {})[k] = round(sum(h for _, h, _ in inwin), 2)
                for l in wls:                                    # time logged after the sprint's last working day (the end the chart shows): listed on the page with the day it was logged
                    if log_date(l) > en and not (cut and log_date(l) >= cut): late_list.append({"k": k, "a": first(l["author"]), "d": log_date(l), "h": round(l["timeSpentSeconds"] / 3600, 2), "c": True})
                raw = (f.get("timeoriginalestimate") or 0) / 3600
                e_ = max(0.0, raw - pre) if sk in ROLLOVER_SPRINTS else raw      # the rollover rule (minus time logged before the start) applies from Sprint 24, as on the Map and Capacity pages
                if not f.get("assignee"):
                    audit["unassigned"].append({"k": k, "e": round(e_, 2), **({"l": round(sum(h for _, h, _ in inwin), 2)} if inwin else {})})      # no owner, so no estimate line: listed under Data checks
                    for d, h, who in inwin:                      # the time still counts as Logged for the person who logged it, as no one owns the ticket (PROD-3655: 8 h by Nikita, 24 Dec 2026); India team only
                        if who in TEAM: ppl[who]["logs"][d] += h; ppl[who]["free"][d] += h      # kept apart too ("free": on a ticket nobody owns), so the person's row still adds up: logged = burn + over + moved + free
                    continue
                if not raw: audit["noEstimate"].append(k)
                who = first(f["assignee"]); left_ = e_; lg = 0.0
                for d, h, au in sorted(inwin):
                    ppl[who]["logs"][d] += h; lg += h                 # time logged: counted for the ticket's owner (sub-task assignee) and log date, like its estimate, burn and overrun, so a person's row adds up
                    cr = min(h, left_); left_ -= cr                   # burn: hours that reduce this task's estimate; hours beyond the estimate do not reduce other tasks
                    ppl[who]["burn"][d] += cr
                if lg > e_ + 0.005:
                    ppl[who]["over"] += lg - e_; audit["overrun"].append({"k": k, "a": who, "e": round(e_, 2), "l": round(lg, 2)})
                ppl[who]["E"] += e_
                if sk in SHOW_BD: tl.append({"k": k, "a": who, "e": round(e_, 2), "d": done_date(x), "ty": x["fields"]["issuetype"]["name"], **({"y": 1} if is_story_like(x) else {})})
            if sk in SHOW_BD:      # time logged in this sprint's window on tickets that have since moved to a later sprint: before the move it belongs here, after it to the later sprint (Chetan, 21 Dec 2026)
                for d, h, who in moved_on_logs(ss, en, set(iss), found=B["mv"]) + left.get(sk, []):      # ... and on tickets that left this sprint for the backlog (24 Dec 2026)
                    ppl[who]["moved"][d] += h                     # also kept apart, so the page can say how much of Logged is time on tickets that moved on
                    ppl[who]["logs"][d] += h                      # shown as time logged only: the ticket's estimate stays with the sprint it sits in now, so remaining estimate and over estimate do not change
            el_ = [{"k": e["key"], "a": first(e["fields"].get("assignee")), "d": done_date(e)} for e in B["ep"]]
            sd = spdates.get(sid, (ss, en))
            bd[sk] = {"name": names.get(sk, {}).get("name", sk.replace("S", "Sprint ")), "win": [st, en], "start": sd[0], "end": sd[1], "tasks": sorted(tl, key=lambda r: r["k"]), "stories": sl, "epics": sorted(el_, key=lambda r: r["k"]),
                      "audit": {**audit, "afterWindow": round(audit["afterWindow"], 2)}, "lateLogs": sorted(late_list, key=lambda x: (x["d"], x["a"], x["k"])),
                      "people": {p: {"E": round(v["E"], 2), "logs": {d: round(h, 2) for d, h in sorted(v["logs"].items())}, "burn": {d: round(h, 2) for d, h in sorted(v["burn"].items())}, "over": round(v["over"], 2), **({"moved": {d: round(h, 2) for d, h in sorted(v["moved"].items())}} if v["moved"] else {}), **({"free": {d: round(h, 2) for d, h in sorted(v["free"].items())}} if v["free"] else {})} for p, v in ppl.items() if v["E"] > 0 or v["logs"]}}
            if sk not in ("S24", "S25") and sid not in ACTIVE: bd[sk]["note"] = "This sprint has ended. It shows only the work Jira still lists in it. Tasks moved out when it closed are not included."
        else:
            bd[sk] = {"name": names.get(sk, {}).get("name", sk.replace("S", "Sprint ")), "win": None, "people": {}}
        # ---------- map: stories and their tasks in this sprint
        subs = [x for x in iss.values() if x["fields"]["issuetype"].get("subtask")]
        tops = {k: x for k, x in iss.items() if not x["fields"]["issuetype"].get("subtask")}
        for x in B["par"]:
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
            COV.setdefault(sk, []).append({"k": k, "t": clean(f["summary"]), "ty": f["issuetype"]["name"], "ep": ep, "a": first(f.get("assignee")), "s": f["status"]["name"], "own": round((f.get("timeoriginalestimate") or 0) / 3600, 2), "pts": int(f["customfield_10044"]) if f.get("customfield_10044") else None,
                                           "tasks": [{"k": t["key"], "h": t["h"]} for t in tasks]})      # the same task hours as map.json (original estimate, minus time logged before the sprint start for a rolled-over task), so points from hours match the Map and Capacity pages
            stories[k] = {"key": k, "title": clean(f["summary"]), "epic": ep, "sprint": sk, "a": first(f.get("assignee")), "sp": int(sp) if sp else None, "own": own, "s": f["status"]["name"], "tasks": tasks}
            CAND.setdefault(k, {})[sk] = stories[k]
            own_logs = [log_date(l) for y in ([y for y in subs if (y["fields"].get("parent") or {}).get("key") == k] or [x]) for l in full_worklogs(y)
                        if first(l["author"]) == first(y["fields"].get("assignee"))]      # time the ticket's own assignee logged
            if own_logs: LASTLOG[k] = max(LASTLOG.get(k, ""), max(own_logs))
            if ep:
                epics.setdefault(ep, {"key": ep, "title": clean(par["fields"]["summary"]), "a": None})
            if sk in DESC_SPRINTS and f.get("description"): desc[k] = adf_md(f["description"]).strip()
            if sk in SHOW_BD and extras(x): extra[k] = extras(x)
            info[k] = infox(x)
    starts = {k: (WIN[k][0] if k in WIN else SPRINT_START.get(k)) for k in sprints}
    for k, c in CAND.items():
        if len(c) < 2: continue
        home = home_sprint(c, LASTLOG.get(k), starts); stories[k] = c[home]
        for sk2 in c:
            if sk2 != home: COV[sk2] = [r for r in COV.get(sk2, []) if r["k"] != k]
        drop_from_earlier(bd, k, home, c, LOGGED)
    if total < 200 or not any(s['sprint'] in SHOW_BD for s in stories.values()):
        raise RuntimeError(f"Jira returned too little data ({total} issues); data files left unchanged")
    # epics: assignee and description
    if epics:
        for x in search("key in (%s)" % ",".join(sorted(epics)), ["summary", "assignee", "status", "description", "reporter", "labels", "duedate", "issuelinks"] + EXTRA_FIELDS):
            info[x["key"]] = infox(x)
            epics[x["key"]].update({"title": clean(x["fields"]["summary"]), "a": first(x["fields"].get("assignee")), "s": x["fields"]["status"]["name"]})
            if x["fields"].get("description"): desc[x["key"]] = adf_md(x["fields"]["description"]).strip()
            if extras(x): extra[x["key"]] = extras(x)
    COV_EPICS.update({e["key"]: dict(e) for e in epics.values()})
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
    out["scope"] = scope
    out["asOf"] = STAMP
    for v in bd.values(): v["asOf"] = STAMP          # the page checks map, burndown and meta carry the same stamp before it says "Data refreshed"
    dump(DATA / "map.json", out)
    dump(DATA / "burndown.json", bd)
    save_cache(board, bundles, wins)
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


KEY_IN = re.compile(r"[A-Z][A-Z0-9]+-\d+")


def _before(a, b):
    """True when Jira timestamp a is strictly earlier than b."""
    try:
        f = lambda v: dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", v.replace("Z", "+00:00")))
        return f(a) < f(b)
    except Exception:
        return False


def task_chains(keys, issues=None):
    """{task key: (issue, [(previous parent or None, IST date, new parent, exact time), ...])}: EVERY re-parenting of each task, oldest first, read from its own change log.
    A sub-task has no sprint of its own: moving it to the backlog means putting it under another story, and Jira writes that as a parent change (IssueParentAssociation, older sites: Parent).
    A top-level story or task turned into a sub-task (bulk move) has no previous parent (or an epic): the sprint it sat in is read from its own change log."""
    out = {}
    keys = sorted(set(keys))
    got = list(issues or [])
    have = {y["key"] for y in got}
    todo = [k for k in keys if k not in have]
    for i in range(0, len(todo), 50):
        got += search("key in (%s)" % ",".join(todo[i:i + 50]), ["summary", "parent", "customfield_10020"], "changelog")
    for y in got:
        mv = []
        for h in sorted((y.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
            for it in h.get("items", []):
                if it.get("field") not in ("IssueParentAssociation", "Parent"): continue
                pick = lambda a, b: next((m.group(0) for m in (KEY_IN.fullmatch(str(it.get(c) or "")) for c in (a, b)) if m), None)
                fr, to = pick("fromString", "from"), pick("toString", "to")
                if to and fr != to: mv.append((fr, ist_date(h["created"]), to, h["created"]))
        if mv: out[y["key"]] = (y, mv)
    return out


def task_moves(keys):
    """{task key: (previous parent key, IST date, new parent key, exact time)} for the LAST re-parenting of each task."""
    return {k: v[1][-1] for k, v in task_chains(keys).items() if v[1][-1][0]}


def sprints_at(x, when, starts, key_ignore=False, field_too=True):
    """Newest sprint number (Sprint 20 or later) issue x was in just BEFORE `when`: the Sprint changes of its change log replayed up to that moment, plus (for a story) the sprints on its field that no change-log entry mentions (a completed sprint stays on the ticket).
    A sprint counts only if it had started by then; the stray Sprint 25 of the 11 Dec clean-up never counts."""
    s, said = set(), set()
    for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
        for it in h.get("items", []):
            if it.get("field") != "Sprint": continue
            b = {sprint_no(n) for n in (it.get("fromString") or "").split(",")} - {None}
            a = {sprint_no(n) for n in (it.get("toString") or "").split(",")} - {None}
            said |= a | b
            if _before(h["created"], when): s = (s - b) | a
    if field_too: s |= {sprint_no(sp.get("name")) for sp in (x["fields"].get("customfield_10020") or [])} - {None} - said
    ok = [n for n in s if n >= BACKLOG_FROM and not (n == 25 and key_ignore) and began(starts.get(n), when)]
    return max(ok) if ok else None


def sprint_of_parent(key, cache, starts, moved_at, ignore=()):
    """The newest sprint number (Sprint 20 or later) the story was in AT THE TIME of the move (change log replayed to that moment); None when it was in none."""
    if key not in cache:
        try: cache[key] = (search("key in (%s)" % key, ["summary", "customfield_10020"], "changelog") or [None])[0]
        except Exception: cache[key] = None
    x = cache[key]
    return sprints_at(x, moved_at, starts, key in ignore) if x else None


def task_origin(chain, par_cache, starts, ignore):
    """(sprint number, IST date of the move that took the task out of it) for a task now sitting in the last parent of its chain. Walk the moves newest first: a move counts when the OLD parent was in a started sprint at that moment
    (or the task itself was, when it was a story or task turned into a sub-task); a parent that sat in no sprint is only a stop on the way (A to B to C: the sprint is A's)."""
    x, moves = chain
    for fr, on, to, at in reversed(moves):
        ns = [n for n in (sprint_of_parent(fr, par_cache, starts, at, ignore) if fr else None, sprints_at(x, at, starts, field_too=False)) if n is not None]
        if ns: return max(ns), on
    return None


def out_tasks(found, listed, chains, names, starts):
    """27 Dec 2026: an open sub-task whose OWN Sprint field was cleared (it carries its own sprint in this Jira) while its story stays in a sprint is no backlog story, but the task did leave a started sprint unfinished.
    Listed apart from the stories: [{k, t, a, s, parent, parentT, left, leftOn, h, l, r}], newest first. Reuses the sub-task change logs already read (no extra call). A task re-parented (chains) or whose story is already listed is skipped."""
    out = []
    for y in found:
        f, k = y["fields"], y["key"]
        par = f.get("parent") or {}
        if k in chains or par.get("key") in listed or finished(y): continue
        if any(sp.get("state") in ("active", "future") for sp in (f.get("customfield_10020") or [])): continue      # it is in a sprint again: no backlog
        added, last = {}, None
        for h in sorted((y.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
            for it in h.get("items", []):
                if it.get("field") != "Sprint": continue
                before = {sprint_no(n) for n in (it.get("fromString") or "").split(",")} - {None}
                after = {sprint_no(n) for n in (it.get("toString") or "").split(",")} - {None}
                for n in after - before: added[n] = h["created"]
                for n in before - after:
                    if n < BACKLOG_FROM or not began(starts.get(n), h["created"]): continue
                    if added.get(n) and not began(shift(added[n], MISMOVE_H / 24), h["created"]): continue
                    last = (n, ist_date(h["created"]))
        if not last: continue
        oe = round((f.get("timeoriginalestimate") or 0) / 3600, 2); lg = round((f.get("timespent") or 0) / 3600, 2)
        out.append({"k": k, "t": clean(f.get("summary")), "a": first(f.get("assignee")), "s": f["status"]["name"], "parent": par.get("key"), "parentT": clean((par.get("fields") or {}).get("summary") or ""),
                    "left": last[0], "leftOn": last[1], "h": oe, "l": lg, "r": round(max(0.0, oe - lg), 2)})
    out.sort(key=lambda t: (-t["left"], t["k"]))
    return out


def build_backlog(write=True):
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
    # 26 Dec 2026: a story made BEFORE the window, or one that never sat in a sprint, can still receive an unfinished task moved out of a sprint story. Every open sub-task changed since Sprint 20 began is read with its change log;
    # its parent changes are kept (chains, so A to B to C is followed) and every story a task now sits in is added to the stories to check.
    chains, seen, found = {}, set(), []
    try:
        dj = ('project = PROD AND issuetype in subTaskIssueTypes() AND updated >= -21d AND status not in (Done, "DEPLOYED TO TEST", "Deployed to UAT", "Deployed to Prod", Fixed, Invalid, Deferred)')
        found = [y for y in search(dj, ["summary", "parent", "customfield_10020", "status", "issuetype", "assignee", "timeoriginalestimate", "timespent"], "changelog") if y["fields"].get("issuetype", {}).get("subtask")]
        chains = task_chains([], found); seen.update(y["key"] for y in found)
        have = {x["key"] for x in top}
        extra = sorted({v[1][-1][2] for v in chains.values()} - have)
        for i in range(0, len(extra), 60):
            top += [x for x in search("key in (%s)" % ",".join(extra[i:i + 60]), BL_FIELDS, "changelog") if not x["fields"]["issuetype"].get("subtask") and x["fields"]["issuetype"]["name"] != "Epic"]
    except Exception as e:
        print("backlog: sub-task discovery skipped:", e)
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
    items = []; par_cache = {}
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
        kids0 = by_par.get(k, [])
        if not cur and kids0 and not finished(x) and k not in exclude:      # 26 Dec 2026: tasks moved INTO a story that is in no sprint (made in the backlog, old, or one that left a sprint earlier): their chain of parent changes says which sprint they left
            cand = None
            todo = [y["key"] for y in kids0 if not finished(y) and y["key"] not in chains and y["key"] not in seen]
            if todo: chains.update(task_chains(todo)); seen.update(todo)
            for y in kids0:
                ch = chains.get(y["key"])
                if finished(y) or not ch or ch[1][-1][2] != k: continue
                o = task_origin(ch, par_cache, starts, ignore)
                if o and (cand is None or (o[1], o[0]) > (cand[1], cand[0])): cand = (o[0], o[1])
            if cand and (not last or cand[1] > last[1] or (cand[1] == last[1] and cand[0] > last[0])): last = cand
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
    need = [t["k"] for i in items for t in i["tasks"] if t["k"] not in chains and t["k"] not in seen]
    if need: chains.update(task_chains(need))
    for i in items:
        for t in i["tasks"]:
            ch = chains.get(t["k"])
            if ch and ch[1][-1][0]: t["mv"] = {"from": ch[1][-1][0], "on": ch[1][-1][1]}      # where the task came from and when it was put here
    items.sort(key=lambda i: (-i["left"], i["k"]))
    out = {"asOf": STAMP, "from": BACKLOG_FROM, "sprints": {str(n): st for n, st in sorted(names.items())}, "items": items, "outTasks": out_tasks(found, {i["k"] for i in items}, chains, names, starts)}
    if not write: return out
    dump(DATA / "backlog.json", out)
    return len(items)



# ---------------------------------------------------------------- the dashboard's own memory of the sprint board (data/board_memory.json)
BM_FROM = 20                          # sprints named "Sprint N" with N >= 20
BM_FIELDS = ["summary", "status", "assignee", "issuetype", "parent", "customfield_10020", "timeoriginalestimate", "subtasks", "created"]
BM_MAX_BYTES = 400_000
BM_ROTATE = 120                       # settled tickets (in no sprint) re-checked for deletion per pull; the whole list is covered over several pulls
BM_TOL = dt.timedelta(minutes=5)      # a change made a few minutes before the last pull still counts as explained by the change log
BM_KINDS = ("silent_move", "reparented", "missing_in_memory", "deleted_in_jira", "count_mismatch")
KEY_RE = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")


def _iso(t): return t.astimezone(IST).isoformat(timespec="minutes")


def _parse(s): return dt.datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", s.replace("Z", "+00:00")))


def _sset(text):
    """Sprint numbers (N >= 20) in a change-log value such as 'Sprint 24, Sprint 25'."""
    return {n for n in (sprint_no(p) for p in (text or "").split(",")) if n is not None and n >= BM_FROM}


def _bm_state(x):
    f = x["fields"]; it = f["issuetype"]; par = f.get("parent") or {}
    pty = ((par.get("fields") or {}).get("issuetype") or {}).get("name")
    return {"k": x["key"], "ty": it["name"], "sub": 1 if it.get("subtask") else 0, "t": clean(f.get("summary"))[:90], "p": par.get("key"), "ep": par.get("key") if pty == "Epic" else None,
            "a": first(f.get("assignee")), "s": (f.get("status") or {}).get("name", ""),
            "sn": sorted({n for n in (sprint_no(sp.get("name")) for sp in (f.get("customfield_10020") or [])) if n is not None and n >= BM_FROM}),
            "ns": len(f.get("subtasks") or []), "oe": round((f.get("timeoriginalestimate") or 0) / 3600, 2)}


def _pkey(it, side):
    for v in (it.get(side + "String"), it.get(side)):
        if v and KEY_RE.match(str(v)): return str(v)
    return it.get(side + "String") or it.get(side)


def _hist_events(x):
    """Events the change log records: entered and left a sprint, parent changed, status, assignee."""
    ev = []
    for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
        at = _iso(_parse(h["created"]))
        for it in h.get("items", []):
            fld = it.get("field")
            if fld == "Sprint":
                b, a = _sset(it.get("fromString")), _sset(it.get("toString"))
                ev += [{"at": at, "kind": "entered", "sprint": f"S{n}"} for n in sorted(a - b)] + [{"at": at, "kind": "left", "sprint": f"S{n}"} for n in sorted(b - a)]
            elif fld in ("Parent", "IssueParentAssociation"): ev.append({"at": at, "kind": "reparented", "from": _pkey(it, "from"), "to": _pkey(it, "to")})
            elif fld == "status": ev.append({"at": at, "kind": "status", "from": it.get("fromString"), "to": it.get("toString")})
            elif fld == "assignee": ev.append({"at": at, "kind": "assignee", "from": it.get("fromString"), "to": it.get("toString")})
    return ev


def _replay(ev):
    s = set()
    for e in ev:
        if e["kind"] == "entered": s.add(int(e["sprint"][1:]))
        elif e["kind"] == "left": s.discard(int(e["sprint"][1:]))
    return s


def _trim(ev, keep):
    """Status and assignee events keep only the newest few (size); sprint and parent events are always kept."""
    out, seen = [], {"status": 0, "assignee": 0}
    for e in reversed(ev):
        if e["kind"] in seen:
            seen[e["kind"]] += 1
            if seen[e["kind"]] > keep: continue
        out.append(e)
    return out[::-1]


def _explains(x, since, field, n=None, add=False):
    """Time (IST) of the change-log entry made since `since` that explains a move, or None. field Sprint: n removed (add=False) or added (add=True); field Parent: any change."""
    best = None
    for h in sorted((x.get("changelog") or {}).get("histories", []), key=lambda h: h["created"]):
        if since is not None and _parse(h["created"]) < since - BM_TOL: continue
        for it in h.get("items", []):
            if field == "Sprint" and it.get("field") == "Sprint":
                b, a = _sset(it.get("fromString")), _sset(it.get("toString"))
                if n in ((a - b) if add else (b - a)): best = _iso(_parse(h["created"]))
            elif field == "Parent" and it.get("field") in ("Parent", "IssueParentAssociation"): best = _iso(_parse(h["created"]))
    return best


def _fetch(keys, expand=None):
    """{key: issue} for the keys Jira still has (batches of 60). Jira refuses a search that names a deleted key, so a refused batch is read key by key (404 = deleted)."""
    got = {}
    for i in range(0, len(keys), 60):
        part = keys[i:i + 60]
        try:
            for x in search("key in (%s)" % ",".join(part), BM_FIELDS, expand): got[x["key"]] = x
        except urllib.error.HTTPError as ex:
            if ex.code != 400: raise
            for k in part:
                try:
                    x = api(f"/rest/api/3/issue/{k}?fields={','.join(BM_FIELDS)}" + ("&expand=changelog" if expand else "")); got[x["key"]] = fix_status(full_changelog(x))
                except urllib.error.HTTPError as e2:
                    if e2.code != 404: raise
    return got


def _bm_class(st):
    """'story', 'task' or 'story_task' (a story with no sub-tasks that has its own estimate is ONE task) or None (epics)."""
    if st["ty"] == "Epic": return None
    if st["sub"] or st["ty"] != "Story": return "task"
    return "story_task" if (st["ns"] == 0 and st["oe"] > 0) else "story"


def _bm_counts(states_by_sprint):
    out = {}
    for n, sts in states_by_sprint.items():
        c = {"stories": 0, "tasks": 0, "stories_as_tasks": 0}
        for st in sts:
            k = _bm_class(st)
            if k == "task": c["tasks"] += 1
            elif k in ("story", "story_task"):
                c["stories"] += 1
                if k == "story_task": c["tasks"] += 1; c["stories_as_tasks"] += 1
        out[f"S{n}"] = c
    return out


def _bm_apply(r, st, x, now_iso, since):
    """Appends to a row the differences between the memory and live Jira. x carries the change log when it was read."""
    if r["s"] != st["s"]: r["ev"].append({"at": now_iso, "kind": "status", "from": r["s"], "to": st["s"]})
    if r["a"] != st["a"]: r["ev"].append({"at": now_iso, "kind": "assignee", "from": r["a"], "to": st["a"]})
    cur, new = set(r["sn"]), set(st["sn"])
    for n in sorted(new - cur): r["ev"].append({"at": (_explains(x, since, "Sprint", n, True) if x else None) or now_iso, "kind": "entered", "sprint": f"S{n}"})
    for n in sorted(cur - new):
        t = _explains(x, since, "Sprint", n) if x else None
        r["ev"].append({"at": t or now_iso, "kind": "left", "sprint": f"S{n}", **({} if t else {"silent": 1})})
    if r["p"] != st["p"]:
        t = _explains(x, since, "Parent") if x else None
        r["ev"].append({"at": t or now_iso, "kind": "reparented", "from": r["p"], "to": st["p"], **({} if t else {"silent": 1})})
    r.update({k: st[k] for k in ("ty", "sub", "t", "p", "ep", "a", "s", "sn", "ns", "oe")}); r.pop("del", None)
    r["ev"] = _trim(r["ev"], EV_KEEP[0])


EV_KEEP = [4]


def _bm_seed(x, st, now_iso):
    ev = _hist_events(x); m = _replay(ev); created = _iso(_parse(x["fields"]["created"])) if x["fields"].get("created") else now_iso
    for n in sorted(set(st["sn"]) - m): ev.append({"at": created, "kind": "entered", "sprint": f"S{n}", "to": "at creation"})
    ev.sort(key=lambda e: e["at"])
    for n in sorted(m - set(st["sn"])): ev.append({"at": now_iso, "kind": "left", "sprint": f"S{n}", "silent": 1})      # the change log says it is in this sprint, Jira says it is not, and nothing explains it
    row = {**{k: st[k] for k in ("k", "ty", "sub", "t", "p", "ep", "a", "s", "sn", "ns", "oe")}, "ev": _trim(ev, EV_KEEP[0])}
    return row


def build_board_memory(now=None):
    """data/board_memory.json: the dashboard's own, append-only memory of every issue ever seen in Sprint 20 or later, compared with live Jira on every pull.
    First run seeds from the change logs; later runs append only the differences from the previous file. See `discrepancies` for what does not add up."""
    now = now or dt.datetime.now(dt.timezone.utc); now_iso = _iso(now)
    path = DATA / "board_memory.json"
    prev = json.loads(path.read_text()) if path.exists() else None
    rows = {r["k"]: r for r in prev["rows"]} if prev else {}
    since = _parse(prev["meta"]["compared_at"]) if prev else None
    EV_KEEP[0] = 4
    ids = {i: int(k[1:]) for k, i in SPRINT_IDS.items() if int(k[1:]) >= BM_FROM}
    try:
        at = 0
        while True:
            pg = api(f"/rest/agile/1.0/board/{BOARD}/sprint?state=active,future,closed&startAt={at}&maxResults=50")
            for sp in pg.get("values", []):
                n = sprint_no(sp.get("name"))
                if n is not None and n >= BM_FROM: ids[sp["id"]] = n
            if pg.get("isLast", True) or not pg.get("values"): break
            at += 50
    except Exception as ex: print("board memory: board lookup skipped:", ex)
    live = {}
    for sid in sorted(ids):
        for x in search(f"sprint = {sid} ORDER BY key", BM_FIELDS): live[x["key"]] = x      # any project: SUP-49 sits in PROD sprints
    in_mem_live = sum(1 for k in rows if rows[k]["sn"] and not rows[k].get("del"))
    if not live or (prev and in_mem_live > 30 and len(live) < 0.3 * in_mem_live): raise RuntimeError(f"Jira returned too little sprint data ({len(live)} issues); board memory left unchanged")
    st = {k: _bm_state(x) for k, x in live.items()}
    # --- tickets read this pull: new ones (seed), changed ones (diff)
    new = sorted(k for k in live if k not in rows)
    seed_extra = []
    if not prev:
        try: seed_extra = [i["k"] for i in json.loads((DATA / "backlog.json").read_text()).get("items", []) if i["k"] not in live]      # tickets cleared from every sprint are found through the Backlog list
        except Exception: pass
    seeded = _fetch(sorted(set(new) | set(seed_extra)), "changelog") if (new or seed_extra) else {}
    need = [k for k in live if k in rows and (set(rows[k]["sn"]) != set(st[k]["sn"]) or rows[k]["p"] != st[k]["p"])]
    withcl = _fetch(need, "changelog") if need else {}
    gone = sorted(k for k in rows if k not in live and not rows[k].get("del") and rows[k]["ty"] != "Epic")
    chg = set()
    if prev and gone:
        mins = min(2880, int((now - since).total_seconds() / 60) + 20)
        try: chg = {x["key"] for x in search(f"project = PROD AND updated >= -{mins}m", ["updated"])}
        except Exception as ex: print("board memory: recent changes skipped:", ex)
    rot = int((prev or {}).get("meta", {}).get("rot", 0)); settled = [k for k in gone if not rows[k]["sn"]]
    rotation = settled[(rot * BM_ROTATE) % max(1, len(settled)):][:BM_ROTATE] if settled else []
    sel = sorted({k for k in gone if rows[k]["sn"]} | (set(gone) & chg) | set(rotation))
    found = _fetch(sel, "changelog") if sel else {}
    # --- apply
    for k in new + [k for k in seed_extra if k not in rows]:
        x = seeded.get(k)
        if not x: continue
        s_ = st.get(k) or _bm_state(x)
        row = _bm_seed(x, s_, now_iso)
        if not any(e["kind"] == "entered" for e in row["ev"]): continue            # never in Sprint 20 or later
        if prev and any(e["kind"] == "entered" and _parse(e["at"]) < since - BM_TOL for e in row["ev"]): row["mim"] = now_iso      # it entered a sprint before the last pull, yet the memory did not hold it
        rows[k] = row
    for k in live:
        if k in rows and k not in seeded: _bm_apply(rows[k], st[k], withcl.get(k), now_iso, since)
    for k in sel:
        if k in found: _bm_apply(rows[k], _bm_state(found[k]), found[k], now_iso, since)
        elif not rows[k].get("del"): rows[k]["del"] = now_iso
    # --- epics
    eks = sorted({r.get("ep") for r in rows.values()} - {None} | {r["k"] for r in rows.values() if r["ty"] == "Epic"})
    for k, x in _fetch(eks).items():
        f = x["fields"]; e = rows.setdefault(k, {"k": k, "ty": "Epic", "sub": 0, "t": "", "p": None, "ep": None, "a": None, "s": "", "sn": [], "ns": 0, "oe": 0, "ev": []})
        if e["s"] and e["s"] != f["status"]["name"]: e["ev"].append({"at": now_iso, "kind": "status", "from": e["s"], "to": f["status"]["name"]})
        e.update({"t": clean(f["summary"])[:90], "s": f["status"]["name"], "a": first(f.get("assignee")), "ev": _trim(e["ev"], EV_KEEP[0])})
    for r in rows.values():                       # a sub-task belongs to the epic of its parent story
        if r["sub"] and r["p"] in rows: r["ep"] = rows[r["p"]].get("ep")
    # --- discrepancies
    disc = []
    def add(k, sp, kind, detail, at): disc.append({"key": k, "sprint": sp, "kind": kind, "detail": detail, "seen_at": at})
    for r in rows.values():
        if r["ty"] == "Epic": continue
        for e in r["ev"]:
            if e.get("silent") and e["kind"] == "left":
                add(r["k"], e["sprint"], "silent_move", f"{r['k']} ({r['t']}) was in {e['sprint'].replace('S', 'Sprint ')} and Jira now says it is not, but its change log has no entry that says so. It may have been moved by a bulk move or a type change.", e["at"])
            elif e.get("silent") and e["kind"] == "reparented":
                add(r["k"], (f"S{r['sn'][-1]}" if r["sn"] else None), "reparented", f"{r['k']} ({r['t']}) moved from {e['from'] or 'no parent'} to {e['to'] or 'no parent'} and the change log has no entry for it.", e["at"])
        if r.get("mim"): add(r["k"], (f"S{r['sn'][-1]}" if r["sn"] else None), "missing_in_memory", f"{r['k']} ({r['t']}) is in a sprint in Jira and entered it before the last pull, but the memory did not hold it.", r["mim"])
        if r.get("del"): add(r["k"], None, "deleted_in_jira", f"{r['k']} ({r['t']}) is in the memory but Jira no longer has it (deleted).", r["del"])
    mem_by, live_by = {}, {}
    for r in rows.values():
        if r.get("del") or r["ty"] == "Epic": continue
        for n in _replay(r["ev"]): mem_by.setdefault(n, []).append(r)
        if set(_replay(r["ev"])) != set(r["sn"]): add(r["k"], None, "count_mismatch", f"{r['k']} ({r['t']}): its recorded moves say sprints {sorted(_replay(r['ev']))}, its stored state says {r['sn']}.", now_iso)
    for k, s_ in st.items():
        for n in s_["sn"]: live_by.setdefault(n, []).append(s_)
    counts = {}
    mem_c, live_c = _bm_counts({n: [{**{"ty": r["ty"], "sub": r["sub"], "ns": r["ns"], "oe": r["oe"]}} for r in v] for n, v in mem_by.items()}), _bm_counts(live_by)
    for sp in sorted(set(mem_c) | set(live_c), key=lambda s: int(s[1:])):
        z = {"stories": 0, "tasks": 0, "stories_as_tasks": 0}; m_, l_ = mem_c.get(sp, z), live_c.get(sp, z)
        counts[sp] = {"memory": m_, "live": l_, "match": m_ == l_}
        if m_ != l_: add(None, sp, "count_mismatch", f"{sp.replace('S', 'Sprint ')}: the memory holds {m_['stories']} stories and {m_['tasks']} tasks, Jira has {l_['stories']} stories and {l_['tasks']} tasks.", now_iso)
    seen_d, dd = set(), []
    for d in sorted(disc, key=lambda d: d["seen_at"], reverse=True):
        key = (d["key"], d["kind"], d["sprint"], d["seen_at"])
        if key not in seen_d: seen_d.add(key); dd.append(d)
    by_kind = {k: sum(1 for d in dd if d["kind"] == k) for k in BM_KINDS}
    meta = {"compared_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "first_seed": not prev, "rows": len(rows), "live_in_sprints": len(live), "new_this_pull": len(new), "discrepancies": len(dd), "by_kind": by_kind, "rot": rot + 1,
            "pulls": int((prev or {}).get("meta", {}).get("pulls", 0)) + 1, "all_match": all(c["match"] for c in counts.values())}
    out = {"asOf": STAMP, "meta": meta, "counts": counts, "discrepancies": dd[:300], "rows": []}
    for keep in (4, 2, 1, 0):                                         # size guard: older status and assignee events go first
        for r in rows.values(): r["ev"] = _trim(r["ev"], keep)
        out["rows"] = [rows[k] for k in sorted(rows)]
        text = json.dumps(scrub(out), separators=(",", ":"))
        if len(text) <= BM_MAX_BYTES: break
    meta["bytes"] = len(text)
    dump(DATA / "board_memory.json", out)
    return meta


# ---------------------------------------------------------------- story coverage and technical documents
POINTS_FROM = 24                     # the first sprint with story points in Jira
BANDS = [(4, 1), (8, 2), (16, 3), (40, 5), (64, 8), (100, 13)]      # up to this many hours -> story points; more than 100 h is 13 as well


def points_from_hours(h):
    if isinstance(h, bool) or not isinstance(h, (int, float)) or not (h > 0): return None      # None, 0, negative and NaN hours give no points
    for top, p in BANDS:
        if h <= top + 1e-9: return p
    return 13


def build_tech_docs(cov=None, epics=None, now=None):
    """data/tech_docs.json: per user story and epic of Sprint 24 and later, exists | via_epic | not_required | missing, with where it was found and the names."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import tech_docs as TD
    cov = COV if cov is None else cov; epics = COV_EPICS if epics is None else epics
    now = now or dt.datetime.now(dt.timezone.utc)
    sk = [k for k in cov if int(k[1:]) >= 24]
    stories = sorted({s["k"] for k in sk for s in cov[k]})
    epic_of = {s["k"]: s["ep"] for k in sk for s in cov[k]}
    eks = sorted({e for e in epic_of.values() if e})
    p = DATA / "tech_docs.json"
    old = json.loads(p.read_text()) if p.exists() else {}
    res, evc, calls = TD.build(stories + eks, {**epic_of, **{e: None for e in eks}}, search, api, old.get("evidence") or {}, now)
    dump(p, {"asOf": STAMP, "calls": calls, "stories": {k: res[k] for k in stories if k in res}, "epics": {k: res[k] for k in eks if k in res}, "evidence": evc})      # names and the cache hold safe labels only (tech_docs.safe_label)
    return res


def saved_docs():
    """The technical document results of the last scheduled pull, so a button pull still fills the coverage pages (they need no Jira call)."""
    try:
        j = json.loads((DATA / "tech_docs.json").read_text()); return {**(j.get("stories") or {}), **(j.get("epics") or {})}
    except Exception:
        return {}


def build_story_coverage(cov=None, logged=None, epics=None, docs=None):
    """data/story_coverage.json: per sprint, every user story and epic with its estimate, tasks, hours logged, points and the gap between points and hours."""
    cov = COV if cov is None else cov; logged = LOGGED if logged is None else logged; epics = COV_EPICS if epics is None else epics; docs = docs or {}
    out = {"asOf": STAMP, "bands": [{"upTo": t, "points": p} for t, p in BANDS] + [{"above": 100, "points": 13}], "sprints": {}}
    for sk in sorted(cov, key=lambda s: int(s[1:])):
        if int(sk[1:]) < 20: continue
        lg = logged.get(sk, {}); srows, orows, by_ep = [], [], {}
        pts_era = int(sk[1:]) >= POINTS_FROM      # story points exist only from Sprint 24 (CLAUDE.md, 18 Dec 2026): earlier sprints have no points check
        for s in cov[sk]:
            ty = s.get("ty") or "Story"
            tasks = s["tasks"]
            if tasks: nt, est, hl = len(tasks), round(sum(t["h"] for t in tasks), 2), round(sum(lg.get(t["k"], 0) for t in tasks), 2)
            elif s["own"] > 0: nt, est, hl = 1, s["own"], round(lg.get(s["k"], 0), 2)           # a story with no sub-tasks and its own estimate is one task
            else: nt, est, hl = 0, 0.0, round(lg.get(s["k"], 0), 2)
            pfh = points_from_hours(est)
            if ty != "Story" or not pts_era: gap = "none"      # points belong to user stories, and only from Sprint 24
            else: gap = "no_estimate" if pfh is None else ("no_points" if s["pts"] is None else ("points_differ" if s["pts"] != pfh else "none"))
            d = docs.get(s["k"]) or {}
            row = {"k": s["k"], "t": s["t"], "ty": ty, "ep": s["ep"], "a": s["a"], "s": s["s"], "own": s["own"], "nt": nt, "est": est, "logged": hl, "has_estimate": est > 0, "has_tasks": nt > 0,
                   "points": s["pts"], "points_from_hours": pfh if ty == "Story" else None, "gap": gap, "time_logged_zero": est > 0 and hl == 0, "doc": d.get("status"), "doc_where": d.get("where", []), "doc_names": safe_names(d.get("names", []))}
            (srows if ty == "Story" else orows).append(row); by_ep.setdefault(s["ep"], []).append(row)      # a top-level Task, Bug or New Feature is listed apart (tasks), never as a user story; its hours still count for its epic
        erows = []
        for ek, rs in sorted(by_ep.items(), key=lambda v: str(v[0])):
            if not ek: continue
            e = epics.get(ek) or {}; est = round(sum(r["est"] for r in rs), 2); hl = round(sum(r["logged"] for r in rs), 2); d = docs.get(ek) or {}
            pts = [r["points"] for r in rs if r["points"] is not None and r["ty"] == "Story"]
            erows.append({"k": ek, "t": e.get("title", ""), "ty": "Epic", "a": e.get("a"), "s": e.get("s"), "stories": sum(1 for r in rs if r["ty"] == "Story"), "nt": sum(r["nt"] for r in rs), "est": est, "logged": hl, "has_estimate": est > 0, "has_tasks": any(r["has_tasks"] for r in rs),
                          "points": sum(pts) if pts else None, "points_from_hours": None, "gap": "none" if (est > 0 or not pts_era) else "no_estimate", "stories_zero_logged": sum(1 for r in rs if r["time_logged_zero"] and r["ty"] == "Story"), "time_logged_zero": est > 0 and hl == 0,
                          "doc": d.get("status"), "doc_where": d.get("where", []), "doc_names": safe_names(d.get("names", []))})
        out["sprints"][sk] = {"stories": sorted(srows, key=lambda r: r["k"]), "tasks": sorted(orows, key=lambda r: r["k"]), "epics": erows}
    dump(DATA / "story_coverage.json", out)
    return sum(len(v["stories"]) for v in out["sprints"].values())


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
    """A pull is a scheduled pull when GitHub's own schedule started it, or when the cron-job.org timer did (the relay passes source=cron-job.org, or catch-up for the safety-net call, only inside a slot window)."""
    return ENV.get("GITHUB_EVENT_NAME") == "schedule" or (ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and ENV.get("PULL_SOURCE") in ("cron-job.org", "catch-up"))      # catch-up: the relay's safety net 15 minutes after a slot (24 Dec 2026)


LATEST_LOG = [None]
T0 = time.time()


def run_ref():
    """The GitHub run behind this pull, written into its runs.json row so the Pull log and tests/audit_pulls.py can prove the pull really ran (24 Dec 2026):
    run id, attempt, event (schedule or workflow_dispatch) and the dispatch source (cron-job.org, button; github-schedule for GitHub's own timer). A local run has no run id."""
    if ENV.get("VERCEL_PULL_ID"):      # a Refresh click pulled inside a Vercel function (25 Dec 2026): its proof is the pull id (also in the bundle name) and the Vercel request id, never a GitHub run id
        return {"ev": "vercel", "src": "button-vercel", "pull": ENV["VERCEL_PULL_ID"], "req": (ENV.get("VERCEL_REQ_ID") or "")[:120]}
    ev = ENV.get("GITHUB_EVENT_NAME") or ""
    src = "github-schedule" if ev == "schedule" else (ENV.get("PULL_SOURCE") or ("button" if ev == "workflow_dispatch" else "local"))
    out = {"ev": ev or "local", "src": src}
    if ENV.get("GITHUB_RUN_ID"): out.update({"run": str(ENV["GITHUB_RUN_ID"]), "att": int(ENV.get("GITHUB_RUN_ATTEMPT") or 1)})
    return out


def record_stood_down():
    """A GitHub schedule retry that stood down because its slot already has a pull: a compact row of its own kind, never counted as a pull, so every GitHub run is accounted for."""
    p = DATA / "runs.json"
    runs = json.loads(p.read_text()) if p.exists() else []
    runs.append({"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "trigger": "stood-down", "kind": "stood-down", "ok": True, **run_ref()})
    dump(p, runs[-2000:])
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); (CACHE.parent / "stood-down").write_text("1")      # tells the workflow there is nothing new for the Blob store
    except Exception: pass


def record(ok, issues, err=""):
    now = dt.datetime.now(dt.timezone.utc)
    ist = (now + dt.timedelta(hours=5, minutes=30)).date().isoformat()
    trig = "schedule" if is_scheduled() else "manual"
    by = "Scheduler" if trig == "schedule" else (ENV.get("PULL_BY") or ENV.get("GITHUB_ACTOR") or "Local run")
    rec = {"at": STAMP if ok else now.strftime("%Y-%m-%dT%H:%M:%SZ"), "trigger": trig, "ok": ok, "issues": issues, "sprint": sprint_label(ist), "by": by, **run_ref(),
           "mode": "incremental" if REUSE["reused"] else "full", "kept": len(REUSE["reused"]), "secs": round(time.time() - T0)}
    if err: rec["error"] = err[:200]
    if ENV.get("VERCEL_PULL_ID"):      # the Vercel pull's own stage times (lock wait, store reads) and the Blob writes it costs (the monthly budget counts them)
        try:
            ex = json.loads(ENV.get("PULL_ROW") or "{}")
            if isinstance(ex.get("stages"), dict): rec["stages"] = {str(k)[:20]: v for k, v in list(ex["stages"].items())[:12] if isinstance(v, (int, float))}
            if isinstance(ex.get("bw"), int): rec["bw"] = ex["bw"]
        except ValueError: pass
    p = DATA / "runs.json"
    runs = json.loads(p.read_text()) if p.exists() else []
    runs.append(rec)
    if ENV.get("GITHUB_RUN_ID"):      # older rows get the id of the GitHub run that wrote them, so the Pull log shows them as Pulled (once; never fails the pull)
        try:
            import backfill_runs as BF
            runs, bst = BF.backfill_from_github(runs, ENV.get("GH_API_TOKEN"))
            if bst.get("proven") or bst.get("none"): print("run ids backfilled:", json.dumps(bst))
        except Exception as ex: print("run id backfill skipped:", ex)
    dump(p, runs[-2000:])
    if ok:
        (DATA / "meta.json").write_text(json.dumps({"refreshedAt": rec["at"], "trigger": trig, "issues": issues, "sprint": rec["sprint"], "sprintIssues": CUR.get(rec["sprint"].replace("Sprint ", "S")), "by": by, "latestLogAt": LATEST_LOG[0], "mode": rec["mode"]}))


def add_success(data=None):
    """Sprint success per sprint, worked out once by the retrospective's model (scripts/retro_pdf.py success_of) and written into burndown.json,
    so the Burndown widget, the retrospective PDF and this file always agree (24 Dec 2026, F01). Runs after every other data file is written."""
    import importlib.util
    root = pathlib.Path(data) if data else DATA
    spec = importlib.util.spec_from_file_location("retro_pdf", pathlib.Path(__file__).resolve().parent / "retro_pdf.py"); rp = importlib.util.module_from_spec(spec); spec.loader.exec_module(rp)
    warn = None
    try:      # QA1-01: a saved 'missing' story counts only when Jira still has it (one batched search of the few keys); a failed check keeps the old behaviour and leaves a warning
        pp = root / "retro_planned.json"
        if pp.exists():
            PL = json.loads(pp.read_text())
            keys = rp.all_keys({"planned": PL})
            if keys:
                found = rp.live_found(keys, search)
                gone = keys - found
                if gone and not (found == set() and len(gone) == len(keys) and len(keys) > 3):      # an empty answer for many keys is a broken search, not a mass deletion
                    rp.drop_keys({"planned": PL}, gone); pp.write_text(json.dumps(PL, indent=1, ensure_ascii=False) + "\n"); print("saved tickets Jira no longer has, dropped:", ", ".join(sorted(gone)))
    except Exception as ex: warn = f"saved tickets were not checked against Jira: {ex}"; print("success: ", warn)
    succ = rp.success_all(root)
    if warn:
        for v in succ.values(): v["warning"] = warn
    path = root / "burndown.json"; bd = json.loads(path.read_text())
    for sp, v in bd.items():
        if isinstance(v, dict):
            if sp in succ: v["success"] = succ[sp]
            else: v.pop("success", None)
    dump(path, bd)
    return {k: f"{v['closed']}/{v['committed']}" for k, v in succ.items()}


def run_pull():
    """The whole pull, as GitHub Actions runs it (python3 scripts/refresh.py)."""
    try: (CACHE.parent / "stood-down").unlink()      # a marker restored with the cache from an earlier run must never stop this run's upload
    except FileNotFoundError: pass
    if not all(ENV.get(k) for k in ("JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN")):
        sys.exit("Missing JIRA_BASE, JIRA_EMAIL or JIRA_TOKEN")
    if ENV.get("GITHUB_EVENT_NAME") == "schedule" and scheduled_pull_done_recently():      # only GitHub's own retries stand down; a run started through the relay (a click, or the cron-job.org timer that a click may have joined) always reads Jira
        print("skipped: this slot already has a scheduled pull"); record_stood_down(); sys.exit(0)
    bl_pool = concurrent.futures.ThreadPoolExecutor(max_workers=1); bl_job = bl_pool.submit(build_backlog, False)      # the Backlog list is read alongside the sprints and written only when the pull worked
    try:
        n = main(); newest, tries = None, 0
        for tries in range(3):               # safety net: repeat the pull while Jira's worklog feed lists a log this pull did not see
            try: miss, newest = missing_logs()
            except Exception as ex: print("worklog check skipped:", ex); break
            if not miss: break
            print("pull missed", len(miss), "worklog(s); reading Jira again"); time.sleep(15); SEEN_LOGS.clear(); SCANNED.clear(); WL_CACHE.clear(); n = main()
    except Exception as ex:
        record(False, None, str(ex)); raise
    try: bl = bl_job.result(); dump(DATA / "backlog.json", bl); print('backlog list:', len(bl["items"]), 'items')
    except Exception as ex: print('backlog list skipped:', ex)      # never stops the main pull
    if is_scheduled() or ENV.get("PULL_EXTRAS") == "1":      # the board check and the technical documents are read on scheduled pulls only (about 8 s); a button pull keeps the last ones
        try: print('board memory:', build_board_memory())
        except Exception as ex: print('board memory skipped:', ex)      # never stops the main pull
        try: docs = build_tech_docs()
        except Exception as ex: docs = {}; print('technical documents skipped:', ex)
    else: docs = saved_docs()
    try: print('story coverage:', build_story_coverage(docs=docs), 'stories')
    except Exception as ex: print('story coverage skipped:', ex)
    try: print('sprint success:', add_success())
    except Exception as ex: print('sprint success skipped:', ex)      # never stops the main pull; the page then says the number is not worked out yet
    LATEST_LOG[0] = newest; record(True, n)
    print("refreshed, issues pulled:", n)


if __name__ == "__main__":
    run_pull()
