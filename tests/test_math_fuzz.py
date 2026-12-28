"""Try to break the maths: hundreds of made-up sprints (random people, estimates, logs, leave, clock times, open tasks and corrupt entries) are put on the page,
and every number on Burndown (per person and overall), on Capacity and in the (i) boxes, and every line of every math panel, is compared with the independent model in mathmodel.py.
Every printed sum is also checked on its own: the numbers as printed must add up exactly.
A failure prints the seed, so the exact sprint can be rebuilt:  FUZZ_SEED=<n> FUZZ_N=1 python3 -m pytest tests/test_math_fuzz.py -k burndown
FUZZ_N sets how many sprints to try (default 160 per page); a long run before a release can use FUZZ_N=3000."""
import datetime as dt, json, os, random, re
import pytest
import mathmodel as mm, mathdriver as md

pytestmark = pytest.mark.math

N = int(os.environ.get("FUZZ_N", "160")); SEED0 = int(os.environ.get("FUZZ_SEED", "1000"))
POOL = ["Nikita", "Sumit", "Aditi", "Abhishek", "Rushikesh", "Nitin", "Chetan", "Rujin", "O'Brien <b>", 'Ann "Q" & Co', "Zoë Ñandú", "A|B", "Dev 2"]
TEAM = ["Nikita", "Sumit", "Aditi", "Abhishek", "Rushikesh", "Chetan", "Nitin", "Rujin"]       # the names the Capacity page knows
TOL = .0501        # the page prints one decimal, so a printed number may be up to 0.05 away from the exact one
day = lambda s, n: mm.iso(mm.d_(s) + dt.timedelta(days=n))


def pick_time(rng, sp):
    wd = sp["wd"]; r = rng.random(); first, last = wd[0], wd[-1]
    if r < .08: return day(first, -rng.randint(1, 3)) + "T10:30"                                                    # before capacity starts
    if r < .16: return f"{rng.choice(wd)}T{rng.choice(['11:00', '19:00', '10:59', '19:01', '15:00'])}"              # exact edges of the working day
    if r < .24: return day(last, rng.randint(1, 4)) + f"T{rng.randint(9, 20):02d}:{rng.choice(['00', '30'])}"       # after the sprint
    d = rng.choice(wd); return f"{d}T{rng.randint(9, 20):02d}:{rng.randint(0, 59):02d}"


def hours(rng, big=12):
    return round(rng.randint(1, big * 4) / 4, 2) if rng.random() < .8 else round(rng.uniform(.1, big), 2)


def gen_people(rng, sp, names, at):
    """people with estimates, logs and burn up to the as-of day (nobody can log time in the future), and the sprint's task list"""
    out, tasks, days = {}, [], sp["wd"]; n = 0
    plan_day, after = day(days[0], -1), day(days[-1], 1)
    usable = [d for d in days + [plan_day, after] if d <= at[:10]]
    for name in names:
        ts = [{"e": rng.choice([0, 1, 2, 3, 4, 6, 8, 12, round(rng.uniform(.5, 30), 2)])} for _ in range(rng.randint(0, 4))]
        E = float(rng.choice([0, 0.5, 4, 8, 16, 24, 40, 56, 64, 72, 100, round(rng.uniform(1, 130), 2)])) if not ts or rng.random() < .5 else round(sum(t["e"] for t in ts), 2)
        logs, burn, cum = {}, {}, 0.0
        for d in (sorted(set(rng.sample(usable, rng.randint(0, min(len(usable), 7))))) if usable else []):
            h = hours(rng); logs[d] = h; b = min(h, max(0.0, E - cum)); cum += b
            if b > 0: burn[d] = round(b, 2)
        out[name] = {"E": E, "logs": logs, "burn": burn}
        if rng.random() < .25 and logs: out[name]["over"] = round(max(0, sum(logs.values()) - sum(burn.values())), 2)
        for t in ts:
            n += 1; closed = rng.random() < .5
            tasks.append({"k": f"PROD-{9000 + n}", "a": name, "e": t["e"], "d": (rng.choice(usable) if usable else None) if closed else None, "ty": "Sub-task"})
    return out, tasks


