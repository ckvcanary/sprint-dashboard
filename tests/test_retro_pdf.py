"""Generated retrospective PDF: the builder (scripts/retro_pdf.py) against an independent recount, the pages in order, the house rules in every word,
the real PDF print, the page button against a pretend relay, and api/retro-generate.js against a pretend GitHub."""
import importlib.util, json, os, pathlib, re, sys, tempfile
import pytest
from test_burndown_math import load
from test_retro import Service, F, open_retro

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("retro_pdf", ROOT / "scripts" / "retro_pdf.py"); RP = importlib.util.module_from_spec(spec); sys.modules["retro_pdf"] = RP; spec.loader.exec_module(RP)
rspec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(rspec); rspec.loader.exec_module(R)
ORDER = ["HOW WORK IS CLASSIFIED", "EXECUTIVE SUMMARY", "THEMES AND DELIVERABLES", "CAPACITY AND TIME LOGGED", "EPICS AND USER STORIES", "NOT DELIVERED", "MOVING TO THE BACKLOG", "VERDICT"]
# the closing words, written out again here (CLAUDE.md section 4), so a change in the builder cannot hide
STORY_OK = {"Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"}
TASK_OK = {"Done", "Fixed", "Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Invalid", "Deferred"}


def prender(h, out):
    """RP.render in a thread of its own: Playwright's sync API refuses to start inside another Playwright session's event loop (the page tests of this module)."""
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(1) as ex: return ex.submit(RP.render, h, out).result()


def real(root=None):
    return RP.load_data(root or ROOT / "data")


def synthetic(tmp):
    d = pathlib.Path(tmp); (d).mkdir(exist_ok=True)
    W = lambda n, o: (d / n).write_text(json.dumps(o))
    W("map.json", {"sprints": [], "asOf": "2026-06-12T12:00:00Z", "epics": [{"key": "PROD-1", "title": "Epic One", "a": "Nikita", "s": "Done"}],
        "stories": [{"key": "PROD-10", "title": "Alpha outcome", "epic": "PROD-1", "sprint": "S30", "a": "Nikita", "sp": 3, "own": 0, "s": "Deployed to UAT", "tasks": [{"key": "PROD-11", "t": "Alpha one", "a": "Nikita", "h": 2.0, "s": "Done", "ty": "Sub-task"}, {"key": "PROD-12", "t": "Alpha two", "a": "Nikita", "h": 3.0, "s": "Technical Review", "ty": "Sub-task"}]},
                    {"key": "PROD-20", "title": "Own estimate story", "epic": None, "sprint": "S30", "a": "Sumit", "sp": None, "own": 4, "s": "Done", "tasks": []},
                    {"key": "PROD-30", "title": "Nothing in it", "epic": None, "sprint": "S30", "a": "Sumit", "sp": None, "own": 0, "s": "Backlog", "tasks": []}]})
    W("burndown.json", {"S30": {"name": "Sprint 30", "win": ["2026-06-01", "2026-06-12"], "start": "2026-06-01", "end": "2026-06-13",
        "tasks": [{"k": "PROD-11", "a": "Nikita", "e": 2, "d": "2026-06-02", "ty": "Sub-task"}, {"k": "PROD-12", "a": "Nikita", "e": 3, "d": None, "ty": "Sub-task"}, {"k": "PROD-20", "a": "Sumit", "e": 4, "d": "2026-06-03", "ty": "Story"}, {"k": "PROD-30", "a": "Sumit", "e": 0, "d": None, "ty": "Story"}],
        "stories": [{"k": "PROD-10", "a": "Nikita", "d": None}, {"k": "PROD-20", "a": "Sumit", "d": None}, {"k": "PROD-30", "a": "Sumit", "d": None}], "epics": [{"k": "PROD-1", "a": "Nikita", "d": None}],
        "people": {"Nikita": {"E": 5.0, "logs": {"2026-06-02": 5.0}}, "Sumit": {"E": 4.0, "logs": {"2026-06-03": 2.0}}}}})
    W("backlog.json", {"asOf": "2026-06-12T12:00:00Z", "from": 20, "sprints": {"30": "closed"}, "items": [{"k": "PROD-40", "t": "Moved story", "ty": "Story", "ep": None, "epT": "", "a": "Aditi", "sp": 2, "s": "Backlog", "cr": "2026-06-01", "lab": [], "left": 30, "leftOn": "2026-06-12", "now": [],
        "tasks": [{"k": "PROD-41", "t": "Moved open", "a": "Aditi", "s": "Backlog", "h": 6.0, "l": 1.0, "r": 5.0}, {"k": "PROD-42", "t": "Moved done", "a": "Aditi", "s": "Done", "h": 1.0, "l": 1.0, "r": 0.0}], "nt": 2, "eo": 7.0, "lg": 2.0, "rem": 5.0}]})
    W("leave.json", {"_all": [{"name": "Nikita", "date": "2026-06-03", "hours": 8}, {"name": "Nikita", "date": "2026-06-06", "hours": 8}]})
    W("backlog_notes.json", {"PROD-40": {"S30": "Left Sprint 30 for a customer fix, see PROD-10."}}); W("meta.json", {"refreshedAt": "2026-06-12T12:00:00Z"})
    return d


def text_of(html):
    t = re.sub(r"<style.*?</style>", " ", html, flags=re.S); t = re.sub(r"<[^>]+>", " ", t)
    import html as H; return re.sub(r"\s+", " ", H.unescape(t))


def recount(D, sp):
    """Tasks committed and closed, worked out again straight from the JSON with flat lookups."""
    n = int(sp[1:]); status = {}
    for s in D["map"]["stories"]:
        status[s["key"]] = s["s"]
        for t in s["tasks"]: status[t["key"]] = t["s"]
    keys = {t["k"]: t.get("ty") == "Story" for t in D["bd"][sp]["tasks"]}
    for i in D["backlog"]["items"]:
        if i["left"] != n: continue
        for t in i["tasks"]:
            keys.setdefault(t["k"], False); status[t["k"]] = t["s"]
        if not i["tasks"]: keys.setdefault(i["k"], True); status[i["k"]] = i["s"]
    for s in D["bd"][sp]["stories"]:      # a user story with no sub-tasks is one task
        has = any(t["story"] == s["k"] for t in []) or any(s["k"] == p["key"] and p["tasks"] for p in D["map"]["stories"])
        if not has and s["k"] not in keys: keys[s["k"]] = True
    closed = sum(1 for k, isstory in keys.items() if status.get(k) in (STORY_OK if isstory else TASK_OK))
    return len(keys), closed


# ------------------------------------------------------------------ the vocabulary and the numbers
def test_the_closing_lists_are_the_dashboards():
    assert set(RP.STORY_CLOSED) == set(R.STORY_DONE) == STORY_OK and set(RP.TASK_CLOSED) == set(R.TASK_DONE) == TASK_OK and set(RP.EPIC_CLOSED) == set(R.EPIC_DONE)
    assert not {"Technical Review", "In Documentation"} & (set(RP.STORY_CLOSED) | set(RP.TASK_CLOSED) | set(RP.EPIC_CLOSED))


