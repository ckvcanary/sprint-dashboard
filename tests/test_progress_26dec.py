"""26 Dec 2026 (Chetan): every progress bar moves smoothly and only forward. The Refresh progress hangs directly under the Refresh button
(one spinner, whole seconds counted in the bar, 'Finishing up' without a second count); the retrospective bar and the file upload use the same helper."""
import datetime as dt, re
import pytest
from conftest import ctl, NOW

pytestmark = pytest.mark.guard

@pytest.fixture(autouse=True)
def _restore_job(mock):
    yield; mock.__dict__.pop("job", None); mock.reset()


RATIO = "(() => { const i = document.querySelector(SEL), b = i.parentElement; return i.getBoundingClientRect().width / b.getBoundingClientRect().width * 100; })()"


def ratio(pg, sel): return pg.evaluate(RATIO.replace("SEL", repr(sel)))


def paused(ctx_factory, mock, width=1440, height=900, mode="running", scheme="light"):
    mock.job = lambda: None      # a pull that never finishes: the bar must stay below 100
    ctl(mock, mode, 1.5); pg = ctx_factory(width=width, height=height, rf="{poll: 250, max: 600000, expect: 30}", scheme=scheme, touch=width < 700)
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED"); pg.clock.pause_at(NOW + dt.timedelta(minutes=2)); return pg


def sample(pg, sel, n, step=100):
    out = []
    for _ in range(n):
        pg.clock.run_for(step); pg.wait_for_timeout(8); out.append(ratio(pg, sel))
    return out


@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
def test_refresh_bar_is_smooth_monotonic_and_under_the_button(ctx_factory, mock, width, height):
    pg = paused(ctx_factory, mock, width, height)
    pg.click("#rfbtn"); pg.wait_for_selector("#rfprog", state="visible"); pg.wait_for_timeout(300)
    card, bar, btn = pg.locator(".rfcard").bounding_box(), pg.locator("#rfpbarwrap").bounding_box(), pg.locator("#rfbtn").bounding_box()
    assert bar["y"] >= btn["y"] + btn["height"] - 1, "the bar sits below the Refresh button"
    assert bar["x"] >= card["x"] - 1 and bar["x"] + bar["width"] <= card["x"] + card["width"] + 1 or width < 700 and bar["x"] + bar["width"] <= width, (bar, card)
    assert pg.locator(".rfcard svg.spark").count() == 1 and pg.evaluate("getComputedStyle(document.querySelector('#rfbtn svg')).animationName") == "none", "one loading sign only"
    assert pg.inner_text("#rfbtxt") == "Refreshing" and pg.is_disabled("#rfbtn")
    vals, secs = [], []
    for _ in range(330):
        pg.clock.run_for(100); pg.wait_for_timeout(5); vals.append(ratio(pg, "#rfpbar"))
        m = re.match(r"(\d+) s", pg.inner_text("#rfpt")); secs.append(int(m.group(1)) if m else None)
    assert all(b >= a - 0.01 for a, b in zip(vals, vals[1:])), ("never goes back", [round(x, 1) for x in vals[:120]], pg.inner_text("#rfpt"))
    assert max(b - a for a, b in zip(vals, vals[1:])) <= 6, "no jump larger than 6 points in 100 ms"
    assert max(vals) <= 100 and vals[-1] < 92.5, "asymptotic, never reaches 100 before the real end"
    whole = [s for s in secs if s is not None]; ch = [b - a for a, b in zip(whole, whole[1:]) if b != a]
    assert whole and ch and set(ch) == {1}, f"whole seconds go up by one: {set(ch)}"
    assert pg.inner_text("#rfpt").strip() == "Finishing up" or "about 30" in pg.inner_text("#rfpt")


def test_the_expected_time_changing_does_not_move_the_bar(ctx_factory, mock):
    pg = paused(ctx_factory, mock); pg.click("#rfbtn"); pg.wait_for_selector("#rfprog", state="visible")
    a = sample(pg, "#rfpbar", 60)
    pg.evaluate("window.RF_TEST.expect = 45")      # the expected time is only words: the curve has its own fixed time constant
    b = sample(pg, "#rfpbar", 60)
    assert max(y - x for x, y in zip(a + b, (a + b)[1:])) <= 6 and all(y >= x - .01 for x, y in zip(a + b, (a + b)[1:]))