def gen_leave(rng, sp, names):
    wd = sp["wd"]; extra = [day(wd[0], -1), day(wd[-1], 3), "2026-12-19"]
    L = []
    for n in names:
        if rng.random() < .55:
            for d in rng.sample(wd + extra, rng.randint(1, min(len(wd), 7))): L.append({"name": n, "date": d, "hours": rng.choice([.5, 1, 2, 2.5, 3, 4, 6, 8, 8, 8])})
    for _ in range(rng.randint(0, 3) if rng.random() < .5 else 0):      # corrupt entries the page must ignore, never crash on
        bad = rng.choice(["zero", "negative", "text", "none", "string", "toolong", "baddate", "noname", "junk", "dup"])
        d, n = rng.choice(wd), rng.choice(names)
        L.append({"zero": {"name": n, "date": d, "hours": 0}, "negative": {"name": n, "date": d, "hours": -3}, "text": {"name": n, "date": d, "hours": "abc"}, "none": {"name": n, "date": d, "hours": None},
                  "string": {"name": n, "date": d, "hours": "4"}, "toolong": {"name": n, "date": d, "hours": 12}, "baddate": {"name": n, "date": "2026-13-45", "hours": 4}, "noname": {"date": d, "hours": 4},
                  "junk": rng.choice([None, 5, "x", [1]]), "dup": {"name": n, "date": d, "hours": rng.choice([2, 3.5])}}[bad])
    return L


def scenario(seed):
    rng = random.Random(seed); sid = rng.choice(["S23", "S24", "S25", "S26"]); sp = md.SPRINTS[sid]
    names = rng.sample(POOL, rng.randint(1, 6)); at = pick_time(rng, sp)
    people, tasks = gen_people(rng, sp, names, at); L = gen_leave(rng, sp, names)
    page_leave = {"_all": L} if rng.random() < .65 else {sid: L}      # the Leave page's own list, or an older per-sprint list
    return dict(seed=seed, sid=sid, sp=sp, names=names, at=at, people=people, tasks=tasks, leave_raw=L, leave_page=page_leave)


def model_leave(L):
    """what counts: entries a person could have made. A numeric string such as "4" is read as 4 hours, like everywhere on the page."""
    out = []
    for x in L:
        h = mm.valid_leave(x)
        if h is not None: out.append({"name": x["name"], "date": x["date"], "hours": h})
    return out


def close(a, b): return abs(a - b) <= TOL
def bar_numbers(t):
    m = re.search(r"([\d.]+) h of ([\d.]+) h \((\d+)%\)", t); return float(m.group(1)), float(m.group(2)), int(m.group(3))


def models(sc):
    M, leave = {}, model_leave(sc["leave_raw"])
    for n in sc["names"]:
        p = sc["people"][n]
        if p["E"] <= 0 and not p["logs"]: continue
        M[n] = mm.person(sc["sid"], sc["sp"]["wd"], n, p, leave, sc["at"], sc["tasks"], sc["sp"]["end"])
    return M


def check_bd(pg, sc):
    """returns a list of problems (empty when the page agrees with the model)"""
    page = md.bd_scenario(sc["sid"], sc["people"], sc["leave_page"], sc["at"], tasks=sc["tasks"])
    try: plan, log, panels = md.load_bd(pg, page)
    except Exception as e: return [f"page did not draw: {str(e)[:160]}"] + list(getattr(pg, "errors", []))[-2:]
    return compare_bd(pg, sc, plan, log, panels)


