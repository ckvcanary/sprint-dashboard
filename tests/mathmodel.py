"""An independent model of the Burndown and Capacity maths, written from the rules in CLAUDE.md and NOT from the page code.
The page and this model must give the same number for every person in every situation. If they ever disagree, a number on the page is wrong.

Rules the model follows (all hours are working hours, IST, 11:00 to 19:00, 8 h a day):
  * a sprint has working days (weekdays) from its first capacity day to its last; Sprint Planning days carry no capacity
  * capacity per person: Sprint 25 and later = working days x 8 h (Sprint 26: 9 x 8 = 72 h); Sprint 24 and earlier = a fixed 64 h
  * leave (a person has one entry a day, the later one wins, never more than 8 h) lowers capacity by its hours: capacity = fixed capacity - leave hours (never below 0)
  * a leave day carries no work, so the remaining capacity is spread over the days still available
  * time left in the sprint = capacity - capacity hours that have already passed
  * remaining estimate = original estimate - hours logged against the estimates (capped per task), never below 0
  * verdict: no estimate -> No work planned; nothing remaining -> Completed; sprint over -> Not completed;
            remaining > time left -> Not achievable, else Achievable
  * pace target by now = original estimate x (capacity used / capacity); pace gap = max(0, target - logged)
Anything that is not a positive number of leave hours on a real date is ignored."""
import datetime as dt, re
from decimal import Decimal, InvalidOperation

DH, WH0 = 8, 11
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def d_(s): return dt.date.fromisoformat(s)
def iso(d): return d.isoformat()
def weekdays(a, b):
    out, d = [], d_(a)
    while d <= d_(b):
        if d.weekday() < 5: out.append(iso(d))
        d += dt.timedelta(days=1)
    return out
def dayname(s): return DAYS[d_(s).weekday()]
def fmt_d(s): x = d_(s); return f"{x.day} {MONTHS[x.month - 1]}"
def mdn(s): return f"{dayname(s)} {fmt_d(s)}"
def cap_of(sprint_id, wd): return len(wd) * DH if int(sprint_id[1:]) >= 25 else 64


def valid_leave(x):
    """a leave entry that counts: a name, a real date and a positive number of hours"""
    if not isinstance(x, dict) or not isinstance(x.get("name"), str) or not x["name"]: return None
    if not isinstance(x.get("date"), str) or not DATE.match(x["date"]): return None
    try: h = float(x.get("hours"))
    except (TypeError, ValueError): return None
    if not (h > 0) or h == float("inf"): return None
    return h


def leave_by_day(leave, name, wd):
    """{date: hours} for the days that carry capacity. A person has one entry a day (the later entry wins) of at most 8 h."""
    last = {}
    for x in leave:
        h = valid_leave(x)
        if h is not None: last[(x["name"], x["date"])] = min(DH, h)
    return {d: h for (n, d), h in last.items() if n == name and d in wd}


def elapsed_hours(wd, at):
    """working hours that have passed at `at` ('YYYY-MM-DDTHH:MM', IST), never past the last working day's 19:00"""
    last = wd[-1] + "T19:00"
    if at > last: at = last
    day, hh = at[:10], int(at[11:13]) + int(at[14:16]) / 60
    return sum(DH if d < day else max(0, min(DH, hh - WH0)) if d == day else 0 for d in wd)


def is_closed(t, ad=None, end=None):
    """Late delivery counts (Chetan, 24 Dec 2026, replaces 'closed only up to the Jira end'): a task with a done date is closed for its sprint,
    whenever it closed up to the latest pull. ad and end are kept so callers read the same way; they no longer change the answer."""
    return bool(t.get("d"))


def open_tasks(tasks, name, ad, end):
    """tasks of this person that are not closed (no done date)"""
    return sum(1 for t in tasks or [] if t.get("a") == name and not is_closed(t, ad, end))


INDIA = ("Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek")
def india(a): return a in (None, "") or a in INDIA


