"""The India team's work (Chetan, 24 Dec 2026): Nikita, Nitin, Chetan, Sumit, Aditi, Rushikesh, Abhishek.
A user story owned by the India team counts with ALL its sub-tasks (also Edgar's or Robert's); under a story owned by others only India sub-tasks stay;
a story owned by others with no India sub-task leaves; unassigned work stays; only India team members are people (rows, pickers, capacity)."""


def load(pg, mock):
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")


def test_team_filter_rules_on_made_up_data(ctx_factory, mock):
    pg = ctx_factory(); load(pg, mock)
    r = pg.evaluate("""() => {
      D.stories = [
        { key: 'PROD-1', title: 'Mixed', sprint: 'S24', a: 'Nikita', own: 0, s: 'Backlog', tasks: [{ key: 'PROD-11', a: 'Nikita', h: 4, s: 'Backlog' }, { key: 'PROD-12', a: 'Edgar', h: 6, s: 'Backlog' }] },
        { key: 'PROD-2', title: 'US only', sprint: 'S24', a: 'Nikita', own: 0, s: 'Backlog', tasks: [{ key: 'PROD-21', a: 'Robert', h: 6, s: 'Backlog' }] },
        { key: 'PROD-3', title: 'US owned, no tasks', sprint: 'S24', a: 'Robert', own: 5, s: 'Backlog', tasks: [] },
        { key: 'PROD-4', title: 'Unassigned', sprint: 'S24', a: null, own: 3, s: 'Backlog', tasks: [] },
        { key: 'PROD-5', title: 'Owned by others, team tasks', sprint: 'S24', a: 'Robert', own: 0, s: 'Backlog', tasks: [{ key: 'PROD-51', a: 'Sumit', h: 2, s: 'Backlog' }] } ];
      BD.S24.people.Edgar = { E: 6, logs: {}, burn: {}, over: 0 }; BD.S24.tasks = (BD.S24.tasks || []).concat([{ k: 'PROD-12', a: 'Edgar', e: 6 }]);
      ingest();
      return { keys: D.stories.map(s => s.key), tasks: D.stories.flatMap(s => s.tasks.map(t => t.key)), edgar: 'Edgar' in BD.S24.people, bdT: BD.S24.tasks.some(t => t.k === 'PROD-12' && t.a === 'Edgar'), named: JSON.stringify([D, BD]).includes('Edgar') }; }""")      # 24 Dec 2026: his sub-task stays but his name is replaced at load
    assert r["keys"] == ["PROD-1", "PROD-2", "PROD-4", "PROD-5"], r      # PROD-2 is Nikita's story: Robert's sub-task counts with it; PROD-3 (Robert's, no tasks) leaves
    assert r["tasks"] == ["PROD-11", "PROD-12", "PROD-21", "PROD-51"] and not r["edgar"] and r["bdT"], r      # Edgar is no person row, but his sub-task under Nikita's story counts and shows his name (25 Dec 2026)


def test_people_outside_the_team_are_never_a_person_but_their_work_on_india_stories_counts(ctx_factory, mock):
    pg = ctx_factory(); load(pg, mock)
    pg.evaluate("() => { const s = D.stories.find(x => x.tasks.length && ['Nikita','Sumit','Aditi','Abhishek','Rushikesh'].includes(x.a)); s.tasks.push({ key: 'PROD-7777', t: 'Outside work', a: 'Edgar', h: 9, s: 'In Progress' }); window.__sk = s.key; ingest(); }")
    pg.evaluate("() => { tab = 'people'; show(); }"); pg.wait_for_timeout(150)
    opts = pg.evaluate("[...document.querySelectorAll('#v-people select option')].map(o => o.textContent.trim())")
    assert "Edgar" not in opts and pg.evaluate("Object.values(S).some(s => s.tasks.some(t => t.key === 'PROD-7777'))")
    for tab in ("cap", "bd"):
        pg.evaluate(f"() => {{ tab = '{tab}'; show(); }}"); pg.wait_for_timeout(150)
        assert "Edgar" not in pg.inner_text(f"#v-{tab}"), tab      # no person row, no capacity