def compare_bd(pg, sc, plan, log, panels):
    """the page as it is now (tables and opened panels) against the model of the same sprint"""
    probs = []; sid, wd = sc["sid"], sc["sp"]["wd"]; names = sc["names"]; M = models(sc)
    rows = {r[0]: r for r in plan}; lrows = {r[0]: r for r in log}
    if not M:
        if rows: probs.append("the page lists people although nobody has an estimate or a log")
        return probs
    if set(rows) - {"Everyone"} != set(M): probs.append(f"people on the page {sorted(set(rows) - {'Everyone'})} differ from the model {sorted(M)}"); return probs
    for n, m in M.items():
        r, l = rows[n], lrows.get(n)
        for i, key in ((1, "capP"), (2, "E"), (3, "remain"), (4, "left")):
            if not close(float(r[i]), m[key]): probs.append(f"{n}: table {key} {r[i]} vs model {m[key]:.3f}")
        if not r[5].startswith(m["verdict"]): probs.append(f"{n}: verdict {r[5]!r} vs model {m['verdict']}")
        if m["zero_open"] and ("All hours logged" not in r[5] or f"{m['openN']} open" not in r[5]): probs.append(f"{n}: the open-task note is missing: {r[5]!r}")
        if l:
            for i, key in ((1, "logged"), (2, "over"), (3, "exp"), (4, "miss"), (5, "leaveH")):
                if not close(mm.num(l[i]), m[key]): probs.append(f"{n}: logging table {key} {l[i]} vs model {m[key]:.3f}")
            if l[6] != m["flag"]: probs.append(f"{n}: flag {l[6]!r} vs model {m['flag']}")
    if len(M) > 1:
        ev = rows["Everyone"]
        for i, key in ((1, "capP"), (2, "E"), (3, "remain"), (4, "left")):
            # the table must add up as printed (QA1-12): the Everyone cell is the exact total, or, when the printed people would not add up to it, the sum of the printed people
            exact = sum(m[key] for m in M.values()); printed = sum(float(r[i]) for n, r in rows.items() if n != "Everyone")
            if not (close(float(ev[i]), exact) or (abs(float(ev[i]) - printed) < .001 and abs(float(ev[i]) - exact) <= TOL * len(M))): probs.append(f"Everyone {key}: {ev[i]} vs {exact:.3f} (printed people add up to {printed:.1f})")
        want = mm.everyone_verdict(M)      # team totals while the sprint runs, the people rows after it ended (rule in tests/mathmodel.py)
        if not ev[5].startswith(want): probs.append(f"Everyone verdict {ev[5]!r} vs model {want}")
    # the math panels
    by = {p["key"].split("|", 2)[2]: p for p in panels}
    for n in list(M) + (["Everyone"] if len(M) > 1 else []):
        if n not in by: probs.append(f"{n}: the math panel did not open"); continue
        blocks = {b["p"]: b for b in by[n]["blocks"]}
        for b in by[n]["blocks"]:
            for line in b["lines"]:
                msg = mm.check_arithmetic(line, names)
                if msg: probs.append(f"{n} / {b['p']}: {msg}")
        if n == "Everyone":
            tot = lambda k: sum(m[k] for m in M.values())
            for key, k in (("capacity", "capP"), ("estimate", "E"), ("remaining", "remain"), ("left", "left")):
                if not close(mm.num(blocks[key]["value"]), tot(k)): probs.append(f"Everyone panel {key} {blocks[key]['value']} vs model {tot(k):.3f}")
            continue
        m = M[n]
        for key, k in (("capacity", "capP"), ("estimate", "E"), ("remaining", "remain"), ("left", "left")):
            if not close(mm.num(blocks[key]["value"]), m[k]): probs.append(f"{n} panel {key} {blocks[key]['value']} vs model {m[k]:.3f}")
        if not blocks["verdict"]["value"].startswith(m["verdict"]): probs.append(f"{n} panel verdict {blocks['verdict']['value']!r} vs model {m['verdict']}")
        nums = re.findall(r"\d+(?:\.\d+)?", blocks["left"]["lines"][0])
        if len(nums) >= 2 and not close(float(nums[1]), m["used"]): probs.append(f"{n}: 'already passed' {nums[1]} vs model {m['used']:.3f}")
        ch = {k: v for k, v in blocks["left"]["chips"]}
        tile = next((x for x in by[n]["tiles"] if x[0] == "Time left"), None); mday = re.search(r"([\d.]+) working days?", tile[2]) if tile else None      # the summary tile turns the time left into working days
        if m["left"] > .5 and (not mday or abs(float(mday.group(1)) * 8 * m["kl"] - m["left"]) > .05 * 8 * m["kl"] + .02): probs.append(f"{n}: 'Time left' tile {tile!r} does not give the time left {m['left']:.2f}")
        for key, seq, label in (("passed", m["passed"], "Passed "), ("left", m["upcoming"], "Left ")):      # the days named as passed and left are the model's
            got = ch.get(key, ""); got = got[len(label):] if got.startswith(label) else got
            probs += compare_runs(n, key, got.replace("none yet", "none"), mm.runs(seq, wd), m["kl"])
    if pg.evaluate("() => /NaN|undefined|Infinity|\\bnull\\b/.test(document.querySelector('#v-bd').innerText)"): probs.append("the page prints NaN, undefined, Infinity or null")
    probs += check_widgets(pg, sc)
    probs += check_chart(pg, sc, M)
    probs += check_overall(pg, sc, M)
    probs += check_info_boxes(pg, sc, M)
    return probs