def india_tasks(tasks, stories):
    """The story owner decides (Chetan, 24 Dec 2026): a sub-task counts when it is India work or when its user story is owned by the India team
    (so Edgar's or Robert's sub-task of an India story counts); a sub-task done outside the team under someone else's story does not.
    stories: the map's user stories, [{key, a, tasks:[{key, a}]}]; a task key that is a user story with no sub-tasks follows its own owner."""
    owner = {}
    for s in stories or []:
        owner[s.get("key")] = s.get("a")
        for t in s.get("tasks") or []: owner[t.get("key")] = s.get("a")
    return [t for t in tasks or [] if india(t.get("a")) or (t.get("k") in owner and india(owner[t["k"]]))]


def drop_moved_on(tasks, stories, sid):
    """QA2-01: a ticket with no estimate whose home is a LATER sprint (SUP-49: in Sprint 25 and 27, home 27) is not an open task of the earlier sprint's Burndown.
    tasks: the sprint's burndown tasks [{k, e?, ...}]; stories: the map's stories [{key, sprint}]. A ticket with an estimate stays."""
    home = {x.get("key"): x.get("sprint") for x in stories or []}; n = int(sid[1:])
    def gone(t):
        h = home.get(t.get("k"))
        return bool(h and re.match(r"^S\d+$", h) and int(h[1:]) > n and not (t.get("e") or 0) > 0)
    return [t for t in tasks or [] if not gone(t)]


def success(tasks, ad=None, end=None):
    """(closed, committed) for Sprint success: every committed task, closed whenever it closed"""
    return sum(1 for t in tasks or [] if is_closed(t, ad, end)), len(tasks or [])


def person(sprint_id, wd, name, p, leave, at_ist, tasks=None, end=None):
    """one person's numbers on the Burndown page. p = {E, logs{date:h}, burn{date:h}, over?}; tasks: the sprint's task list (for the open-task rule)"""
    CAP = cap_of(sprint_id, wd); tot = len(wd) * DH
    lv = leave_by_day(leave, name, wd); leaveH = sum(lv.values())
    kl = max(0, CAP - leaveH) / (tot - leaveH) if tot - leaveH > 0 else 0
    avail = [(DH - lv.get(d, 0)) * kl for d in wd]; capP = sum(avail)
    el = elapsed_hours(wd, at_ist)

    def used_at(h):
        u, rest = 0.0, max(0, h)
        for a in avail:
            if rest <= 1e-9: break
            t = min(DH, rest); u += a * t / DH; rest -= t
        return u
    day = at_ist[:10]; lim = day      # logs count up to the real as-of day, even after the last working day
    logged = sum(h for d, h in p["logs"].items() if d <= lim); burned = sum(h for d, h in p["burn"].items() if d <= lim)
    used = used_at(el); remain = max(0, p["E"] - burned); left = max(0, capP - used); gap = remain - left
    over = max(0, p["over"]) if p.get("over") is not None else max(0, logged - burned)
    exp = p["E"] * used / capP if capP > 0 else 0; miss = max(0, exp - logged)
    late = lim > wd[-1]
    if p["E"] <= .05: verdict = "No work planned"
    elif remain <= .05: verdict = "Completed"
    elif late: verdict = "Not completed"
    else: verdict = "Not achievable" if gap > .05 else "Achievable"
    openN = open_tasks(tasks, name, day, end); zero_open = verdict == "Completed" and openN > 0
    if zero_open: verdict = "Not completed" if late else "Achievable"        # nothing left on the estimates, but a task is not closed yet
    flag = "Not started" if el <= 0 else "Well behind pace" if miss > 8 else "Behind pace" if miss > .05 else "On pace"
    passed, upcoming = split_days(wd, lv, kl, at_ist)
    return dict(openN=openN, zero_open=zero_open, name=name, E=p["E"], cap=CAP, capP=capP, leaveH=leaveH, lv=lv, kl=kl, el=el, used=used, left=left, remain=remain, burned=burned, over=over, logged=logged,
                exp=exp, miss=miss, gap=gap, verdict=verdict, flag=flag, late=late, passed=passed, upcoming=upcoming, avail=avail, used_at=used_at, p=p)