def test_reduced_motion_still_advances_in_small_steps(ctx_factory, mock):
    mock.job = lambda: None; ctl(mock, "running", 1.5); pg = ctx_factory(rf="{poll: 250, max: 600000, expect: 30}"); pg.emulate_media(reduced_motion="reduce")
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.clock.pause_at(NOW + dt.timedelta(minutes=2)); pg.click("#rfbtn"); pg.wait_for_selector("#rfprog", state="visible")
    v = sample(pg, "#rfpbar", 80, 250)
    assert v[-1] > v[0] + 5 and all(b >= a for a, b in zip(v, v[1:])) and max(b - a for a, b in zip(v, v[1:])) <= 8


def test_the_bar_finishes_at_100_when_the_pull_arrives(ctx_factory, mock):
    ctl(mock, "ok", 2); pg = ctx_factory(rf="{poll: 250, max: 20000, expect: 6}", now=None); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click("#rfbtn"); pg.wait_for_selector("#rfprog", state="visible")
    vals = []
    for _ in range(400):
        if not pg.locator("#rfprog").is_visible(): break
        vals.append(ratio(pg, "#rfpbar")); pg.wait_for_timeout(40)
    assert len(vals) > 20 and all(b >= a - .01 for a, b in zip(vals, vals[1:])) and max(vals) <= 100
    assert max(b - a for a, b in zip(vals, vals[1:])) <= 8 and vals[-1] >= 80
    pg.wait_for_selector(".tst.success, .tst.info", timeout=9000)


def retro_state(pg, stage, extra=""):
    pg.evaluate("() => { tab = 'retro'; show(); }"); pg.wait_for_timeout(250)
    pg.evaluate("(st) => { RTG = { busy: true, msg: '', kind: '', run: 9, since: 0, sprint: 'S25', stage: st, stageAt: Date.now(), failed: false }; rtgStart(); renderRetro(); }", stage)


def test_retrospective_bar_is_monotonic_prints_each_step_once_and_never_jumps(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.clock.pause_at(NOW + dt.timedelta(minutes=2))
    retro_state(pg, "queue"); pg.wait_for_selector("#rtgprog .rtgbar")
    vals, pcts = [], []
    for k in range(300):
        if k == 60: pg.evaluate("rtgStage('printer')")
        if k == 140: pg.evaluate("rtgStage('build')")
        if k == 220: pg.evaluate("rtgStage('publish')")
        if k == 260: pg.evaluate("rtgStage('ready')")      # a long jump ahead
        pg.clock.run_for(100); pg.wait_for_timeout(5); vals.append(ratio(pg, "#rtgprog .rtgbar i")); pcts.append(int(pg.inner_text("#rtgprog .rtgmeta span:last-child").rstrip("%")))
    assert all(b >= a - .01 for a, b in zip(vals, vals[1:])) and max(vals) <= 100, "bar never goes back"
    assert all(b >= a for a, b in zip(pcts, pcts[1:])), "the percentage never goes down"
    assert max(b - a for a, b in zip(vals, vals[1:])) <= 6, "no jump larger than 6 points in 100 ms, also when a step is skipped"
    pg.evaluate("rtgStage('printer')"); txt = pg.inner_text("#rtgprog")
    assert txt.count("Starting and preparing the printer") == 1, "each step name is printed once"
    assert pg.inner_text("#rtgprog .rtgmeta span:first-child").startswith("Step ")


def test_upload_percentage_only_goes_up(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.clock.pause_at(NOW + dt.timedelta(minutes=2))
    pg.evaluate("() => { RT.pct = 0; RT.tgt = 0; RT.sb = null; rtProgress(40); rtProgress(25); }"); seen = []
    for k in range(60):
        if k == 20: pg.evaluate("rtProgress(80)")
        pg.clock.run_for(100); seen.append(pg.evaluate("RT.pct"))
    assert all(b >= a for a, b in zip(seen, seen[1:])) and seen[-1] == 80 and max(b - a for a, b in zip(seen, seen[1:])) <= 6
    pg.evaluate("RT.sb.stop(); RT.sb = null")


def test_every_progress_bar_uses_the_shared_helper():
    import pathlib
    t = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()
    assert t.count("smoothBar(") >= 4 and not re.search(r"\.rtgbar i\{[^}]*transition:width", t.split("26 Dec 2026 (Chetan): the refresh progress")[-1])
    assert "pbar.style.width" not in t and "i.style.width = p" not in t