def check_widgets(pg, sc):
    """Sprint day, Capacity day and Sprint success at the top of the page"""
    probs = []; sp = sc["sp"]; wd = sp["wd"]; sd = mm.sprint_days(sp["start"], wd[0]); ad = sc["at"][:10]; end = sp["end"]
    sdn = len([d for d in sd if d <= ad]); cdn = len([d for d in wd if d <= ad]); over = ad > sd[-1]
    want_sprint = "Not started" if not sdn else "Complete" if over else f"{sdn} of 10"
    # QA3-04 (27 Dec): Sprints 20 to 23 hold a fixed 64 h = 8 capacity days, so the widget never says 10 of 10 next to 64 h; later sprints use their own working days
    nm = 8 if int("".join(c for c in str(sp.get("id", "S99")) if c.isdigit()) or 99) <= 23 else len(wd); cdn = min(cdn, nm)
    want_cap = "Not started" if not sdn else "Complete" if over else "Planning" if not cdn else f"{cdn} of {nm}"
    # Sprint success is worked out once in Python (retro_pdf.success_of, written into burndown.json; F01, 24 Dec 2026): the page shows the file's numbers.
    # The made-up sprints carry the model's count in that field (mathdriver.bd_scenario); real data from a pull before the change has none, and the page then says so.
    fs = pg.evaluate("BD[selOne] && BD[selOne].success || null")
    if fs is None: nC, nT, none = 0, 0, True
    else: nC, nT, none = fs["closed"], fs["committed"], False
    if fs is not None and sc.get("tasks") and not sc.get("real"):      # a made-up sprint: the written count is the independent model's
        mC, mT = mm.success(sc["tasks"], ad, end)
        if (mC, mT) != (nC, nT): probs.append(f"Sprint success in the data {nC}/{nT} vs model {mC}/{mT}")
    want_pct = "Not worked out" if none else "No tasks" if not nT else f"{int(nC / nT * 1000 + .5) / 10:g}%"
    got = pg.evaluate("() => ({ sprint: document.querySelector('#wsprint b').innerText.replace(/\\s+/g, ' ').trim(), cap: document.querySelector('#wcap b').innerText.replace(/\\s+/g, ' ').trim(), pct: document.querySelector('#wsuccess b').innerText.replace(/\\s+/g, ' ').trim(), sub: document.querySelector('#wsuccess em').innerText.trim() })")
    if got["sprint"] != want_sprint: probs.append(f"Sprint day widget {got['sprint']!r} vs model {want_sprint!r}")
    if got["cap"] != want_cap: probs.append(f"Capacity day widget {got['cap']!r} vs model {want_cap!r}")
    if got["pct"].replace(" ", "") != want_pct.replace(" ", ""): probs.append(f"Sprint success widget {got['pct']!r} vs model {want_pct!r}")
    if nT and not got["sub"].startswith(f"{nC} closed / {nT} committed"): probs.append(f"Sprint success note {got['sub']!r} vs model {nC} closed / {nT} committed")
    return probs


