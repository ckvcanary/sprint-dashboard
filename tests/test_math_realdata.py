"""The real data in data/ against the independent model: every person in every sprint that has Burndown data, on Burndown (numbers, math panels, Overall bars, (i) boxes) and on Capacity.
Run by tests/predeploy.sh (skipped in the normal suite unless DASH_REAL=1).  DASH_REAL=1 DASH_PASSWORD=x python3 -m pytest tests/test_math_realdata.py -q"""
import datetime as dt, json, os
import pytest
from conftest import ROOT
import mathmodel as mm, mathdriver as md
import test_math_fuzz as fz
from test_predeploy_realdata import site, open_page      # noqa: F401  (the page on a copy of the real data)

pytestmark = [pytest.mark.math, pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data checks: run tests/predeploy.sh (or set DASH_REAL=1)")]


def real(name): return json.loads((ROOT / "data" / f"{name}.json").read_text())


def as_of_ist():
    t = dt.datetime.fromisoformat(real("meta")["refreshedAt"].replace("Z", "+00:00")) + dt.timedelta(hours=5, minutes=30)
    return t.strftime("%Y-%m-%dT%H:%M")


def real_scenario(sid):
    bd = real("burndown")[sid]; raw = real("leave"); wd = mm.weekdays(bd["win"][0], bd["win"][1])
    sp = dict(id=sid, name=bd["name"], start=bd.get("start"), end=bd.get("end"), win=bd["win"], wd=wd)
    people = {n: {"E": p["E"], "logs": p["logs"], "burn": p.get("burn") or p["logs"], **({"over": p["over"]} if p.get("over") is not None else {})} for n, p in bd["people"].items()}
    leave = [x for k, v in raw.items() if isinstance(v, list) for x in v]
    people = {n: p for n, p in people.items() if n in mm.INDIA}      # people rows list the India team only (Chetan, 24 Dec 2026)
    tasks = mm.india_tasks(mm.drop_moved_on(bd.get("tasks") or [], real("map").get("stories") or [], sid), real("map").get("stories") or [])      # the story owner decides which sub-tasks count (24 Dec 2026)
    return dict(seed=0, sid=sid, sp=sp, names=list(people), at=as_of_ist(), people=people, tasks=tasks, leave_raw=leave, leave_page=raw, real=True)      # real data: Sprint success is checked against the PDF model in test_matrix_24dec.py, not the burndown task list


def sprints():
    return [s for s, b in real("burndown").items() if s.startswith("S") and b.get("win") and int(s[1:]) >= 22 and b.get("people")]


def test_every_real_sprint_matches_the_model_on_burndown(browser, site):
    c, pg, errs = open_page(browser, site); bad = []
    for sid in sprints():
        sc = real_scenario(sid); pg.errors = errs
        plan, log, panels = md.load_real_bd(pg, sid)
        bad += [f"{sid}: {p}" for p in fz.compare_bd(pg, sc, plan, log, panels)]
    c.close()
    assert not errs, errs[:3]
    assert not bad, "\n".join(bad[:30])


def test_every_real_sprint_matches_the_model_on_capacity(browser, site):
    c, pg, errs = open_page(browser, site); bad = []
    stories = real("map")["stories"]
    for sid in sprints():
        sc = real_scenario(sid); sc["stories"] = stories
        bad += [f"{sid}: {p}" for p in fz.check_cap(pg, sc)]
    c.close()
    assert not errs, errs[:3]
    assert not bad, "\n".join(bad[:30])
