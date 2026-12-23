"""Adversarial fuzz of 23 Dec 2026: the maths fuzz of test_math_fuzz.py run again (a) with the browser in far-off time zones, where only IST may matter,
and (b) with new scenario generators: leave on the planning day and after the sprint, leave over 8 h, the same day twice, hours on tickets that moved on,
logs after the last working day, and people named like JavaScript built-ins.
FUZZ_N (default 120) and FUZZ_SEED set the size and the first seed."""
import os, random
import pytest
import mathmodel as mm, mathdriver as md
import test_math_fuzz as F

N = int(os.environ.get("FUZZ_N", "120")); SEED0 = int(os.environ.get("FUZZ_SEED", "52000"))


def page_in(ctx_factory, mock, tz):
    pg = ctx_factory(tz=tz); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort()); return pg


@pytest.mark.parametrize("tz", ["America/Los_Angeles", "Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_burndown_fuzz_in_other_time_zones(ctx_factory, mock, tz):
    pg = page_in(ctx_factory, mock, tz)
    old = F.SEED0; F.SEED0 = SEED0
    try: F.run_many(pg, F.scenario, F.check_bd, f"Burndown in {tz}", n=N)
    finally: F.SEED0 = old


@pytest.mark.parametrize("tz", ["America/Los_Angeles", "Pacific/Kiritimati"])
def test_capacity_fuzz_in_other_time_zones(ctx_factory, mock, tz):
    pg = page_in(ctx_factory, mock, tz)
    old = F.SEED0; F.SEED0 = SEED0
    try: F.run_many(pg, F.cap_scenario, F.check_cap, f"Capacity in {tz}", n=N)
    finally: F.SEED0 = old


def hostile_scenario(seed):
    """the normal scenario plus: names like built-ins, leave heaped on the planning day, the same day many times, more than 8 h, and hours on tickets that moved on"""
    sc = F.scenario(seed); rng = random.Random(seed * 7 + 1); wd = sc["sp"]["wd"]
    if rng.random() < .5:      # rename one person to a JavaScript built-in
        old = sc["names"][0]; new = rng.choice(["constructor", "toString", "hasOwnProperty", "valueOf"])
        if new not in sc["names"]:
            sc["names"][0] = new; sc["people"][new] = sc["people"].pop(old)
            for t in sc["tasks"]:
                if t["a"] == old: t["a"] = new
            for x in sc["leave_raw"]:
                if isinstance(x, dict) and x.get("name") == old: x["name"] = new
    n = rng.choice(sc["names"]); plan = F.day(wd[0], -1)
    sc["leave_raw"] += [{"name": n, "date": plan, "hours": 8}, {"name": n, "date": wd[0], "hours": 3}, {"name": n, "date": wd[0], "hours": 5}, {"name": n, "date": wd[-1], "hours": 30}]
    for p in sc["people"].values():      # hours on tickets that moved on: part of logs, never of burn
        if p["logs"] and rng.random() < .4:
            d = rng.choice(sorted(p["logs"])); h = F.hours(rng, 6); p["logs"][d] = round(p["logs"][d] + h, 2); p.setdefault("moved", {})[d] = h
            p["over"] = round(max(0, sum(p["logs"].values()) - h - sum(p["burn"].values())), 2)      # moved hours are not over estimate either
    sc["leave_page"] = {"_all": sc["leave_raw"]}
    return sc


def check_hostile(pg, sc):
    probs = F.check_bd(pg, sc)
    t = pg.inner_text("#v-bd")
    if any(w in t for w in ("NaN", "undefined", "Infinity", "[native code]", "function ")): probs.append("the page prints NaN, undefined, Infinity or JavaScript source")
    return probs


def test_burndown_fuzz_hostile(ctx_factory, mock):
    pg = page_in(ctx_factory, mock, None)
    old = F.SEED0; F.SEED0 = SEED0 + 5000
    try: F.run_many(pg, hostile_scenario, check_hostile, "Burndown, hostile names, heaped leave, moved hours", n=N)
    finally: F.SEED0 = old