def check_chart(pg, sc, M):
    """the two lines of the chart on every sprint day: ideal pace and remaining estimate, from the numbers the hover card shows"""
    probs = []; sp = sc["sp"]; wd = sp["wd"]; sd = mm.sprint_days(sp["start"], wd[0]); plan = len([d for d in sd if d < wd[0]])
    days = pg.evaluate("() => BDV ? BDV.days.map(x => ({ i: x.i, rem: x.rem, ideal: x.ideal })) : null")
    if days is None: return ["no chart data although people are listed"]
    el = next(iter(M.values()))["el"]; ad = sc["at"][:10]
    if len(days) != len(sd): return [f"chart has {len(days)} days, the sprint has {len(sd)}"]
    for x in days:
        i = x["i"]; h = 0 if i < plan else min((i - plan + 1) * 8, el)
        want_i, want_r = mm.ideal_at(M, h), mm.remaining_at(M, wd, ad, el, h)
        if not close(x["ideal"], want_i): probs.append(f"chart day {i + 1}: ideal pace {x['ideal']:.2f} vs model {want_i:.2f}")
        if not close(x["rem"], want_r): probs.append(f"chart day {i + 1}: remaining estimate {x['rem']:.2f} vs model {want_r:.2f}")
    html = pg.evaluate("() => document.querySelector('#v-bd').innerHTML")
    if "NaN" in html or "Infinity" in html or "undefined" in html: probs.append("the page (including its chart paths) holds NaN, Infinity or undefined")
    return probs


def compare_runs(n, key, got, runs, kl):
    """'Fri 13 Nov (1.9 h), Mon 16 Nov – Fri 20 Nov' against the model's runs: the same days in the same order; the hours of a part day within the rounding of one decimal"""
    items = [] if got == "none" else got.split(", "); want = []
    for a, b, k, h in runs: want.append((mm.range_txt(a, b), None if abs(h - 8 * kl) <= .05 else (h, k)))
    if len(items) != len(want): return [f"{n}: {key} days {got!r} vs model {[w[0] for w in want]}"]
    for it, (rng, hk) in zip(items, want):
        m = re.match(r"^(.*?)(?: \(([\d.]+) h( a day)?\))?$", it)
        if m.group(1) != rng: return [f"{n}: {key} days {got!r}: {m.group(1)!r} vs model {rng!r}"]
        if (m.group(2) is None) != (hk is None): return [f"{n}: {key} days {got!r}: the hours note differs for {rng}"]
        if hk and abs(float(m.group(2)) - hk[0]) > .0501: return [f"{n}: {key} days {got!r}: {m.group(2)} h vs model {hk[0]:.3f} h for {rng}"]
        if hk and bool(m.group(3)) != (hk[1] > 1): return [f"{n}: {key} days {got!r}: 'a day' wording for {rng}"]
    return []


def check_overall(pg, sc, M):
    """the Overall view: the three bars and the 'How this is worked out' list"""
    probs = []; names = sc["names"]
    pg.evaluate("() => { bdView = 'overall'; renderBd(); }")
    if not M: return probs
    bars = {t.split("\n")[0].strip(): t for t in pg.locator("#capov .cb").all_inner_texts()}
    cap = sum(m["capP"] for m in M.values())
    for key, k in (("Capacity used", "used"), ("Capacity left", "left"), ("Remaining estimate", "remain")):
        v, c, pc = bar_numbers(bars[key]); want = sum(m[k] for m in M.values())
        if not close(v, want): probs.append(f"Overall {key} {v} vs model {want:.3f}")
        if not close(c, cap): probs.append(f"Overall capacity {c} vs model {cap:.3f}")
        if cap > 0 and abs(pc - min(100, max(0, want / cap * 100))) > 1.01: probs.append(f"Overall {key}: {pc}% vs model {want / cap * 100:.1f}%")
    for li in pg.locator("#capov .calc li span").all_inner_texts():
        msg = mm.check_arithmetic(li, names)
        if msg: probs.append("Overall list: " + msg)
    pg.evaluate("() => { bdView = 'person'; renderBd(); }")
    return probs


CALC_KEYS = ["capcol", "left", "leave", "missing", "expected", "over", "remaining", "ideal", "verdict", "success", "capday", "dgrid"]


def check_info_boxes(pg, sc, M):
    """the Calculation rows of every (i) box, for the whole team and for each person"""
    probs = []
    got = pg.evaluate("""keys => { const out = {}; if (!CALC) return out; const who0 = CALC.who;
      for (const who of ['Team'].concat(CALC.rs.map(r => r.name))) { CALC.who = who; out[who] = {}; for (const k of keys) { let c = null; try { c = calcFor(k); } catch (e) { c = { rows: [['error', String(e)]] }; } out[who][k] = c ? c.rows : null; } }
      CALC.who = who0; return out; }""", CALC_KEYS)
    for who, d in got.items():
        for k, rows in d.items():
            for label, val in rows or []:
                if label == "error": probs.append(f"info box {k} for {who}: {val}"); continue
                msg = mm.check_arithmetic(str(val), sc["names"])
                if msg: probs.append(f"info box {k} for {who}: {msg}")
    return probs