def everyone_verdict(M):
    """The Everyone row of 'Can the work be finished?' (Fixer Q, 28 Dec 2026).
    While the sprint runs it follows the TEAM totals: Not achievable when the team's remaining estimate is more than the team's time left (0.05 h margin), else Achievable.
    A person short on their own tasks does not turn the team row; the page names them in a note instead (see short_people).
    After the sprint ends it mirrors the person rows: Not completed when any person still has remaining work or an open task (that person's row says Not completed), else Completed."""
    late = any(m["late"] for m in M.values())
    if not late: return "Not achievable" if sum(m["remain"] for m in M.values()) > sum(m["left"] for m in M.values()) + .05 else "Achievable"
    return "Not completed" if any(m["remain"] > .05 or m["verdict"] == "Not completed" for m in M.values()) else "Completed"


def short_people(M):
    """people whose own remaining estimate is more than their own time left (named in the note on the Everyone row while the sprint runs)"""
    return [n for n, m in M.items() if m["remain"] > .05 and m["gap"] > .05]


def sprint_days(start, first_work):
    """a sprint has ten working days, counted from its start (or from its first capacity day when that is earlier)"""
    d, out = d_(start if start < first_work else first_work), []
    while len(out) < 10:
        if d.weekday() < 5: out.append(iso(d))
        d += dt.timedelta(days=1)
    return out


def ideal_at(M, h):
    """the dashed line: every capacity day covers one equal chunk of each person's estimate; a person with no capacity burns nothing"""
    return sum(m["E"] * max(0, 1 - m["used_at"](h) / m["capP"]) if m["capP"] > 0 else m["E"] for m in M.values())


def remaining_at(M, wd, ad, el, h):
    """the blue line: each person's estimate minus the hours burned up to the point h (working hours since the first capacity day)"""
    tot = 0.0
    for m in M.values():
        burn = {d: v for d, v in m["p"]["burn"].items() if d <= ad}; cum = sum(v for d, v in burn.items() if d < wd[0]); pts = [(0, max(0, m["E"] - cum))]
        for i, d in enumerate(wd):
            if d > ad: continue
            cum += sum(v for x, v in burn.items() if x > (wd[i - 1] if i else "0000") and x <= d and x >= wd[0])
            pts.append((el if d == ad else (i + 1) * DH, max(0, m["E"] - cum)))
        cur = [y for x, y in pts if x <= h + 1e-9]; tot += cur[-1] if cur else m["E"]
    return tot


def split_days(wd, lv, kl, at_ist):
    """capacity days that have passed and days still to come, each with its capacity hours (the day in progress is split)"""
    last = wd[-1] + "T19:00"; at = last if at_ist > last else at_ist
    day, hh = at[:10], int(at[11:13]) + int(at[14:16]) / 60
    passed, left = [], []
    for d in wd:
        av = (DH - lv.get(d, 0)) * kl
        if av <= 0: continue
        if d < day: passed.append((d, av))
        elif d > day: left.append((d, av))
        else:
            done = av * max(0, min(DH, hh - WH0)) / DH
            if done > .005: passed.append((d, done))
            if av - done > .005: left.append((d, av - done))
    return passed, left