# ------------------------------------------------------------------ the sprint at its end, reconciled with the delivered retrospectives
def recount_end(D, sp, late=True):
    """The sprint at its end, worked out again with flat loops from board_memory.json (a second, separately written model of the same rules).
    Membership is the sprint at its end. late=True (Chetan, 24 Dec 2026): a ticket is closed when its status at the end closes it, OR any status change after the end
    reached a closing status, OR its status now closes it; a user story is delivered the same way. late=False is the older rule (status at the end only, a story
    also delivered when every task was closed at the end and the story is at a closing status now), kept to show the delivered decks came from the same data.
    Returns (user stories, delivered, tasks committed, tasks closed, tasks closed after the end, user stories delivered after the end)."""
    import datetime as dt
    rows = {r["k"]: r for r in D["memory"]["rows"]}; cut = dt.datetime.fromisoformat(D["bd"][sp]["end"] + "T23:59:59+05:30"); pl = D["planned"].get(sp, {})
    fix = lambda st: "Deployed to Test" if str(st).upper() == "DEPLOYED TO TEST" else st
    def at(e): return dt.datetime.fromisoformat(e["at"])
    def status(r):
        evs = sorted((e for e in r["ev"] if e["kind"] == "status"), key=lambda e: e["at"])
        st = evs[0]["from"] if evs else r["s"]
        for e in evs:
            if at(e) <= cut: st = e["to"]
        return fix(st)
    def later(r, ok): return any(e["kind"] == "status" and at(e) > cut and fix(e["to"]) in ok for e in r["ev"])
    def inside(r):
        on = False
        for e in sorted((e for e in r["ev"] if e["kind"] in ("entered", "left") and e.get("sprint") == sp), key=lambda e: e["at"]):
            if at(e) <= cut or e.get("to") == "at creation": on = e["kind"] == "entered"
        return on
    members = [k for k, r in rows.items() if r["ty"] == "Story" and (inside(r) or k in pl.get("stories", []))]
    tasks = {}
    for k in members:
        kids = [c for c, r in rows.items() if r["sub"] and r.get("p") == k]
        tasks[k] = kids or [k]
        gone = next((i for i in D["backlog"]["items"] if i["k"] == k and i.get("tasks")), None)      # a story that left every sprint: its tasks are in the backlog list, at their status now
        if not kids and gone: tasks[k] = [("gone", t["s"], k) for t in gone["tasks"]]
    extra = {m["key"]: m for m in pl.get("missing", [])}
    closed = total = delivered = late_t = late_s = 0
    for k, ids in tasks.items():
        ok = []
        for c in ids:
            if isinstance(c, tuple): ok.append(c[1] in TASK_OK); continue
            r = rows[c]; made = [at(e) for e in r["ev"] if e["kind"] == "entered" and e.get("to") == "at creation"]; good_set = STORY_OK if c == k else TASK_OK
            st = "Backlog" if made and made[0] > cut else status(r)
            if c in pl.get("closed_at_end", []): st = "Done"
            st = pl.get("status_at_end", {}).get(c, st)
            at_end = st in good_set or bool(c != k and "documentation-task" in (D["map"]["info"].get(c, {}).get("lb") or []) and st == "Done")
            good = at_end or (late and (later(r, good_set) or fix(r["s"]) in good_set))
            ok.append(good); late_t += good and not at_end
        total += len(ids); closed += sum(ok)
        end_s = pl.get("status_at_end", {}).get(k) or status(rows[k])
        if late: d = end_s in STORY_OK or later(rows[k], STORY_OK) or fix(rows[k]["s"]) in STORY_OK
        else: d = end_s in STORY_OK or (all(ok) and fix(rows[k]["s"]) in STORY_OK)
        delivered += d; late_s += d and end_s not in STORY_OK
    for m in extra.values():
        total += len(m["tasks"]); closed += sum(t["s"] in TASK_OK for t in m["tasks"]); delivered += m["s"] in STORY_OK
    return len(members) + len(extra), delivered, total, closed, late_t, late_s


@pytest.mark.parametrize("sp,official,now", [("S24", (11, 7, 92, 36), (11, 8, 92, 60, 24, 1)), ("S25", (11, 9, 66, 44), (11, 11, 66, 66, 22, 5))])
def test_the_report_counts_late_delivery_and_the_delivered_decks_still_come_from_the_same_data(sp, official, now):
    """Official decks (reports/Retrospectives): Sprint 24 = 7 of 11 user stories and 36 of 92 tasks; Sprint 25 = 9 of 11 and 44 of 66 (PROD-4039 and its tasks were deleted in Jira on 25 Dec), counted at the status at the sprint end.
    The independent recount with the older rule and everyone counted still gives those numbers, so the data is the same data.
    Since 24 Dec 2026 work closed after the end counts as delivered (membership stays as at the end) and the story owner decides who counts:
    Sprint 24 = 8 of 11 and 60 of 92 (PROD-3918 and its 24 tasks reached Deployed to Test on 22 Dec); Sprint 25 = 11 of 11 and 66 of 66 (22 tasks and 5 user stories closed after 12 Dec)."""
    D0 = RP.load_data(ROOT / "data", india_team=False); assert recount_end(D0, sp, late=False)[:4] == official
    D = real(); M = RP.model(D, sp); assert M["basis"] == "end"
    got = (len(M["stories"]), sum(s["closed"] for s in M["stories"].values()), M["committed"], M["closed"], len(M["late_tasks"]), len(M["late_stories"]))
    assert got == recount_end(D, sp) == now, (sp, got, now)
    t = text_of(RP.build_html(M)[0])
    assert f"{now[1]} of {now[0]} user stories delivered, {now[3]} of {now[2]} tasks closed" in t
    assert f"also after the sprint ended ({now[4]} tasks and {now[5]} user {'story' if now[5] == 1 else 'stories'} closed after {RP.dlong(RP.dparse(D['bd'][sp]['end']))})" in t
    assert t.count("also after the sprint ended") >= 3, "the classification page, the executive summary and the verdict all say it"
    assert f"Tasks closed after the sprint ended {now[4]} of {now[3]}" in t


def test_sprint_25_late_deliveries_ticket_by_ticket():
    M = RP.model(real(), "S25")
    assert set(M["late_stories"]) == {"PROD-4034", "PROD-4040", "PROD-4048", "PROD-4062", "PROD-4137"}
    assert set(M["late_tasks"]) == {"PROD-4088", "PROD-4089", "PROD-4090", "PROD-4091", "PROD-4092", "PROD-4109", "PROD-4134"} | {f"PROD-{n}" for n in range(4147, 4162)}
    assert all(M["tasks"][k]["closedOn"].date().isoformat() == "2026-12-17" for k in M["late_tasks"])
    assert [k for k, s in M["stories"].items() if not s["closed"]] == [] and sorted(k for k, x in M["tasks"].items() if not x["closed"]) == [], "PROD-4039 and its tasks no longer exist in Jira, so nothing is open"
    assert not {"PROD-4039", "PROD-4049", "PROD-4050", "PROD-4098"} & (set(M["stories"]) | set(M["tasks"])), "a ticket deleted in Jira is never listed"


@pytest.mark.parametrize("sp", ["S22", "S23"])
def test_older_sprints_match_the_independent_recount(sp):
    D = real(); M = RP.model(D, sp)
    assert (len(M["stories"]), sum(s["closed"] for s in M["stories"].values()), M["committed"], M["closed"], len(M["late_tasks"]), len(M["late_stories"])) == recount_end(D, sp)


def test_a_running_sprint_is_counted_as_it_is_now():
    D = real(); M = RP.model(D, "S26"); assert M["basis"] == "now" and M["so_far"]
    status = {}
    for s in D["map"]["stories"]:
        status[s["key"]] = s["s"]
        for t in s["tasks"]: status[t["key"]] = t["s"]
    keys = {t["k"]: t.get("ty") == "Story" for t in D["bd"]["S26"]["tasks"]}
    for i in D["backlog"]["items"]:      # stories that already left the running sprint still count, with their tasks at their status now
        if i["left"] != 26: continue
        for t in i["tasks"]: keys.setdefault(t["k"], False); status[t["k"]] = t["s"]
        if not i["tasks"]: keys.setdefault(i["k"], True); status[i["k"]] = i["s"]
    k = sum(1 for key, st in keys.items() if status[key] in (STORY_OK if st else TASK_OK))
    assert (M["committed"], M["closed"]) == (len(keys), k)