# ---------------------------------------------------------------- the Capacity page
def cap_names(sid, by):
    n = int(sid[1:])
    if n >= 25: return ["Nikita", "Sumit", "Aditi", "Abhishek", "Rushikesh"] + (["Nitin"] if by.get("Nitin", 0) > 0 else [])
    if sid == "S24": return ["Nikita", "Sumit", "Aditi", "Abhishek", "Rushikesh", "Nitin"]
    return [x for x in TEAM if by.get(x, 0) > 0]


def cap_scenario(seed):
    rng = random.Random(seed); sid = rng.choice(["S23", "S24", "S25", "S26"]); sp = md.SPRINTS[sid]
    names = rng.sample(TEAM, rng.randint(1, 6)); L = gen_leave(rng, sp, names)
    stories = []
    for i, n in enumerate(rng.sample(TEAM, rng.randint(1, 6)) + rng.sample(TEAM, rng.randint(0, 3))):
        tasks = [{"a": rng.choice(names + [n]), "h": rng.choice([0, 1, 2, 3, 4, 6, 8, round(rng.uniform(.5, 30), 2)]), "st": 0} for _ in range(rng.randint(0, 5))]
        stories.append({"key": f"PROD-{8000 + i}", "title": f"Story {i}", "sprint": rng.choice([sid, sid, sid, "S22"]), "a": n, "own": rng.choice([0, 4, 8.5]), "tasks": tasks, "sp": None, "s": "Backlog", "epic": None})
    return dict(seed=seed, sid=sid, sp=sp, names=names, leave_raw=L, leave_page={"_all": L} if rng.random() < .65 else {sid: L}, stories=stories, at=pick_time(rng, sp))


