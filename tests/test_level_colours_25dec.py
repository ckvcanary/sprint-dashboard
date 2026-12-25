"""One colour per level on every page (Chetan, 25 Dec 2026): epic pink, user story green, task blue. The Backlog used its own pink."""
import pytest
from test_backlog import open_backlog, DATA


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_backlog_epic_line_uses_the_one_epic_colour(ctx_factory, mock, scheme):
    from test_burndown_math import load
    pg = open_backlog(ctx_factory, mock)
    pg.evaluate("t => { localStorage.setItem('sd_theme', t); document.documentElement.setAttribute('data-theme', t); }", scheme); pg.wait_for_timeout(150)
    r = pg.evaluate("""() => { const probe = document.createElement('i'); probe.style.color = 'var(--epicInk)'; document.body.appendChild(probe); const want = getComputedStyle(probe).color; probe.remove();
      const e = document.querySelector('#v-backlog .bkep'); return { want, got: e ? getComputedStyle(e).color : null }; }""")
    assert r["got"] and r["got"] == r["want"], r