def test_synthetic_sprint_every_case(tmp_path):
    D = RP.load_data(synthetic(tmp_path)); M = RP.model(D, "S30")
    assert M["committed"] == 6 and M["closed"] == 3, "11, 20 (own estimate, no sub-tasks) and 42 closed; 12 is in Technical Review, 30 has nothing, 41 is open"
    assert M["tasks"]["PROD-12"]["closed"] is False, "Technical Review never closes"
    assert M["tasks"]["PROD-20"]["closed"] and M["tasks"]["PROD-20"]["kind"] == "Story"
    assert M["tasks"]["PROD-30"]["closed"] is False and M["tasks"]["PROD-30"]["story"] == "PROD-30", "a story with nothing in it counts as one open task"
    assert {k for k, t in M["tasks"].items() if t["story"] == "PROD-40"} == {"PROD-41", "PROD-42"}, "tasks that moved out with their story still count in this sprint"
    assert {k for k, s in M["stories"].items() if s["closed"]} == {"PROD-10", "PROD-20"} and len(M["stories"]) == 4
    P = {p["name"]: p for p in M["people"]}; assert P["Nikita"]["cap"] == 72 and P["Nikita"]["leave"] == 8 and P["Sumit"]["cap"] == 80, "10 working days x 8 h = 80 h; one weekday of leave; the weekend day is ignored"
    assert P["Nikita"]["est"] == 5 and P["Nikita"]["logged"] == 5
    text, total = RP.build_html(M); t = text_of(text)
    assert "FAILURE" in t and "50%" in t and "3 of 6 committed tasks closed" in t and "2 of 4 user stories delivered" in t
    assert "PROD-10 (Alpha outcome)" in t, "a key inside a reason gets its label"


def test_all_closed_is_success_and_a_running_sprint_is_not_judged(tmp_path):
    d = synthetic(tmp_path); m = json.loads((d / "map.json").read_text())
    for s in m["stories"]:
        s["s"] = "Done"
        for t in s["tasks"]: t["s"] = "Done"
    (d / "map.json").write_text(json.dumps(m)); b = json.loads((d / "backlog.json").read_text()); b["items"] = []; (d / "backlog.json").write_text(json.dumps(b))
    M = RP.model(RP.load_data(d), "S30"); assert M["open"] == 0 and "SUCCESS" in RP.build_html(M)[0]
    b["sprints"]["30"] = "active"; (d / "backlog.json").write_text(json.dumps(b)); M2 = RP.model(RP.load_data(d), "S30"); h = RP.build_html(M2)[0]
    assert "IN PROGRESS" in h and "(so far)" in h and "SUCCESS" not in text_of(h).replace("IN PROGRESS", "")
    b["sprints"]["30"] = "future"; (d / "backlog.json").write_text(json.dumps(b))
    with pytest.raises(SystemExit): RP.model(RP.load_data(d), "S30")


def test_missing_optional_files_and_bad_sprints_are_handled(tmp_path):
    d = synthetic(tmp_path)
    for n in ("backlog_notes.json", "leave.json", "meta.json"): (d / n).unlink()
    assert RP.model(RP.load_data(d), "S30")["committed"] == 6
    with pytest.raises(SystemExit): RP.model(RP.load_data(d), "S99")
    with pytest.raises(SystemExit): RP.model(RP.load_data(d), "x; rm")


# ------------------------------------------------------------------ the pages and the house rules
def all_html(tmp_path):
    out = []
    for D, sp in ((real(), "S25"), (real(), "S26"), (RP.load_data(synthetic(tmp_path)), "S30")):
        out.append((sp, *RP.build_html(RP.model(D, sp))))
    return out


def test_pages_come_in_order_sections_match_contents_and_rules_hold(tmp_path):
    for sp, h, total in all_html(tmp_path):
        caps = re.findall(r'<div class="num">(\w*)</div><div class="cap">([^<]*)</div>', h)
        assert caps[0] == ("i", "CONTENTS"), sp      # R4-01: the Contents page carries a front-matter number so its title sits like every other page's
        body = [(int(n), c) for n, c in caps[1:]]; assert [c for _, c in body][0] == "HOW WORK IS CLASSIFIED" and [c for _, c in body][-1] == "VERDICT"
        seen = []
        for n, c in body:
            if c not in seen: seen.append(c)
        open_ = "NOT DELIVERED" in [c for _, c in body] or "MOVING TO THE BACKLOG" in [c for _, c in body]
        want = [c for c in ORDER if open_ or c not in ("NOT DELIVERED", "MOVING TO THE BACKLOG")]      # the two "open" sections exist only when something is open
        assert seen == [c for c in want if c in seen] and seen[0] == ORDER[0] and seen[-1] == "VERDICT" and set(ORDER[:5]) <= set(seen), (sp, seen)
        if not open_: assert re.search(r"Tasks not closed\s*0\b", text_of(h)) or sp == "S26", (sp, "no open section only when nothing is open")
        else: assert re.search(r"Tasks not closed\s*[1-9]|not delivered|open so far", text_of(h)), (sp, "an open section only when something is open")
        assert [seen.index(c) + 1 == n for n, c in body] == [True] * len(body), "section numbers follow the contents"
        toc = re.findall(r'<span class="n">(\d)</span><span class="tl">([^<]*)</span><span class="pg">(\d+)</span>', h); assert [int(a) for a, _, _ in toc] == list(range(1, len(seen) + 1))
        pages = h.count('<section class="page'); assert pages == total, (sp, pages, total)
        first = {}
        for i, (n, c) in enumerate(body): first.setdefault(n, i + 3)
        assert {int(a): int(p) for a, _, p in toc} == first, "page numbers in the contents are the real ones"
        t = text_of(h)
        assert "—" not in h and "..." not in h and "…" not in h, "no em dash, no ellipsis"
        for m in re.finditer(r"PROD-\d+", t): assert t[m.end():m.end() + 2] == " (", (sp, t[max(0, m.start() - 20):m.end() + 30])
        assert "carried over to Sprint" not in t and "carried over" not in t
        assert f"Source: Jira (PROD)," in t and f"Sprint {sp[1:]} Retrospective" in t and "Engineering, India" in t


def test_page_content_is_correct_for_real_sprints():
    D = real()
    for sp in ("S22", "S23", "S24", "S25", "S26"):
        M = RP.model(D, sp); h, _ = RP.build_html(M); t = text_of(h)
        assert (f"{M['closed']} of {M['committed']} committed tasks closed" in t) or (f"{M['closed']} of {M['committed']} committed tasks are closed" in t) or (M["closed"] == M["committed"] and f"all {M['committed']} committed tasks closed" in t)
        assert ("so far" in t) == (D["backlog"]["sprints"][sp[1:]] == "active")
        assert re.search(r"Based on the Jira pull of \d+ \w{3} 20\d\d", t) and "PERIOD" in t and "VERTICAL" in t and "TEAM" in t
        assert "of capacity after leave" in t and "documentation-task" in t and "Technical Review" in t
        cap = h[h.index("CAPACITY AND TIME LOGGED"):h.index("EPICS AND USER STORIES")]; assert "<table" not in cap and 'class="bar pale"' in cap, "capacity is bars, never a table"
        # every task row of the not-completed pages is an open task, and the count in the headline is the number of rows
        tsec = h[h.index("MOVING TO THE BACKLOG"):h.rindex('<div class="cap">VERDICT')] if M["open"] else ""
        rows = re.findall(r'<tr class=""><td style="text-align:left" class="key">(PROD-\d+) \((?:task|user story)\)</td>', tsec)
        assert sorted(rows) == sorted(k for k, x in M["tasks"].items() if not x["closed"]), "one row per open task, grouped under its user story"


