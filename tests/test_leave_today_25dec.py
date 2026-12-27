"""Today stays visible on the Team calendar even when it is a leave day: a filled number badge and a ring sit on top of the leave chips (Chetan, 27 Dec 2026)."""
import pytest
from test_people_leave import leave_page


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_leave_day_that_is_today_keeps_its_chip_and_shows_a_ring_and_a_badge(ctx_factory, mock, scheme):
    pg = leave_page(ctx_factory, mock, who=None); pg.emulate_media(color_scheme=scheme); t = pg.evaluate("todayIST()")
    pg.evaluate("t => { setLeave({ _all: [{ name: 'Nikita', date: t, hours: 8 }] }); lvMonth = t.slice(0, 7); renderLeave(); }", t)
    c = pg.locator(f'#lvteam .tmcell[data-d="{t}"]'); assert "tdy" in c.get_attribute("class").split() and "Nikita" in c.get_attribute("aria-label") and c.locator(".tmdot").count() == 1
    assert c.evaluate("e => getComputedStyle(e).boxShadow") != "none" and c.locator(".n").evaluate("e => getComputedStyle(e).backgroundColor") != "rgba(0, 0, 0, 0)"


def test_today_without_leave_is_marked_the_same_way(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, who=None); t = pg.evaluate("todayIST()"); pg.evaluate("lvMonth = todayIST().slice(0, 7); renderLeave();")
    c = pg.locator(f'#lvteam .tmcell[data-d="{t}"]'); assert c.evaluate("e => getComputedStyle(e).boxShadow") != "none"
