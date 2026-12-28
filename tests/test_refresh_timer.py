"""Refresh progress card: a Claude-style word with an icon, one countdown with a buffer, never a second countdown"""
import pytest

pytestmark = pytest.mark.guard
import re
from conftest import ctl

WORDS = ['Tinkering', 'Clauding', 'Pondering', 'Brewing', 'Untangling', 'Noodling', 'Percolating', 'Simmering', 'Wrangling', 'Conjuring', 'Mulling', 'Synthesizing']


def test_default_countdown_has_a_buffer_of_35_seconds(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    assert pg.evaluate("RF.expect") == 35      # 24 Dec 2026: no site build any more; a button pull takes about 20 to 30 s


def test_word_icon_and_one_countdown_that_never_restarts(ctx_factory, mock):
    ctl(mock, "ok", 9); pg = ctx_factory(rf="{poll: 250, max: 20000, expect: 4}"); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click("#rfbtn")
    pg.wait_for_selector("#rfprog", state="visible")
    assert pg.locator(".rfw .spark").is_visible() and pg.locator(".rfw .spark").bounding_box()["width"] > 8
    b = pg.locator("#rfprog").bounding_box(); rf = pg.locator(".rfcard").bounding_box(); g = pg.locator("#guidebtn").bounding_box()
    btn = pg.locator("#rfbtn").bounding_box(); assert b["y"] >= btn["y"] + btn["height"] - 1 and abs(b["x"] - rf["x"]) <= 1 and abs(b["width"] - rf["width"]) <= 1, "26 Dec 2026: the progress hangs under the Refresh button, as wide as the Last refreshed card"
    seen, words = [], set()
    for _ in range(30):
        seen.append(pg.inner_text("#rfpt")); words.add(pg.inner_text("#rfptxt")); pg.wait_for_timeout(250)
        if not pg.locator("#rfprog").is_visible(): break
    assert words <= set(WORDS) and len(words) >= 1, words      # the pretend pull may end before a second word is due; the walk through the list is checked below, without a clock
    assert len(pg.evaluate("WORDS")) >= 100 and len(set(pg.evaluate("WORDS"))) == len(pg.evaluate("WORDS")), 'over a hundred different words'
    walk = pg.evaluate("(() => { const a = []; for (let i = 0; i < 12; i++) a.push(WORDS[nextWord()]); return a; })()"); assert len(set(walk)) == 12, f'no word twice in a row of twelve: {walk}'
    pg.wait_for_selector("#rfprog", state="hidden", timeout=20000)          # let the pretend refresh finish, so it cannot spill into the next test
    up = [int(re.match(r"(\d+) s", x).group(1)) for x in seen if re.match(r"\d+ s", x)]
    assert up == sorted(up), f"the counter only goes up: {up}"
    if "Finishing up" in seen:
        after = seen[seen.index("Finishing up"):]; assert all(x in ("Finishing up", "") for x in after), f"no second countdown after it runs out: {after}"
    assert not any("longer" in x for x in seen), seen


def test_status_line_after_the_buffer_is_calm(ctx_factory, mock):
    ctl(mock, "ok", 9); pg = ctx_factory(rf="{poll: 250, max: 20000, expect: 3}"); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click("#rfbtn")
    seen = []
    for _ in range(40):
        vis = pg.locator("#rfprog").is_visible(); txt = pg.inner_text("#rfpt") if vis else None; seen.append(txt)
        if txt == "Finishing up": break
        pg.wait_for_timeout(250)
    assert "Finishing up" in seen, seen
    pg.wait_for_function("document.querySelector('#rfps').textContent.includes('Still reading Jira')", timeout=3000)      # 'Finishing up' shows at the whole second, the line under it a moment later (s > expected)
    assert "Still reading Jira" in pg.inner_text("#rfps") and int(pg.get_attribute("#rfpbarwrap", "aria-valuenow")) <= 95