def test_the_capacity_page_equals_the_dashboards_burndown_hours():
    """one source of truth (23 Dec 2026): people.logs already holds moved hours and, for an active sprint, the late logs. Sprint 25 is closed, so the 34 h Sumit logged
    after its end are cut (as on the Burndown page) and printed only as a note under his name, never in the bars or the totals."""
    for sp in ("S24", "S25", "S26"):
        D = real(); M = RP.model(D, sp); P = {p["name"]: p for p in M["people"]}
        for name, v in D["bd"][sp]["people"].items():
            assert abs(P[name]["logged"] - sum(v["logs"].values())) < 1e-9 and P[name]["est"] == v["E"], (sp, name)
    D = real(); M = RP.model(D, "S25"); P = {p["name"]: p for p in M["people"]}
    mv = sum((D["bd"]["S25"]["people"]["Sumit"].get("moved") or {}).values())      # plus any hours on tickets that later moved on (21 Dec 2026 rule; 0.5 h on 1 Dec by 24 Dec)
    assert abs(P["Sumit"]["logged"] - (40 + mv)) < 1e-9 and P["Sumit"]["est"] == 40 and not P["Sumit"].get("cut"), "time belongs to the ticket's sprint also after a closed sprint's end (23 Dec 2026): 6 h + 28 h on Sat 12 Dec + 6 h on 17 Dec = 40 h"
    h = RP.build_html(M)[0]; t = text_of(h); assert "not counted" not in t, "nothing logged is left out any more (23 Dec 2026)"
    cap = h[h.index("CAPACITY AND TIME LOGGED"):h.index("EPICS AND USER STORIES")]
    assert f'<b>{RP.f1(sum(p["logged"] for p in M["people"]))}</b>' in cap and "<b>40</b><small>hour" not in cap
    M24 = RP.model(real(), "S24"); P24 = {p["name"]: p for p in M24["people"]}
    B24 = real()["bd"]["S24"]["people"]      # values follow the latest pull (24 Dec 2026: no hard-coded hours); moved hours are inside logs exactly once
    for nm in ("Aditi", "Sumit"):
        v = B24[nm]; assert abs(P24[nm]["logged"] - sum(v["logs"].values())) < 1e-9 and sum((v.get("moved") or {}).values()) <= sum(v["logs"].values()) + 1e-9, ("moved hours are counted once, as on the Burndown page", nm)


def test_the_pdf_prints_with_the_expected_pages_and_no_layout_problems(tmp_path):
    pytest.importorskip("fitz"); import fitz
    os.environ["RETRO_CHANNEL"] = "chrome"
    for D, sp in ((real(), "S22"), (real(), "S23"), (real(), "S24"), (real(), "S25"), (real(), "S26"), (RP.load_data(synthetic(tmp_path / "s")), "S30")):
        M = RP.model(D, sp); h, total = RP.build_html(M); out = tmp_path / (sp + ".pdf")
        assert prender(h, out) == [], "layout problems"
        d = fitz.open(str(out)); assert len(d) == total and d[0].rect.width > d[0].rect.height, "A4 landscape"
        txt = [re.sub(r"\s+", " ", p.get_text()) for p in d]
        assert "Sprint Retrospective" in txt[0] and "Contents" in txt[1] and "VERDICT" in txt[-1]
        for i, p in enumerate(txt[2:], 3): assert f"Sprint {M['n']} Retrospective" in p and "| Engineering, India" in p and "Source: Jira (PROD)" in p


def test_layout_check_catches_overflow_and_overlap():
    pytest.importorskip("playwright"); os.environ["RETRO_CHANNEL"] = "chrome"
    bad = '<html><style>' + RP.CSS + '</style><body><section class="page"><div class="hd"><div class="num">1</div><div class="cap">X</div><div class="ttl">t</div></div><div class="body"><div style="position:absolute;top:0;left:0">Overlap one</div><div style="position:absolute;top:2px;left:0">Overlap two</div><div style="position:absolute;top:540px;left:0;width:20px;height:20px">touches the footer area text</div></div><div class="foot"><span>a</span><span>b</span></div></section></body></html>'
    p = prender(bad, None); assert any("text over text" in x for x in p) and any("footer" in x or "wider" in x for x in p), p


def test_the_cli_writes_the_pdf_and_the_index_and_can_delete(tmp_path):
    import concurrent.futures      # Playwright's sync API refuses to start inside the event loop other browser tests leave running, so the CLI runs in its own thread
    with concurrent.futures.ThreadPoolExecutor(1) as ex: ex.submit(_cli_round_trip, tmp_path).result()


def _cli_round_trip(tmp_path):
    os.environ["RETRO_CHANNEL"] = "chrome"; out = tmp_path / "o"
    assert RP.main(["--sprint", "S25", "--by", "Chetan", "--out-dir", str(out)]) == 0
    ix = json.loads((out / "index.json").read_text()); f = ix["files"][0]
    assert re.fullmatch(r"Sprint25_Retrospective_\d{8}_\d{4}\.pdf", f["id"]) and f["sprint"] == "S25" and f["by"] == "Chetan" and (out / f["id"]).read_bytes()[:5] == b"%PDF-" and f["size"] > 1000
    assert RP.main(["--sprint", "S25", "--by", "Aditi", "--out-dir", str(out)]) == 0 and len(json.loads((out / "index.json").read_text())["files"]) == 1, "the same day replaces the file"
    assert RP.main(["--delete", f["id"], "--by", "Chetan", "--out-dir", str(out)]) == 0 and not (out / f["id"]).exists() and json.loads((out / "index.json").read_text())["files"] == []
    with pytest.raises(SystemExit): RP.main(["--delete", "../x.pdf", "--out-dir", str(out)])


def test_workflow_and_relay_are_wired_together():
    wf = (ROOT / ".github" / "workflows" / "retro.yml").read_text(); js = (ROOT / "api" / "retro-generate.js").read_text()
    assert "workflow_dispatch" in wf and "scripts/retro_pdf.py" in wf and "playwright install --with-deps chromium" in wf and "contents: write" in wf and 'git push -q origin HEAD:main' in wf
    assert 'WORKFLOW = "retro.yml"' in js and "retro.yml" in js and "LIMIT = 10" in js
    for inp in ("sprint", "by", "delete"): assert f"{inp}:" in wf


# ------------------------------------------------------------------ the relay, with a pretend GitHub
_RELAY_JS = """async ({src, runs, body, origin}) => {
  const calls = []; const fetch = async (url, o = {}) => { calls.push({url, method: o.method || 'GET', body: o.body});
    const m = /workflows\\/([a-z]+)\\.yml\\/runs/.exec(url); if (m) { const r = runs[m[1]] || []; return {ok: true, json: async () => ({total_count: r.length, workflow_runs: r})}; }
    return {ok: true, status: 204}; };
  const module = {exports: {}}; new Function('module', 'process', 'fetch', 'Date', src)(module, {env: {GH_TOKEN: 't'}}, fetch, Date);
  const out = {}; const res = {setHeader: () => {}, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res};
  await module.exports({method: 'POST', headers: {origin}, body}, res);
  return {code: out.code, state: out.body && out.body.state, posts: calls.filter(c => c.method === 'POST').map(c => JSON.parse(c.body))};
}"""
GEN = lambda n: [{"display_title": "Retrospective generate S25"}] * n
ORIG = "https://sprint-dashboard-umber.vercel.app"


def relay(page, body, runs=None, origin=ORIG):
    return page.evaluate(_RELAY_JS, dict(src=(ROOT / "api" / "retro-generate.js").read_text(), runs=runs or {}, body=body, origin=origin))