def test_page_and_report_keep_the_same_stories_and_epics_in_the_burndown_data(ctx_factory, mock):
    """One rule, two codes (polish pass, 24 Dec 2026): the page's teamOnly and the report's india_only (scripts/retro_pdf.py) keep the same Burndown
    user stories and epics. A story owned by someone else that stays for its India sub-tasks stays in both, shown as 'Outside the India team'."""
    import copy, sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts")); import retro_pdf as rp
    stories = [
        {"key": "PROD-1", "title": "Mixed", "epic": "PROD-90", "sprint": "S24", "a": "Nikita", "own": 0, "s": "Backlog", "tasks": [{"key": "PROD-11", "a": "Nikita", "h": 4, "s": "Backlog"}, {"key": "PROD-12", "a": "Edgar", "h": 6, "s": "Backlog"}]},
        {"key": "PROD-3", "title": "US owned, no tasks", "epic": "PROD-91", "sprint": "S24", "a": "Robert", "own": 5, "s": "Backlog", "tasks": []},
        {"key": "PROD-5", "title": "Owned by others, team tasks", "epic": "PROD-92", "sprint": "S24", "a": "Robert", "own": 0, "s": "Backlog", "tasks": [{"key": "PROD-51", "a": "Sumit", "h": 2, "s": "Backlog"}, {"key": "PROD-52", "a": "Edgar", "h": 2, "s": "Backlog"}]}]
    epics = [{"key": "PROD-90", "title": "E0", "a": "Nikita", "s": "Backlog"}, {"key": "PROD-91", "title": "E1", "a": "Robert", "s": "Backlog"}, {"key": "PROD-92", "title": "E2", "a": "Robert", "s": "Backlog"}]
    bd = {"tasks": [{"k": k, "a": a, "e": 1} for k, a in (("PROD-11", "Nikita"), ("PROD-12", "Edgar"), ("PROD-3", "Robert"), ("PROD-51", "Sumit"), ("PROD-52", "Edgar"))],
          "stories": [{"k": "PROD-1", "a": "Nikita"}, {"k": "PROD-3", "a": "Robert"}, {"k": "PROD-5", "a": "Robert"}], "epics": [{"k": e["key"], "a": e["a"]} for e in epics]}
    pg = ctx_factory(); load(pg, mock)
    page = pg.evaluate("""([st, ep, b]) => { D.stories = st; D.epics = ep; BD.S24.tasks = b.tasks; BD.S24.stories = b.stories; BD.S24.epics = b.epics; ingest();
      return { t: BD.S24.tasks.map(x => x.k).sort(), s: BD.S24.stories.map(x => x.k + ':' + x.a).sort(), e: BD.S24.epics.map(x => x.k + ':' + x.a).sort() }; }""", [copy.deepcopy(stories), copy.deepcopy(epics), copy.deepcopy(bd)])
    D = {"map": {"stories": copy.deepcopy(stories), "epics": copy.deepcopy(epics)}, "bd": {"S24": copy.deepcopy(bd)}, "backlog": {}, "memory": {}, "coverage": {}, "planned": {}}
    R = rp.india_only(D)["bd"]["S24"]
    rep = {"t": sorted(x["k"] for x in R["tasks"]), "s": sorted(x["k"] + ":" + x["a"] for x in R["stories"]), "e": sorted(x["k"] + ":" + x["a"] for x in R["epics"])}
    keys = lambda L: [x.split(":")[0] for x in L]
    assert page["t"] == rep["t"] and keys(page["s"]) == keys(rep["s"]) and keys(page["e"]) == keys(rep["e"]), (page, rep)      # the same stories and epics stay (the report keeps its own owner label)
    assert page["s"] == ["PROD-1:Nikita", "PROD-5:Robert"] and page["t"] == ["PROD-11", "PROD-12", "PROD-51"], page      # 25 Dec 2026: the page shows the owner's real name


def test_pickers_never_offer_outside_the_india_team(ctx_factory, mock):
    """'Outside the India team' is an owner label, never a person: the Scrum and Backlog person pickers list India team members only."""
    pg = ctx_factory(); load(pg, mock)
    pg.evaluate("() => { const s = D.stories.find(x => x.sprint === 'S24'); D.stories.push({ key: 'PROD-7801', title: 'Owned in the U.S.', epic: s.epic, sprint: 'S24', a: 'Robert', own: 0, s: 'Backlog', tasks: [{ key: 'PROD-7802', t: 'India part', a: 'Sumit', h: 3, s: 'Backlog' }] }); ingest(); selOne = 'S24'; pplWho = 'Everyone'; tab = 'people'; show(); }")
    pg.wait_for_selector("#pplwho")
    opts = pg.evaluate("[...document.querySelectorAll('#pplwho option')].map(o => o.value)")
    assert "Outside the India team" not in opts and "Robert" not in opts and "Sumit" in opts, opts