def check_cap(pg, sc):
    probs = []; sid, wd = sc["sid"], sc["sp"]["wd"]; sp = sc["sp"]
    page = dict(id=sid, name=sp["name"], start=sp["start"], end=sp["end"], win=sp["win"], stories=sc["stories"], leave=sc["leave_page"], asofIso=md.ist_to_iso(sc["at"]), open=["Team"] + TEAM)
    try: pg.evaluate(md.SET_CAP, page); pg.wait_for_selector("table.capx, .empty")
    except Exception as e: return [f"page did not draw: {str(e)[:160]}"] + list(getattr(pg, "errors", []))[-2:]
    by = {}
    for s in sc["stories"]:
        if s["sprint"] != sid: continue
        for t in (s["tasks"] if s["tasks"] else [{"a": s["a"], "h": s["own"]}]): by[t["a"]] = by.get(t["a"], 0) + (t["h"] or 0)
    names = cap_names(sid, by)
    rows = mm.capacity_page(sid, wd, sc["stories"], model_leave(sc["leave_raw"]), names)
    if not pg.locator("table.capx").count():
        if rows: probs.append("the page shows no table although the model has people")
        return probs
    table = pg.evaluate(md.READ_TABLE, "table.capx"); got = {r[0]: r for r in table}
    if set(got) - {"Team"} != {r["n"] for r in rows}: return [f"people on the page {sorted(set(got) - {'Team'})} differ from the model {sorted(r['n'] for r in rows)}"]
    for r in rows:
        g = got[r["n"]]; d = r["h"] - r["cap"]
        if r.get("unassigned"):      # its own row: the estimate only, no capacity, no leave, and no over/under verdict
            if not close(float(g[1]), r["h"]): probs.append(f"Unassigned: table h {g[1]} vs model {r['h']:.3f}")
            continue
        for i, key in ((1, "h"), (2, "lv"), (3, "cap")):
            if not close(0.0 if g[i].strip() in ("–", "-", "—") else float(g[i]), r[key]): probs.append(f"{r['n']}: table {key} {g[i]} vs model {r[key]:.3f}")
        shown = g[4].split()[0]; val = 0.0 if shown == "0" else mm.num(shown) * (1 if "over capacity" in g[4] else -1 if "to spare" in g[4] else 0)      # QA2-05: '44 h to spare', '10 h over capacity', '0 h at capacity' 
        if abs(val - d) > TOL and abs(d) > .05: probs.append(f"{r['n']}: over/under {g[4]!r} vs model {d:+.2f}")
    tot = lambda k: sum(r[k] for r in rows if not r.get("unassigned"))      # the Team row adds up the people only
    for i, key in ((1, "h"), (2, "lv"), (3, "cap")):
        if not close(0.0 if got["Team"][i].strip() in ("–", "-", "—") else float(got["Team"][i]), tot(key)): probs.append(f"Team {key}: {got['Team'][i]} vs {tot(key):.3f}")
    panels = pg.evaluate(md.READ_PANELS); by_key = {p["key"].split("|", 2)[2]: p for p in panels}
    for who in [r["n"] for r in rows if not r.get("unassigned")] + ["Team"]:
        if who not in by_key: probs.append(f"{who}: the math panel did not open"); continue
        blocks = {b["p"]: b for b in by_key[who]["blocks"]}
        for b in by_key[who]["blocks"]:
            for line in b["lines"]:
                msg = mm.check_arithmetic(line, TEAM + POOL)
                if msg: probs.append(f"{who} / {b['p']}: {msg}")
        src = next((r for r in rows if r["n"] == who), None)
        for key, k in (("estimate", "h"), ("leave", "lv"), ("capacity", "cap")):
            want = src[k] if src else tot(k)
            if key not in blocks:      # 28 Dec: no zero filler, a panel with no leave has no leave block at all
                if key == "leave" and want < .05: continue
                probs.append(f"{who}: the {key} block is missing although the model has {want:.3f}"); continue
            if not close(0.0 if not re.search(r"\d", blocks[key]["value"]) and key == "leave" else mm.num(blocks[key]["value"]), want): probs.append(f"{who} panel {key} {blocks[key]['value']} vs model {want:.3f}")
        if src and src["lv"] > .05:                       # the leave chips add up to the leave shown
            chips = re.findall(r"<b>(\d+(?:\.\d+)?) h</b>", blocks["leave"]["noteHtml"].split('data-k="skip"')[0]); s = sum(float(x) for x in chips)
            if abs(s - src["lv"]) > .06: probs.append(f"{who}: leave chips add up to {s} but the leave is {src['lv']:.2f}")
    if pg.evaluate("() => /NaN|undefined|Infinity|\\bnull\\b/.test(document.querySelector('#v-cap').innerText)"): probs.append("the page prints NaN, undefined, Infinity or null")
    return probs


def run_many(pg, make, check, label, n=None):
    failures = []; n = n or N
    for i in range(n):
        seed = SEED0 + i; sc = make(seed); pg.errors.clear()
        probs = check(pg, sc)
        pg.errors[:] = [e for e in pg.errors if "ERR_FAILED" not in e]      # the check itself blocks data loads, so the page's own refresh poll reports a failed load
        if pg.errors: probs.insert(0, "script errors: " + "; ".join(pg.errors[:2])[:300])      # first: an error in the page explains the rest
        if probs: failures.append((seed, sc["sid"], sc["at"], probs[:4]))
    if failures:
        shown = "\n".join(f"  seed {s} ({sid}, {at}): " + " | ".join(p) for s, sid, at, p in failures[:12])
        pytest.fail(f"{label}: {len(failures)} of {n} made-up sprints disagree with the model. First ones:\n{shown}", pytrace=False)


@pytest.fixture
def fz(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    # the page looks for newer data every minute and redraws with it; a check puts its own made-up sprint on the page, so nothing else may be loaded behind its back
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())
    return pg


def test_burndown_fuzz(fz):
    run_many(fz, scenario, check_bd, "Burndown")


def test_capacity_fuzz(fz):
    run_many(fz, cap_scenario, check_cap, "Capacity")