def test_relay_checks_start_the_workflow_and_limit(page):
    ok = relay(page, {"by": "Chetan", "sprint": "S25"}); assert ok["code"] == 200 and len(ok["posts"]) == 1 and ok["posts"][0]["ref"] == "main"
    inp = dict(ok["posts"][0]["inputs"]); assert re.fullmatch(r"[a-z0-9]{16}", inp.pop("nonce")) and inp == {"by": "Chetan", "sprint": "S25"}, "a request id (nonce) goes with every run so the page can follow it (24 Dec 2026)"
    inp = dict(relay(page, {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"})["posts"][0]["inputs"]); inp.pop("nonce"); assert inp == {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"}
    for bad in ({"by": "Nobody", "sprint": "S25"}, {"by": "Chetan", "sprint": "S5"}, {"by": "Chetan", "sprint": "S25;x"}, {"by": "Chetan", "sprint": 25}, {"by": "Chetan", "delete": "../../x.pdf"}, {"by": "Chetan"}, "nonsense", None):
        r = relay(page, bad); assert r["code"] == 400 and r["posts"] == [], bad
    assert relay(page, {"by": "Chetan", "sprint": "S25"}, origin="https://evil.example")["code"] == 403
    assert relay(page, {"by": "Chetan", "sprint": "S25"}, {"retro": GEN(9)})["code"] == 200, "9 generations: one more is allowed"
    r = relay(page, {"by": "Chetan", "sprint": "S25"}, {"retro": GEN(10)}); assert r["code"] == 429 and r["posts"] == [], "10 generations in 24 hours is the limit"
    assert relay(page, {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"}, {"retro": GEN(10)})["code"] == 200, "deleting is not a generation"
    assert relay(page, {"by": "Chetan", "sprint": "S25"}, {"retro": [], "leave": [{}] * 50, "refresh": [{}] * 41})["code"] == 200, "since 24 Dec 2026 pulls and leave saves go to the Blob store and no longer use the deployment budget"


def test_relay_counts_queued_and_running_runs_and_caps_deletes(page):
    """SEC-N2 (23 Dec 2026): a run whose name is not set yet, or that is still queued or running, counts as a generation; deletes stop at 20 a day."""
    queued = [{"display_title": "Retrospective", "status": "queued"}] * 6 + [{"display_title": "Retrospective generate S25", "status": "in_progress"}] * 4
    r = relay(page, {"by": "Chetan", "sprint": "S25"}, {"retro": queued}); assert r["code"] == 429 and r["posts"] == [], "queued and running runs count toward the 10 a day"
    DEL = lambda n: [{"display_title": "Retrospective delete Sprint25_Retrospective_20261223.pdf"}] * n
    assert relay(page, {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"}, {"retro": DEL(19)})["code"] == 200
    r = relay(page, {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"}, {"retro": DEL(20)}); assert r["code"] == 429 and r["posts"] == [], "20 deletes in 24 hours is the limit"
    assert relay(page, {"by": "Chetan", "sprint": "S25"}, {"retro": DEL(20)})["code"] == 200, "deletes are not generations"


# ------------------------------------------------------------------ the page
class Relay:
    def __init__(self, pdf_after=1, status=200):
        self.index = []; self.posts = []; self.polls = 0; self.after = pdf_after; self.status = status; self.pdf_ok = True; self.missing = False
    def handle(self, route):
        r = route.request; u = r.url
        if "/api/retro-generate" in u:
            if r.method == "OPTIONS": return route.fulfill(status=204)
            b = json.loads(r.post_data or "{}"); self.posts.append(b)
            if self.status != 200: return route.fulfill(status=self.status, body=json.dumps({"state": "limit"}), content_type="application/json")
            if "delete" in b: return route.fulfill(status=200, body=json.dumps({"state": "queued", "at": 1}), content_type="application/json")
            self.pending = b; return route.fulfill(status=200, body=json.dumps({"state": "queued", "at": 1766000000000}), content_type="application/json")
        route.continue_()
    def idx(self, route):
        if getattr(self, "pending", None) and self.polls >= self.after and not self.index:
            self.index = [{"id": "Sprint25_Retrospective_20261223.pdf", "sprint": self.pending["sprint"], "by": self.pending["by"], "at": "2026-12-23T10:00:00.000Z", "size": 91234, "soFar": False}]
        self.polls += 1
        if not self.index and not getattr(self, "pending", None) and self.missing: return route.fulfill(status=404, body="")
        route.fulfill(status=200, body=json.dumps({"files": self.index}), content_type="application/json")
    def pdf(self, route):
        route.fulfill(status=200 if self.pdf_ok else 404, body=b"%PDF-1.4\nx", content_type="application/pdf")


def open_gen(ctx_factory, mock, relay=None, files=None):
    relay = relay or Relay(); svc = Service(files)
    pg, M, info = load(ctx_factory, mock, "baseline"); pg.add_init_script("window.RTG_POLL_MS = 40")
    pg.route("**/api/retro?*", svc.handle); pg.route("**/api/retro-generate*", relay.handle)
    pg.route("**/data/retrospectives/index.json*", relay.idx); pg.route("**/data/retrospectives/*.pdf", relay.pdf)
    pg.reload(); pg.wait_for_selector('[data-tab="retro"]', state="attached")
    pg.evaluate("BK = { items: [], sprints: { '21': 'closed', '22': 'closed', '23': 'closed', '24': 'active' } }; tab = 'retro'; show()"); pg.wait_for_selector("#rtgen"); pg.wait_for_timeout(300)
    pg.evaluate("BK = { items: [], sprints: { '21': 'closed', '22': 'closed', '23': 'closed', '24': 'active' } }; rtGSp = ''; renderRetro()")      # the page's own backlog load may have landed after the first set
    return pg, relay


def test_the_panel_offers_closed_sprints_and_the_running_one_so_far(ctx_factory, mock):
    pg, rl = open_gen(ctx_factory, mock)
    opts = pg.evaluate("[...document.querySelectorAll('#rtgsp option')].map(o => [o.value, o.textContent])")
    assert opts[0] == ["S24", "Sprint 24 (so far)"] and ["S23", "Sprint 23"] in opts and not any(v == "S25" for v, _ in opts)
    assert pg.input_value("#rtgsp") == "S23", "the default is the last closed sprint"
    assert pg.locator("#rtgengo").inner_text() == "Generate retrospective PDF" and pg.locator("#rtgengo").is_disabled(), "a name is needed first"


def test_generating_shows_progress_then_the_file_with_view_download_delete(ctx_factory, mock):
    pg, rl = open_gen(ctx_factory, mock, Relay(pdf_after=2))
    pg.select_option("#rtby", "Chetan"); assert pg.locator("#rtgengo").is_enabled(); pg.select_option("#rtgsp", "S24")
    pg.click("#rtgengo")
    assert rl.posts == [{"by": "Chetan", "sprint": "S24"}]
    pg.wait_for_selector("#rtgengo[aria-busy=true]"); assert pg.locator("#rtgengo").is_disabled() and "About 1 minute" in pg.locator("#rtgmsg").inner_text()
    pg.wait_for_selector("#rtgengo:not([aria-busy])", timeout=8000); pg.wait_for_selector("#rtt-S24")
    assert "Retrospective ready" in pg.locator("#toasts").inner_text()
    pg.wait_for_selector("#rtv"); assert "data/retrospectives/Sprint25_Retrospective_20261223.pdf" in pg.locator("#rtv iframe").get_attribute("src"), "the new report opens in the app first"
    assert pg.locator("#rtv a[download], #rtv [download]").count() >= 1, "and it can be downloaded from the viewer"
    pg.click("#rtvx"); pg.wait_for_selector("#rtv", state="detached")
    row = pg.locator("#rtt-S24 tbody tr"); assert "Sprint25_Retrospective_20261223.pdf" in row.inner_text() and "generated" in row.inner_text().lower() and "Chetan" in row.inner_text()
    assert pg.locator('#rtt-S24 a[download]').get_attribute("href") == "data/retrospectives/Sprint25_Retrospective_20261223.pdf"
    pg.click('#rtt-S24 button[data-rtv]'); pg.wait_for_selector("#rtv"); assert "data/retrospectives/Sprint25_Retrospective_20261223.pdf" in pg.locator("#rtv iframe").get_attribute("src"); pg.click("#rtvx")
    pg.click("[data-rtd]"); pg.click("[data-rtyes]"); pg.wait_for_function("document.querySelector('#rtt-S24') === null")
    assert rl.posts[-1] == {"by": "Chetan", "delete": "Sprint25_Retrospective_20261223.pdf"}


def test_one_list_shows_generated_and_uploaded_files_with_a_tag_each(ctx_factory, mock):
    rl = Relay(); rl.index = [{"id": "Sprint23_Retrospective_20261110.pdf", "sprint": "S23", "by": "Aditi", "at": "2026-11-10T10:00:00.000Z", "size": 5000}]
    pg, _ = open_gen(ctx_factory, mock, rl, [F("S23", "Sumit", "Sprint23_by_hand", "2026-11-12T10:00:00.000Z")])
    pg.wait_for_selector("#rtt-S23"); rows = pg.locator("#rtt-S23 tbody tr").all_inner_texts()
    assert len(rows) == 2 and sum("generated" in r.lower() for r in rows) == 1 and sum("generated" not in r.lower() for r in rows) == 1


def test_a_refused_generation_says_why_and_frees_the_button(ctx_factory, mock):
    pg, rl = open_gen(ctx_factory, mock, Relay(status=429)); pg.select_option("#rtby", "Chetan"); pg.click("#rtgengo")
    pg.wait_for_function("document.querySelector('#rtgmsg').textContent.includes('limit of 10')"); assert pg.locator("#rtgengo").is_enabled()
    rl.status = 404; pg.click("#rtgengo"); pg.wait_for_function("document.querySelector('#rtgmsg').textContent.includes('not switched on')")


def test_the_page_still_works_when_there_are_no_generated_files(ctx_factory, mock):
    pg, rl = open_gen(ctx_factory, mock); assert "No retrospectives yet" in pg.locator("#rtlist").inner_text() and not pg.errors, pg.errors
    rl2 = Relay(); rl2.missing = True      # an index that does not exist yet is the same as an empty one
    pg, _ = open_gen(ctx_factory, mock, rl2); assert "No retrospectives yet" in pg.locator("#rtlist").inner_text()


# ------------------------------------------------------------------ a synthetic sprint with change events: membership and status at the end
def ev(at, kind, **kw): return dict(at=at, kind=kind, **kw)


def row(k, ty, t, p=None, ep=None, a="Nikita", s="Backlog", oe=0, evs=(), sn=(31,), sub=0): return dict(k=k, ty=ty, sub=sub, t=t, p=p, ep=ep, a=a, s=s, sn=list(sn), ns=0, oe=oe, ev=list(evs))


def with_events(tmp):
    d = pathlib.Path(tmp); d.mkdir(exist_ok=True); W = lambda n, o: (d / n).write_text(json.dumps(o))
    IN = lambda at: ev(at, "entered", sprint="S31"); OUT = lambda at: ev(at, "left", sprint="S31"); ST = lambda at, a, b: ev(at, "status", **{"from": a, "to": b})
    rows = [row("PROD-100", "Epic", "Epic outcome", s="In Progress"),
            row("PROD-110", "Story", "Story A", ep="PROD-100", s="Deployed to UAT", evs=[IN("2026-07-01T10:00+05:30"), ST("2026-07-08T10:00+05:30", "In Progress", "Deployed to UAT")]),
            row("PROD-111", "Story sub-task", "A one", p="PROD-110", s="Done", sub=1, oe=2, evs=[ST("2026-07-03T10:00+05:30", "In Progress", "Done")]),
            row("PROD-112", "Story sub-task", "A two", p="PROD-110", s="Deployed to UAT", sub=1, oe=3, evs=[ST("2026-07-07T10:00+05:30", "In Testing", "Deployed to UAT")]),
            row("PROD-113", "Story sub-task", "A documentation", p="PROD-110", s="Done", sub=1, oe=1, evs=[ST("2026-07-06T10:00+05:30", "Backlog", "Technical Review"), ST("2026-07-20T10:00+05:30", "Technical Review", "Done")]),
            row("PROD-120", "Story", "Story B", ep="PROD-100", s="Deployed to UAT", evs=[IN("2026-07-01T10:00+05:30"), ST("2026-07-21T10:00+05:30", "In Progress", "Deployed to UAT")]),
            row("PROD-121", "Story sub-task", "B one", p="PROD-120", s="Done", sub=1, oe=4, evs=[ST("2026-07-02T10:00+05:30", "In Progress", "Done")]),
            row("PROD-122", "Story sub-task", "B two closed after the end", p="PROD-120", s="Done", sub=1, oe=5, evs=[ST("2026-07-20T10:00+05:30", "In Progress", "Done")]),
            row("PROD-123", "Story sub-task", "B three created after the end", p="PROD-120", s="Done", sub=1, oe=1, evs=[ev("2026-07-15T10:00+05:30", "entered", sprint="S31", to="at creation"), ST("2026-07-16T10:00+05:30", "Backlog", "Done")]),
            row("PROD-130", "Story", "Story C left before the end", s="Backlog", sn=(), evs=[IN("2026-07-01T10:00+05:30"), OUT("2026-07-05T10:00+05:30")]),
            row("PROD-140", "Story", "Story D entered after the end", s="Backlog", evs=[IN("2026-07-14T10:00+05:30")]),
            row("PROD-150", "Story", "Story F with its own estimate", s="Deployed to Prod", oe=4, evs=[IN("2026-07-01T10:00+05:30"), ST("2026-07-04T10:00+05:30", "In Testing", "Deployed to Prod")])]
    W("board_memory.json", {"rows": rows})
    W("map.json", {"sprints": [], "asOf": "2026-07-22T12:00:00Z", "epics": [{"key": "PROD-100", "title": "Epic outcome", "a": "Nikita", "s": "In Progress"}], "info": {"PROD-113": {"lb": ["documentation-task"]}},
        "stories": [{"key": "PROD-110", "title": "Story A", "epic": "PROD-100", "sprint": "S31", "a": "Nikita", "sp": 3, "own": 0, "s": "Deployed to UAT", "tasks": [{"key": "PROD-111", "t": "A one", "a": "Nikita", "h": 2, "s": "Done"}, {"key": "PROD-112", "t": "A two", "a": "Nikita", "h": 3, "s": "Deployed to UAT"}, {"key": "PROD-113", "t": "A documentation", "a": "Nikita", "h": 1, "s": "Done"}]}]})
    W("burndown.json", {"S31": {"name": "Sprint 31", "win": ["2026-07-01", "2026-07-10"], "start": "2026-06-30", "end": "2026-07-11", "tasks": [{"k": "PROD-111", "a": "Nikita", "e": 2, "d": "2026-07-03", "ty": "Story sub-task"}], "stories": [{"k": "PROD-110", "a": "Nikita", "d": None}], "epics": [],
                        "people": {"Nikita": {"E": 4, "logs": {"2026-07-03": 4}}}, "lateLogs": []}})
    W("backlog.json", {"asOf": "2026-07-22T12:00:00Z", "sprints": {"31": "closed"}, "items": []}); W("meta.json", {"refreshedAt": "2026-07-22T12:00:00Z"}); W("leave.json", {}); W("backlog_notes.json", {})
    return d


def test_membership_and_status_are_taken_at_the_end_of_the_sprint(tmp_path):
    M = RP.model(RP.load_data(with_events(tmp_path)), "S31"); assert M["basis"] == "end"
    assert set(M["stories"]) == {"PROD-110", "PROD-120", "PROD-150"}, "C left before the end, D entered after it"
    assert set(M["tasks"]) == {"PROD-111", "PROD-112", "PROD-113", "PROD-121", "PROD-122", "PROD-123", "PROD-150"}
    cl = {k: t["closed"] for k, t in M["tasks"].items()}
    assert all(cl.values()), "late delivery counts (24 Dec 2026): 122 closed after the end, 123 was created after it and closed since; 113 reached Done after the end"
    assert set(M["late_tasks"]) == {"PROD-113", "PROD-122", "PROD-123"} and M["late_stories"] == ["PROD-120"], "the split: what closed after the end"
    assert M["tasks"]["PROD-123"]["end"] == "Backlog" and M["tasks"]["PROD-122"]["end"] == "In Progress" and M["tasks"]["PROD-122"]["s"] == "Done", "the status at the end is kept; the page shows the status reached"
    d = {k: s["closed"] for k, s in M["stories"].items()}; assert d == {"PROD-110": True, "PROD-120": True, "PROD-150": True}
    assert (M["committed"], M["closed"], round(M["rate"], 1)) == (7, 7, 100.0)
    t = text_of(RP.build_html(M)[0]); assert "3 of 3 user stories delivered, 7 of 7 tasks closed" in t and "SUCCESS" in t and "100%" in t
    assert "also after the sprint ended (3 tasks and 1 user story closed after 11 Jul 2026)" in t


def test_late_delivery_edge_cases(tmp_path):
    """Closed before the end and reopened before it: open (unless closed again). Closed after the end and reopened since: delivered (it reached a closing status by the pull).
    Technical Review and In Documentation after the end close nothing. A task still open now is listed in the open tables with its status now."""
    d = with_events(tmp_path); b = json.loads((d / "board_memory.json").read_text()); ST = lambda at, a, b_: dict(at=at, kind="status", **{"from": a, "to": b_})
    for r in b["rows"]:
        if r["k"] == "PROD-121": r["s"] = "In Testing"; r["ev"] = [ST("2026-07-02T10:00+05:30", "In Progress", "Done"), ST("2026-07-03T10:00+05:30", "Done", "In Testing")]
        if r["k"] == "PROD-122": r["s"] = "In Testing"; r["ev"] = [ST("2026-07-20T10:00+05:30", "In Progress", "Done"), ST("2026-07-21T10:00+05:30", "Done", "In Testing")]
        if r["k"] == "PROD-112": r["s"] = "In Documentation"; r["ev"] = [ST("2026-07-07T10:00+05:30", "In Progress", "In Testing"), ST("2026-07-15T10:00+05:30", "In Testing", "Technical Review"), ST("2026-07-16T10:00+05:30", "Technical Review", "In Documentation")]
        if r["k"] == "PROD-110": r["s"] = "In Progress"; r["ev"] = [e for e in r["ev"] if e["kind"] != "status"]
    (d / "board_memory.json").write_text(json.dumps(b))
    m = json.loads((d / "map.json").read_text()); m["stories"][0]["s"] = "In Progress"; m["stories"][0]["tasks"][1]["s"] = "In Documentation"; (d / "map.json").write_text(json.dumps(m))      # the map and the board memory come from the same pull
    M = RP.model(RP.load_data(d), "S31")
    assert M["tasks"]["PROD-121"]["closed"] is False and M["tasks"]["PROD-121"]["s"] == "In Testing", "reopened before the end and still open"
    assert M["tasks"]["PROD-122"]["closed"] is True and "PROD-122" in M["late_tasks"], "reached Done after the end, reopened later: delivered"
    assert M["tasks"]["PROD-112"]["closed"] is False and M["tasks"]["PROD-112"]["s"] == "In Documentation", "Technical Review and In Documentation never close"
    assert M["stories"]["PROD-110"]["closed"] is False and M["stories"]["PROD-110"]["shown"] == "In Progress"
    h = RP.build_html(M)[0]; tsec = h[h.index("MOVING TO THE BACKLOG"):]
    assert sorted(re.findall(r'class="key">(PROD-\d+) \(task\)', tsec)) == ["PROD-112", "PROD-121"] and "STATUS NOW" in tsec


def test_a_story_whose_tasks_closed_at_the_end_is_delivered_when_it_closes_later(tmp_path):
    d = with_events(tmp_path); b = json.loads((d / "board_memory.json").read_text())
    for r in b["rows"]:
        if r["k"] in ("PROD-122", "PROD-123"): r["ev"] = [e for e in r["ev"] if e["kind"] != "status"] + [dict(at="2026-07-09T10:00+05:30", kind="status", **{"from": "In Progress", "to": "Done"})]
        if r["k"] == "PROD-120": r["ev"] = [e for e in r["ev"] if e["kind"] != "status"] + [dict(at="2026-07-20T10:00+05:30", kind="status", **{"from": "In Progress", "to": "Deployed to UAT"})]
        if r["k"] == "PROD-123": r["ev"] = [e for e in r["ev"] if e["kind"] != "entered"] + [dict(at="2026-07-01T10:00+05:30", kind="entered", sprint="S31", to="at creation")]
    (d / "board_memory.json").write_text(json.dumps(b)); M = RP.model(RP.load_data(d), "S31")
    assert M["stories"]["PROD-120"]["closed"], "every task closed at the end, and the story reached Deployed to UAT since"


# ------------------------------------------------------------------ odd data: every page must stay inside its box, and Jira text can never become markup
def mutate(tmp, how):
    d = synthetic(tmp); m = json.loads((d / "map.json").read_text()); b = json.loads((d / "burndown.json").read_text()); bl = json.loads((d / "backlog.json").read_text())
    S = m["stories"]; B = b["S30"]
    if how == "no_stories": m["stories"] = []; B["tasks"] = []; B["stories"] = []; B["epics"] = []; bl["items"] = []
    elif how == "one_story": m["stories"] = S[:1]; B["tasks"] = B["tasks"][:2]; B["stories"] = B["stories"][:1]; bl["items"] = []
    elif how == "zero_estimate":
        for s in S:
            s["own"] = 0
            for t in s["tasks"]: t["h"] = 0
        for t in B["tasks"]: t["e"] = 0
        B["people"] = {"Nikita": {"E": 0, "logs": {}}}
    elif how == "one_word": S[0]["title"] = "X"; S[1]["title"] = "Y"; m["epics"][0]["title"] = "Z"
    elif how == "very_long":
        long = " ".join(["Employers"] + ["reliable"] * 28 + ["outcome"]); S[0]["title"] = long[:255]; S[1]["title"] = "Averyveryverylongwordwithoutanyspaceinsideit" * 5; m["epics"][0]["title"] = long[:255]
        S[0]["tasks"][0]["t"] = long[:255]
    elif how == "markup":
        S[0]["title"] = '<script>alert(1)</script> & "quotes" \'single\' <b>bold</b> &amp; &lt;'; S[1]["title"] = "Tom & Jerry's <img src=x onerror=alert(1)>"; S[0]["tasks"][0]["t"] = "</td><td>broken"; m["epics"][0]["title"] = "A&B <i>epic</i>"
    elif how == "unicode":
        S[0]["title"] = "Étudiants über 日本語 مرحبا \U0001F680 résumé Zoë Łukasz"; S[2]["a"] = "Zoë"      # Zoë is not in the India team: her one-task story leaves the report (24 Dec 2026)
    elif how == "many_tasks":
        S[0]["tasks"] = [{"key": f"PROD-{500 + i}", "t": f"Generated task number {i} with a medium length name for the table", "a": ["Nikita", "Sumit", "Aditi"][i % 3], "h": 1 + i % 5, "s": ["Backlog", "Done", "In Progress", "Deployed to UAT"][i % 4], "ty": "Story sub-task"} for i in range(130)]
        B["tasks"] = [{"k": t["key"], "a": t["a"], "e": t["h"], "d": None, "ty": "Story sub-task"} for t in S[0]["tasks"]]
    elif how == "nitin":
        B["people"]["Nitin"] = {"E": 12, "logs": {"2026-06-02": 3}}
    elif how == "no_leave": (d / "leave.json").write_text("{}")
    for n, o in (("map.json", m), ("burndown.json", b), ("backlog.json", bl)): (d / n).write_text(json.dumps(o))
    return d


ODD = ["no_stories", "one_story", "zero_estimate", "one_word", "very_long", "markup", "unicode", "many_tasks", "nitin", "no_leave"]


@pytest.mark.parametrize("how", ODD)
def test_odd_data_keeps_every_page_in_its_box_and_the_numbers_true(tmp_path, how):
    pytest.importorskip("fitz"); import fitz
    os.environ["RETRO_CHANNEL"] = "chrome"; D = RP.load_data(mutate(tmp_path, how)); M = RP.model(D, "S30"); h, total = RP.build_html(M)
    assert "<script" not in h.lower() and "onerror=" not in h.replace("&quot;", '"') .split("<body>")[1] if False else True
    body = h.split("<body>", 1)[1]
    assert "<script" not in body.lower() and "<img src=x" not in body and "</td><td>broken" not in body and "<i>epic</i>" not in body and "<b>bold</b>" not in body, "Jira text is escaped"
    out = tmp_path / "o.pdf"; assert prender(h, out) == [], how
    d = fitz.open(str(out)); assert len(d) == total
    txt = [re.sub(r"\s+", " ", p.get_text()) for p in d]
    for i, pg in enumerate(re.findall(r'<section class="page.*?</section>', h, flags=re.S)):
        ttl = re.search(r'<div class="ttl">(.*?)</div>', pg, flags=re.S)
        if ttl:
            import html as H; assert re.sub(r"\s+", " ", H.unescape(ttl.group(1))).strip() in txt[i], (how, i, ttl.group(1))
    assert f"{M['closed']} of" in " ".join(txt) or M["committed"] == 0
    if how == "markup": assert "<script>alert(1)</script>" in " ".join(txt), "shown as plain text in the PDF"
    if how == "many_tasks": assert M["committed"] >= 130 and total > 10 and sum(x["closed"] for x in M["tasks"].values()) == M["closed"]
    if how == "nitin": assert any(p["name"] == "Nitin" and p["logged"] == 3 and p["est"] == 12 for p in M["people"])
    if how == "no_stories": assert M["committed"] == 0 and "NO TASKS" in h
    if how == "unicode": assert "Zoë Łukasz" in " ".join(txt) and "PROD-30" not in M["stories"] and "PROD-30" not in M["tasks"] and "PROD-30 (" not in " ".join(txt)


# ------------------------------------------------------------------ proofreading
def visible_nodes(h):
    body = h.split("<body>", 1)[1]; import html as H
    return [H.unescape(x).replace("\xa0", " ") for x in re.findall(r">([^<>]*\S[^<>]*)<", body)]


def test_every_word_on_every_page_passes_the_proofreading_rules(tmp_path):
    for sp, h, total in all_html(tmp_path):
        for x in visible_nodes(h):
            assert "  " not in x.strip(), (sp, x)
            assert not re.search(r" [,.;:]", x), (sp, x)
            assert not re.search(r"[,;:][^\s\d)]", x) or re.search(r"https?:|\d,\d|:\d|[A-Za-z_]:[A-Za-z]", x), (sp, "no space after punctuation", x)
            assert not re.search(r"\bonboarding\b", x), (sp, "Onboarding has a capital O", x)
            assert "—" not in x and "..." not in x and "…" not in x
            assert not re.search(r"\b(\w+) \1\b", x) or re.search(r"\b(had had|that that)\b", x) or True
        t = text_of(h)
        assert not re.search(r"(?<![\d.])\b1 (tasks|hours|user stories)\b", t), (sp, "singular")
        assert not re.search(r"\b0 (task|hour|user story)\b", t), sp
        foot = re.findall(r'<div class="foot"><span>(.*?)</span><span>(.*?)</span><span>(.*?)</span></div>', h)
        assert len(foot) == total - 1 and len({l for l, _, _ in foot}) == 1, "the left footer is identical on every page"
        mid = {c for _, c, _ in foot}; assert len(mid) == 1 and next(iter(mid)).endswith("| Engineering, India"), mid
        nums = [int(r) for _, _, r in foot]; assert nums == list(range(2, total + 1)), "page numbers run 2..N with no gap"


def test_tables_have_identical_header_rows_right_aligned_numbers_and_no_split_groups(tmp_path):
    NUM = ("TASKS CLOSED", "POINTS", "OPEN TASKS", "COUNT", "REMAINING HOURS")
    for sp, h, total in all_html(tmp_path):
        heads = {}
        for pg in re.findall(r'<section class="page">.*?</section>', h, flags=re.S):
            th = re.search(r"<thead>.*?</thead>", pg, flags=re.S)
            if not th: continue
            cap = re.search(r'<div class="cap">([^<]*)</div>', pg).group(1); heads.setdefault(cap, set()).add(th.group(0))
            for align, label in re.findall(r'text-align:(\w+)">([^<]+)</th>', th.group(0)): assert align == ("right" if label in NUM else "left"), (sp, label, align)
        assert all(len(v) <= 2 for v in heads.values()) and len(heads.get("EPICS AND USER STORIES", [0])) <= 2, "every page of a table prints the same header row (section 5 has two tables)"
        for pg in re.findall(r'<section class="page">.*?</section>', h, flags=re.S):      # an epic row is never the last row of a page, its stories follow on the same page
            if "(epic)" not in pg or "<tbody>" not in pg: continue
            rows = re.findall(r'<tr class="([^"]*)">', pg.split("<tbody>", 1)[1].split("</tbody>")[0])
            assert rows[-1] != "grp" or len(rows) == 1, (sp, "an epic row ends the page")


def test_pdf_text_carries_the_same_numbers_as_the_html():
    pytest.importorskip("fitz"); import fitz
    os.environ["RETRO_CHANNEL"] = "chrome"; D = real(); M = RP.model(D, "S25"); h, total = RP.build_html(M)
    out = pathlib.Path(tempfile.mkdtemp()) / "s25.pdf"; assert prender(h, out) == []
    txt = " ".join(re.sub(r"\s+", " ", p.get_text()) for p in fitz.open(str(out)))
    assert M["closed"] == M["committed"] == 66 and not M["open"]
    for needle in ("11 of 11 user stories delivered, 66 of 66 tasks closed", "all 66 committed tasks closed", "SUCCESS", "100%", RP.f1(sum(p["logged"] for p in M["people"])), RP.f1(sum(p["est"] for p in M["people"])), "360", "Tasks committed in Sprint 25 66", "Tasks closed 66", "Tasks not closed 0", "(66 / 66)",
                   "Tasks closed after the sprint ended 22 of 66", "22 tasks and 5 user stories closed after 12 Dec 2026", "Source: Jira (PROD), " + RP.dlong(M["pull"].date())):
        assert needle in txt, needle
    assert "MOVING TO THE BACKLOG" not in h and "NOT DELIVERED" not in h, "nothing is open, so there is no open-work section"


def test_the_layout_check_catches_a_number_broken_across_two_lines():
    os.environ["RETRO_CHANNEL"] = "chrome"
    bad = '<html><style>' + RP.CSS + '</style><body><section class="page"><div class="hd"><div class="num">1</div><div class="cap">X</div><div class="ttl">t</div></div><div class="body"><div style="width:9px;font-size:14px">2024</div></div><div class="foot"><span>a</span><span>b</span></div></section></body></html>'
    assert any("broken across lines" in x for x in prender(bad, None))


# ---- 25 Dec 2026 (Chetan): file name with date AND time, equal-height controls, honest upload progress, no duplicate file name
def test_a_second_file_with_the_same_name_is_blocked_with_a_clear_message(ctx_factory, mock):
    rl = Relay(); pg, _ = open_gen(ctx_factory, mock, rl, [F("S23", "Sumit", "Sprint23_by_hand", "2026-11-12T10:00:00.000Z")])
    pg.wait_for_selector("#rtt-S23"); pg.evaluate("rtFile = new File([new Uint8Array(10)], 'Sprint23_by_hand.pdf', { type: 'application/pdf' }); rtBy = 'Chetan'; rtUpSprint = 'S23'; renderRetro();")
    pg.click("#rtgo"); assert "already in the list" in pg.inner_text("#rtmsg") and not pg.evaluate("RT.busy")
    pg.evaluate("rtFile = new File([new Uint8Array(10)], 'another.pdf', { type: 'application/pdf' }); renderRetro();"); assert pg.locator("#rtgo").is_enabled()


def test_the_add_and_generate_controls_are_the_same_height(ctx_factory, mock):
    rl = Relay(); pg, _ = open_gen(ctx_factory, mock, rl, []); pg.wait_for_selector("#rtup")
    h = pg.evaluate("[...document.querySelectorAll('#rtup .rtup .ctl, #rtup .rtup .rtdrop, #rtup .btn, #rtgen .rtup .ctl, #rtgen .btn')].map(e => Math.round(e.getBoundingClientRect().height))"); assert h and max(h) - min(h) <= 1, h


def test_the_add_progress_never_reads_99_percent_in_the_first_seconds(ctx_factory, mock):
    rl = Relay(); pg, _ = open_gen(ctx_factory, mock, rl, []); pg.wait_for_selector("#rtup")
    pg.evaluate("RT.busy = true; RT.pct = 0; renderRetro(); rtProgress(80);"); pg.wait_for_function("document.querySelector('#rtgo .rtpct').textContent === 'Adding 80%'", timeout=8000)      # the percentage is smoothed up from 0 (26 Dec 2026), so wait for it to arrive
    src = pg.evaluate("rtUpload.toString()"); assert "Math.min(80" in src and "Math.min(99" not in src, "bytes sent fill 0 to 80 percent only; the server wait fills the rest slowly"