def half_up(x, places=1):
    """the page rounds halves up (0.25 -> 0.3); Python's round() would give 0.2"""
    from decimal import ROUND_HALF_UP
    return float(Decimal(repr(round(x, 9))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def runs(items, wd):
    """neighbouring working days with the same hours become one run"""
    out = []
    for d, h in items:
        if out and abs(out[-1][3] - h) < .05 and wd.index(d) == wd.index(out[-1][1]) + 1: out[-1][1] = d; out[-1][2] += 1
        else: out.append([d, d, 1, h])
    return out


def range_txt(a, b):
    if a == b: return mdn(a)
    return f"{mdn(a)} – {mdn(b)}"      # QA2-09: always the full form, Fri 18 Dec – Fri 25 Dec


def capacity_page(sprint_id, wd, stories, leave, names):
    """the Capacity page: per person original estimate (tasks of the sprint's stories; a story with no sub-tasks counts as one task), leave, capacity"""
    CAP = cap_of(sprint_id, wd); by, cnt = {}, {}
    for s in stories:
        if s["sprint"] != sprint_id: continue
        for t in (s["tasks"] if s["tasks"] else [{"a": s["a"], "h": s.get("own") or 0}]):
            by[t["a"]] = by.get(t["a"], 0) + (t.get("h") or 0); cnt[t["a"]] = cnt.get(t["a"], 0) + 1
    rows = []
    for n in names:
        lv = sum(leave_by_day(leave, n, wd).values()); rows.append(dict(n=n, h=by.get(n, 0), lv=lv, cap=max(0, CAP - lv), cnt=cnt.get(n, 0)))
    # QA1-06 / QA2-02: work with no assignee stays visible as its own 'Unassigned' row (estimate only, no capacity, no leave); the Team row adds up the PEOPLE only
    un = sum(h for n, h in by.items() if n in (None, "")) 
    if rows and un > .05: rows.append(dict(n="Unassigned", h=un, lv=0, cap=0, cnt=sum(c for n, c in cnt.items() if n in (None, "")), unassigned=True))
    return rows


# ---------- reading the numbers the page prints ----------
NUM = re.compile(r"[+−-]?\d+(?:\.\d+)?")


def plain(t): return re.sub(r"\s+", " ", t.replace(" ", " ")).strip()
def num(t): return float(re.search(r"\d+(?:\.\d+)?", t.replace("−", "-")).group(0)) * (-1 if re.match(r"\s*[−-]", t) else 1)


def check_arithmetic(line, names=()):
    """Every printed sum must be right: (a) - (b) = c, (x) x (y) = z, p + q + r = t, (a) / (b) = c. Returns None when right, else a message.
    The numbers are taken exactly as printed, so a line that only looks wrong because of rounding fails here too.
    A division is right when its result is the exact result rounded to the decimals printed."""
    t = plain(line)
    if "=" not in t: return None
    if re.match(r"^Sum of (\d+ )?(the )?original estimates? =", t): return None        # a count of tasks, not arithmetic
    for n in sorted(names, key=len, reverse=True): t = t.replace(n, " ")
    parts = t.split("=")
    # "(task A) + (task B) = (12 h) + (20 h) = 32 h": the rule in words, then the same sum with numbers; the numbers are what is checked
    if len(parts) >= 3 and not re.search(r"\d", parts[0]): return check_arithmetic("=".join(parts[1:]), names)
    lhs, rhs = parts[0], parts[1]
    if not re.search(r"\d", lhs) and not re.search(r"[+−×/]", rhs.replace("-", "−")): return None      # "Working hours that have passed so far = 16 hours": a statement, not a sum
    if not re.search(r"\d", lhs) and not re.search(r"\d", rhs): return None                            # "Pace target = (E / D) × d": the rule in letters
    ops = lambda s: re.findall(r"[+−×/]", s.replace("-", "−"))
    if not ops(lhs) and ops(rhs): lhs, rhs = rhs, lhs        # "7.5 = 8 − 0.5": the sum may stand on the right
    m = re.match(r"\s*([+−-]?)\s*(\d+(?:\.\d+)?)", rhs)
    if not m: return f"no result after '=' in: {line}"
    printed = m.group(2); want = Decimal(printed) * (-1 if m.group(1) in ("−", "-") else 1)
    toks = re.findall(r"\d+(?:\.\d+)?|[+−×/]", lhs.replace("-", "−"))
    if not toks: return f"nothing to add up in: {line}"
    if sum(1 for x in toks if x[0].isdigit()) < 2 and "/" not in toks: return None      # "(original estimate) − (hours logged, never below 0) = 48.9 hours": a rule in words, not a sum of numbers
    expr = " ".join(f"Decimal('{x}')" if x[0].isdigit() else {"+": "+", "−": "-", "×": "*", "/": "/"}[x] for x in toks)
    try: got = eval(expr, {"Decimal": Decimal})
    except (SyntaxError, InvalidOperation, ZeroDivisionError) as e: return f"cannot read {line!r}: {e}"
    if "/" in toks:
        places = len(printed.split(".")[1]) if "." in printed else 0
        return None if abs(got - want) <= Decimal("0.5") * Decimal(10) ** -places + Decimal("1e-12") else f"printed {line!r} but the numbers give {got:.6f}"
    return None if got == want else f"printed {line!r} but the numbers give {got}, not {want}"
