"""Today is a ring and a dot, never a fill, so it cannot hide leave (Chetan, 26 Dec 2026)."""
import json, pytest
from test_people_leave import leave_page, day


def today_of(pg): return pg.evaluate("todayIST()")


def amber_fill(pg, sel):
    return pg.evaluate("""s => { const e = document.querySelector(s); const probe = document.createElement('i'); probe.style.background = 'var(--orBg)'; document.body.appendChild(probe); const want = getComputedStyle(probe).backgroundColor; probe.remove(); return [getComputedStyle(e).backgroundColor, want, getComputedStyle(e).boxShadow]; }""", sel)


@pytest.mark.parametrize("who", [None, "Aditi"])
def test_a_leave_day_that_is_today_keeps_its_amber_fill_and_gets_only_a_dot(ctx_factory, mock, who):
    pg = leave_page(ctx_factory, mock, who=who); t = today_of(pg)
    pg.evaluate("t => { setLeave({ _all: [{ name: 'Nikita', date: t, hours: 8 }] }); lvMonth = t.slice(0, 7); renderLeave(); }", t)
    if not pg.evaluate("document.querySelector('#lvcal .lvd[data-d=\"' + todayIST() + '\"]') !== null && !document.querySelector('#lvcal .lvd[data-d=\"' + todayIST() + '\"]').classList.contains('we')"): pytest.skip("the fixture's today is a weekend")
    fill, want, ring = amber_fill(pg, f'#lvcal .lvd[data-d="{t}"]'); assert fill == want, (fill, want)
    assert ring == "none" and pg.locator(f'#lvcal .lvd[data-d="{t}"] .n').evaluate("e => getComputedStyle(e, '::after').content") != "none"


def test_the_team_calendar_chip_of_a_person_on_leave_today_is_amber_and_the_day_has_a_neutral_dot(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); t = today_of(pg)
    pg.evaluate("t => { setLeave({ _all: [{ name: 'Nikita', date: t, hours: 8 }] }); lvMonth = t.slice(0, 7); renderLeave(); }", t)
    r = pg.evaluate("""() => { const e = document.querySelector('.tmcell.tdy.has'); if (!e) return null; const p = document.createElement('i'); p.style.borderColor = 'var(--amber)'; document.body.appendChild(p); const w = getComputedStyle(p).borderTopColor; p.remove(); return [getComputedStyle(e.querySelector('.tmchip')).borderTopColor, w, getComputedStyle(e.querySelector('.n'), '::after').width]; }""")
    if r is None: pytest.skip("the fixture's today is a weekend or outside the month")
    assert r[0] == r[1] and r[2] == "6px", r      # amber chip, a small dot beside the day number


def test_today_never_uses_the_old_blue_fill(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, who="Aditi"); t = today_of(pg); pg.evaluate("lvMonth = todayIST().slice(0, 7); renderLeave();")
    if pg.evaluate("(e => !e || e.classList.contains('we'))(document.querySelector('#lvcal .lvd[data-d=\"' + todayIST() + '\"]'))"): pytest.skip("weekend")
    r = pg.evaluate("""s => { const e = document.querySelector(s), p = document.createElement('i'); p.style.background = 'var(--todayBg)'; document.body.appendChild(p); const blue = getComputedStyle(p).backgroundColor; p.remove(); return [getComputedStyle(e).backgroundColor, blue]; }""", f'#lvcal .lvd[data-d="{t}"]')
    assert r[0] != r[1], r      # whatever else applies (leave tint, plain), it is not the blue fill


def test_the_legend_shows_today_as_a_dot(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); sw = pg.evaluate("(() => { const e = document.querySelector('#lvedit .lvleg i.td, #lvedit .lvleg i.tdy'); const c = getComputedStyle(e); return [c.backgroundColor, c.boxShadow]; })()")
    assert sw[0] not in ("rgba(0, 0, 0, 0)", "transparent") and sw[1] == "none", sw
