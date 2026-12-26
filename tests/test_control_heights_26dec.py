"""26 Dec 2026 (Chetan, QA round 1): same-role controls share one height.
Leave editor toolbar, Team calendar header, Retrospectives page, and a sweep over every page in both themes and widths."""
import pytest
from test_alignment import open_all
from test_people_leave import leave_page
from test_ui_roles_25dec import JS_ROLE, TABS, go

pytestmark = pytest.mark.guard

JS_H = """sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null && e.getBoundingClientRect().width > 0)
  .map(e => [(e.innerText || e.value || e.id || e.className || e.tagName).toString().trim().slice(0, 18), Math.round(e.getBoundingClientRect().height * 10) / 10, Math.round(e.getBoundingClientRect().top * 10) / 10])"""


def same(rows, tol=1):
    hs = [r[1] for r in rows]; assert hs and max(hs) - min(hs) <= tol, rows


@pytest.mark.parametrize("width,want", [(1440, 40), (390, 44)])
def test_leave_editor_toolbar_controls_have_one_height(ctx_factory, mock, width, want):
    pg = leave_page(ctx_factory, mock, who="Sumit", width=width)
    pg.evaluate("document.querySelector('#lvcal .lvd:not([disabled])').click()"); pg.wait_for_timeout(200)
    rows = pg.evaluate(JS_H, "#lvedit .lvbar .btn, #lvedit .lvbar .seg, #lvedit .lvbar .ctl, #lvedit .lvbar select, #lvedit .lvbar input:not([type=hidden])")
    assert len(rows) >= 4, rows; same(rows)
    assert all(abs(r[1] - want) <= 1 for r in rows), rows
    seg = pg.evaluate("[...document.querySelectorAll('#lvedit .lvbar .seg button')].map(b => Math.round(b.getBoundingClientRect().height))")
    sh = pg.evaluate("Math.round(document.querySelector('#lvedit .lvbar .seg').getBoundingClientRect().height)")
    assert seg and all(abs(h - (sh - 2)) <= 4 for h in seg), (seg, sh)


@pytest.mark.parametrize("width,want", [(1440, 40), (390, 44)])
def test_team_calendar_header_and_person_select_share_one_height(ctx_factory, mock, width, want):
    pg = leave_page(ctx_factory, mock, who="Sumit", width=width)
    pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.wait_for_timeout(200)
    rows = pg.evaluate(JS_H, "#v-leave .lvmonth button, #v-leave .lvmonth + *, #v-leave [data-lvfull], #v-leave #lvshow, #v-leave select")
    rows = [r for r in rows]; assert rows
    mb = pg.evaluate(JS_H, "#v-leave .lvmonth button"); same(mb)
    assert abs(mb[0][1] - want) <= 1, mb
    sels = pg.evaluate(JS_H, "#v-leave select"); same(sels); assert abs(sels[0][1] - want) <= 1, sels


@pytest.mark.parametrize("width,want", [(1440, 40), (390, 44)])
def test_retrospectives_controls_share_one_height(ctx_factory, mock, width, want):
    pg = open_all(ctx_factory, mock, width); go(pg, "retro"); pg.wait_for_timeout(300)
    rows = pg.evaluate(JS_H, "#v-retro select, #v-retro .rtdrop, #v-retro #rtgengo, #v-retro #rtgo, #v-retro .rtdel, #v-retro .rtbtns .btn, #v-retro .rtbtns button")
    assert len(rows) >= 4, rows
    top = [r for r in rows if r[0] not in ("Delete", "View", "Download")]; same(top)
    assert all(abs(r[1] - want) <= 1 for r in top), top
    btn = [r for r in rows if r[0] in ("Delete", "View", "Download")]
    if btn: same(btn)


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_same_role_controls_share_one_height_on_every_page(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme=scheme); bad = []
    for t in TABS:
        go(pg, t); bad += [(t, x) for x in pg.evaluate(JS_ROLE)]
    assert not bad, bad[:8]