def test_the_two_pages_agree_on_capacity(fz):
    """the same leave gives the same capacity on Burndown and on Capacity, for every person, in every kind of sprint"""
    bad = []
    for i in range(min(N, 120)):
        sc = scenario(SEED0 + 5000 + i); M = models(sc)
        if not M: continue
        stories = [{"key": f"PROD-{7000 + j}", "title": "S", "sprint": sc["sid"], "a": n, "own": 0, "tasks": [{"a": n, "h": sc["people"][n]["E"], "st": 0}], "sp": None, "s": "Backlog", "epic": None} for j, n in enumerate(M)]
        fz.evaluate(md.SET_BD, md.bd_scenario(sc["sid"], sc["people"], sc["leave_page"], sc["at"], tasks=sc["tasks"], open_panels=False)); fz.wait_for_selector("#tplan")
        bd = {r[0]: float(r[1]) for r in fz.evaluate(md.READ_TABLE, "#tplan")}
        page = dict(id=sc["sid"], name=sc["sp"]["name"], start=sc["sp"]["start"], end=sc["sp"]["end"], win=sc["sp"]["win"], stories=stories, leave=sc["leave_page"], asofIso=md.ist_to_iso(sc["at"]), open=[])
        fz.evaluate(md.SET_CAP, page); fz.wait_for_selector("table.capx, .empty")
        cap = {r[0]: float(r[3]) for r in fz.evaluate(md.READ_TABLE, "table.capx")}
        for n in M:
            if n in cap and n in bd and abs(cap[n] - bd[n]) > TOL: bad.append((sc["seed"], sc["sid"], n, bd[n], cap[n]))
    assert not bad, f"capacity differs between Burndown and Capacity: {bad[:6]}"


# ---------------------------------------------------------------- the checks must not be empty
def test_the_arithmetic_checker_knows_a_wrong_sum_from_a_right_one():
    good = ["(64 h) − (16 h of leave) = 48 h", "(9 working days) × (8 h a day) = 72 h", "Nikita 56 + Sumit 24 = 80 h", "(1 day × 8 h) + (2 days × 4 h) = 16 h", "(10 h) / (5) = 2 h", "81 / 85 = 0.953 = 95.3%",
            "7.5 = 8 − 0.5", "(54 h) − (56 h) = −2 h", "(120 h estimate) − (72 h capacity) = +48 h", "(40 h) − (1.3 h logged against the estimates) = 38.7 h", "Sum of 35 original estimates = 56 h",
            "Working hours that have passed since the sprint started = 16 hours", "(original estimate) − (hours logged, never below 0) = 48.9 hours"]
    bad = ["(40 h) − (1.3 h logged) = 38.8 h", "(9 working days) × (8 h a day) = 70 h", "Nikita 56 + Sumit 24 = 81 h", "(10 h) / (5) = 3 h", "(54 h) − (56 h) = 2 h", "(64 h) − (8 h of leave × 0.8) = 50 h"]
    for g in good: assert mm.check_arithmetic(g) is None, g
    for b in bad: assert mm.check_arithmetic(b), b


def test_the_fuzz_notices_a_page_that_rounds_every_number_on_its_own(fz):
    """the old behaviour printed each number to one decimal on its own, so some sums looked wrong; the fuzz must fail on that page"""
    fz.evaluate("() => { window.fitNums = (parts, total) => ({ p: parts.map(x => String(Math.round(x * 10) / 10)), t: String(Math.round(total * 10) / 10) }); }")
    with pytest.raises(pytest.fail.Exception): run_many(fz, scenario, check_bd, "Burndown", n=60)


def test_the_fuzz_notices_a_page_that_forgets_leave(fz):
    fz.evaluate("() => { window.leaveFor = () => []; }")      # the Burndown page forgets everyone's leave
    with pytest.raises(pytest.fail.Exception): run_many(fz, scenario, check_bd, "Burndown", n=60)


def test_every_worked_example_in_the_info_boxes_adds_up(fz):
    """the fixed examples in every (i) box are sums too"""
    texts = fz.evaluate("() => Object.entries(TT).flatMap(([k, d]) => ((d.math || []).flatMap(m => m.rows).map(r => [k, r[0], String(r[1])])).concat((d.rows || []).map(r => [k, r[1], String(r[2])])))")
    bad = []
    for k, label, val in texts:
        msg = mm.check_arithmetic(val)
        if msg: bad.append(f"{k}: {msg}")
    assert not bad, "\n".join(bad)
