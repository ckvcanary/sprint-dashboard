"""Puts one made-up sprint on the page (the page's own globals) and reads back what it prints, so a model can be compared with it quickly.
Used by test_math_panels.py and test_math_fuzz.py. Nothing here talks to Jira or the network."""
import datetime as dt, json
import mathmodel as mm

SET_BD = """sc => {
  BD[sc.id] = { name: sc.name, win: sc.win, start: sc.start, end: sc.end, tasks: sc.tasks || [], stories: [], epics: [], people: sc.people, asOf: sc.asofIso, lateLogs: [], success: sc.success };      // Sprint success as a pull writes it (refresh.py add_success, 24 Dec 2026): the page shows it, never works it out
  META.refreshedAt = sc.asofIso;
  setLeave(sc.leave || {});
  selOne = sc.id; bdWho = 'Team'; bdView = 'person'; tab = 'bd';
  MATH.open.clear(); Object.keys(MATH.hot).forEach(k => delete MATH.hot[k]);
  if (sc.open) Object.keys(sc.people).concat(['Everyone']).forEach(n => MATH.open.add(mkey('bd', n)));
  show();
}"""

SET_CAP = """sc => {
  BD[sc.id] = Object.assign(BD[sc.id] || { name: sc.name, tasks: [], stories: [], epics: [], people: {}, lateLogs: [] }, { win: sc.win, start: sc.start, end: sc.end });
  D.stories = sc.stories; META.refreshedAt = sc.asofIso;
  setLeave(sc.leave || {});
  selOne = sc.id; tab = 'cap';
  MATH.open.clear(); Object.keys(MATH.hot).forEach(k => delete MATH.hot[k]);
  if (sc.open) sc.open.forEach(n => MATH.open.add(mkey('cap', n)));
  show();
}"""

SET_BD_REAL = """sid => {
  selOne = sid; bdWho = 'Team'; bdView = 'person'; tab = 'bd';
  MATH.open.clear(); Object.keys(MATH.hot).forEach(k => delete MATH.hot[k]);
  Object.keys(BD[sid].people).concat(['Everyone']).forEach(n => MATH.open.add(mkey('bd', n)));
  show();
}"""

READ_PANELS = """() => [...document.querySelectorAll('tr.mathrow')].map(tr => ({ key: tr.dataset.mf, title: tr.querySelector('.mph b').textContent, tiles: [...tr.querySelectorAll('.mtl')].map(t => [...t.children].map(c => c.textContent)),
  blocks: [...tr.querySelectorAll('.mdb')].map(b => ({ p: b.dataset.p, hot: b.classList.contains('hot'), label: b.querySelector('.mdh b').textContent, value: b.querySelector('.mdv').textContent,
    rule: (b.querySelector('.mdr') || {}).textContent || '', lines: [...b.querySelectorAll('.mdf')].map(x => x.textContent), note: (b.querySelector('.mdn') || {}).textContent || '', noteHtml: (b.querySelector('.mdn') || {}).innerHTML || '', chips: [...b.querySelectorAll('.mdn .mdc')].map(x => [x.dataset.k || '', x.textContent.replace(/\\s+/g, ' ').trim()]) })) }))"""

READ_TABLE = """sel => [...document.querySelectorAll(sel + ' tbody tr:not(.mathrow)')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))"""


def ist_to_iso(at_ist):
    """'2026-12-20T16:20' (IST) -> the UTC stamp the page reads"""
    t = dt.datetime.fromisoformat(at_ist) - dt.timedelta(hours=5, minutes=30)
    return t.strftime("%Y-%m-%dT%H:%M:00Z")


def sprint_def(sid, start, end, planning_days):
    """a sprint the way the board describes it: Jira start/end dates, and the working days after the planning days"""
    all_days = mm.weekdays(start, end)
    wd = all_days[planning_days:] if planning_days else all_days
    return dict(id=sid, name="Sprint " + sid[1:], start=start, end=end, win=[wd[0], wd[-1]], wd=wd)


SPRINTS = {
    "S26": sprint_def("S26", "2026-12-16", "2026-12-30", 1),       # 9 capacity days after one Sprint Planning day (Christmas counts as a working day): 72 h
    "S25": sprint_def("S25", "2026-11-30", "2026-12-11", 1),       # 9 capacity days
    "S24": sprint_def("S24", "2026-11-09", "2026-11-23", 2),       # 8 capacity days after two planning days, fixed 64 h
    "S23": sprint_def("S23", "2026-10-26", "2026-11-06", 0),       # 10 working days, fixed 64 h (older rule: 6.4 h a day)
}
# the real 'win' of S26 and S24 in the data ends on the last Friday or Tuesday; keep the real windows
SPRINTS["S26"].update(win=["2026-12-17", "2026-12-29"], wd=mm.weekdays("2026-12-17", "2026-12-29"))
SPRINTS["S25"].update(win=["2026-12-01", "2026-12-11"], wd=mm.weekdays("2026-12-01", "2026-12-11"))
SPRINTS["S24"].update(win=["2026-11-11", "2026-11-20"], wd=mm.weekdays("2026-11-11", "2026-11-20"))
SPRINTS["S23"].update(win=["2026-10-26", "2026-11-06"], wd=mm.weekdays("2026-10-26", "2026-11-06"))


def bd_scenario(sid, people, leave, at_ist, tasks=None, open_panels=True):
    sp = SPRINTS[sid]
    nC, nT = mm.success(tasks or [], at_ist[:10], sp["end"])      # the count a pull writes into burndown.json (the retrospective's rule: late delivery counts)
    return dict(id=sid, name=sp["name"], start=sp["start"], end=sp["end"], win=sp["win"], people=people, leave=leave, asofIso=ist_to_iso(at_ist), tasks=tasks or [], open=open_panels, success=dict(committed=nT, closed=nC, late=0, soFar=False))


def load_bd(pg, sc):
    pg.evaluate(SET_BD, sc); pg.wait_for_selector("#tplan, #bdempty")
    if pg.locator("#bdempty").count(): return [], [], []        # nobody has an estimate or a log: the page says so in one line
    return pg.evaluate(READ_TABLE, "#tplan"), pg.evaluate(READ_TABLE, "#tlog"), pg.evaluate(READ_PANELS)


def load_real_bd(pg, sid):
    """the sprint exactly as the page holds it (no data is replaced), every math panel open"""
    pg.evaluate(SET_BD_REAL, sid); pg.wait_for_selector("#tplan, #bdempty")
    if pg.locator("#bdempty").count(): return [], [], []
    return pg.evaluate(READ_TABLE, "#tplan"), pg.evaluate(READ_TABLE, "#tlog"), pg.evaluate(READ_PANELS)
