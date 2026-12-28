"""Leave page, Team calendar. It was a timeline on 26 Dec 2026; on 27 Dec 2026 (Chetan: "very complex, simplify it") it became a calm month view:
7 equal columns Monday to Sunday, one cell per day, a small initials chip for each person away (a part day carries its hours). The who-is-away checks of the timeline are kept here."""
import json
from test_people_leave import leave_page

LEAVE = [{"name": n, "date": d, "hours": h} for n, ds, h in [
    ("Sumit", ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"], 8), ("Aditi", ["2026-12-23"], 4),
    ("Abhishek", ["2026-12-28", "2026-12-29"], 8)] for d in ds]

JS = """() => { const r = e => e.getBoundingClientRect(), g = document.querySelector('#lvteam .tmgrid');
  const cells = [...g.querySelectorAll('.tmcell[data-d]')].map(c => ({ d: c.dataset.d, chips: [...c.querySelectorAll('.tmdot')].map(x => x.classList.contains('part') ? 'part' : 'full'), count: (c.querySelector('.tmchip.count') || {}).textContent || '', more: (c.querySelector('.tmchip.more') || {}).textContent || '', we: c.classList.contains('we'), label: c.getAttribute('aria-label') }));
  return { cells, cols: getComputedStyle(g).gridTemplateColumns.split(' ').length, head: [...g.querySelectorAll('.tmw')].map(e => e.textContent.trim()),
    over: document.documentElement.scrollWidth > document.documentElement.clientWidth, sx: g.scrollWidth > g.clientWidth }; }"""


def page(ctx_factory, mock, scheme, width=1440, saved=None):
    pg = leave_page(ctx_factory, mock, saved={"_all": saved or LEAVE}, who=None, width=width); pg.emulate_media(color_scheme=scheme)
    pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.wait_for_timeout(200); return pg


def test_the_month_is_seven_equal_columns_monday_to_sunday_and_chips_name_who_is_away(ctx_factory, mock):
    for scheme in ("light", "dark"):
        r = page(ctx_factory, mock, scheme).evaluate(JS)
        assert r["head"] == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] and r["cols"] == 7 and len(r["cells"]) == 31, r["head"]
        by = {c["d"]: c for c in r["cells"]}
        assert by["2026-12-17"]["chips"] == ["full"] and by["2026-12-21"]["chips"] == ["full"], "a run of days is one dot on each day, the weekend between has none"      # 28 Dec: a day holds dots, never names or initials; names are in the popover
        assert by["2026-12-23"]["chips"] == ["part"], "a part day is a part dot"
        assert by["2026-12-28"]["chips"] == ["full"] and by["2026-12-29"]["chips"] == ["full"] and by["2026-12-19"]["chips"] == []
        assert all(not c["count"] for c in r["cells"]), "one person a day never needs a count chip"
        assert by["2026-12-19"]["we"] and by["2026-12-20"]["we"] and not by["2026-12-18"]["we"]
        assert not r["over"] and not r["sx"], r


def test_hover_tip_names_each_person_with_hours(ctx_factory, mock):
    pg = page(ctx_factory, mock, "dark")
    c = pg.locator('#lvteam .tmcell[data-d="2026-12-23"]'); c.scroll_into_view_if_needed(); c.hover(); pg.wait_for_timeout(120)
    t = pg.locator("#lvtip").inner_text(); assert "Aditi" in t and "4 h" in t and "1 person on leave" in t


def test_full_screen_keeps_one_column_per_weekday_and_no_sideways_scroll(ctx_factory, mock):
    pg = page(ctx_factory, mock, "light", width=1440); pg.click("#lvfs"); pg.wait_for_timeout(200); r = pg.evaluate(JS)
    assert r["cols"] == 7 and not r["over"] and not r["sx"] and pg.locator("#lvteam .tmcell").first.bounding_box()["height"] >= 90
