"""Leave page, Team calendar as a timeline (26 Dec 2026): rows per person, one bar per run of leave, weekend bands, one today line."""
import json
from test_people_leave import leave_page

LEAVE = [{"name": n, "date": d, "hours": h} for n, ds, h in [
    ("Sumit", ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"], 8), ("Aditi", ["2026-12-23"], 4),
    ("Abhishek", ["2026-12-28", "2026-12-29"], 8)] for d in ds]

JS = """() => { const r = e => e.getBoundingClientRect(), W = document.querySelector('#lvteam .tmwrap');
  const ruler = [...document.querySelectorAll('#lvteam .tmh .tmd')].map(r);
  const bars = [...document.querySelectorAll('#lvteam .tmb')].map(b => { const x = r(b), row = b.closest('.tmr').querySelector('.tmn').textContent.trim(), a = +b.dataset.from.slice(8) - 1, z = +b.dataset.to.slice(8) - 1;
    return { row, days: +b.dataset.days, part: b.classList.contains('part'), dx: Math.abs(x.left - ruler[a].left), dw: Math.abs(x.width - (ruler[z].right - ruler[a].left)), text: b.textContent }; });
  const card = r(document.querySelector('#lvteam')), wide = [...document.querySelectorAll('#lvteam *')].filter(e => !e.closest('.tmwrap') && r(e).right > card.right + .5).length;
  const t = document.querySelector('#lvteam .tmtl'), td = document.querySelector('#lvteam .tmh .tmd.tdy');
  return { rows: [...document.querySelectorAll('#lvteam .tmr:not(.tmh):not(.tmf) .tmn')].map(e => e.textContent.trim()), bars, wide, wkBoxes: document.querySelectorAll('#lvteam .tmwk').length,
    today: t && td ? Math.abs(r(t).left + r(t).width / 2 - (r(td).left + r(td).width / 2)) : null, over: document.documentElement.scrollWidth > document.documentElement.clientWidth }; }"""


def page(ctx_factory, mock, scheme, width=1440, saved=None):
    pg = leave_page(ctx_factory, mock, saved={"_all": saved or LEAVE}, who=None, width=width); pg.emulate_media(color_scheme=scheme)
    pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.wait_for_timeout(200); return pg


def test_one_row_per_person_and_a_run_of_days_is_one_bar_exactly_on_the_day_columns(ctx_factory, mock):
    for scheme in ("light", "dark"):
        r = page(ctx_factory, mock, scheme).evaluate(JS)
        assert r["rows"] == ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"], r["rows"]
        by = {b["row"]: b for b in r["bars"]}; assert len(r["bars"]) == 3, r["bars"]
        assert by["Sumit"]["days"] == 4, "Thu 17, Fri 18, Mon 21, Tue 22 Dec is one bar, the weekend is bridged"
        assert by["Abhishek"]["days"] == 2 and by["Aditi"]["part"] and not by["Sumit"]["part"], "a part day is a different bar"
        assert all(b["dx"] <= .5 and b["dw"] <= .5 for b in r["bars"]), r["bars"]
        assert r["wide"] == 0 and not r["over"] and r["wkBoxes"] >= 8, r


def test_weekends_are_bands_and_today_is_one_thin_line_on_the_ruler_cell(ctx_factory, mock):
    pg = page(ctx_factory, mock, "light")
    pg.evaluate("lvMonth = todayIST().slice(0, 7); renderLeave()")
    if pg.evaluate("[0, 6].includes(new Date(Date.parse(todayIST())).getUTCDay())"): return
    r = pg.evaluate(JS); assert r["today"] is not None and r["today"] <= .5, r["today"]
    assert pg.evaluate("[...document.querySelectorAll('#lvteam .tmc.we')].every(e => getComputedStyle(e).backgroundColor === 'rgba(0, 0, 0, 0)')"), "weekend day cells draw nothing, the band does"
    assert pg.locator("#lvteam .tmtl").count() == pg.locator("#lvteam .tmr:not(.tmh):not(.tmf)").count()


def test_hover_tip_and_footer_summary(ctx_factory, mock):
    pg = page(ctx_factory, mock, "dark")
    c = pg.locator('#lvteam .tmc[data-d="2026-12-23"]').first; c.scroll_into_view_if_needed(); c.hover(); pg.wait_for_timeout(120)
    assert "Aditi" in pg.locator("#lvtip").inner_text() and "4 h" in pg.locator("#lvtip").inner_text()
    assert pg.locator("#lvteam .tmf .tmsum").inner_text() == "7 days · 52 h" and pg.locator('#lvteam .tmr:has(.tmn:text-is("Sumit")) .tmsum').inner_text() == "4 days · 32 h"


def test_full_screen_keeps_bars_on_the_columns(ctx_factory, mock):
    pg = page(ctx_factory, mock, "light", width=1440); pg.click("#lvfs"); pg.wait_for_timeout(200); r = pg.evaluate(JS)
    assert all(b["dx"] <= .5 and b["dw"] <= .5 for b in r["bars"]) and pg.locator("#lvteam .tmb").first.bounding_box()["height"] >= 30
