"""Time logged each day (Burndown, Per person): cells against an independent model, date labels, the weekend column, the legend"""
import json
import pytest

pytestmark = [pytest.mark.guard, pytest.mark.math]
DH = 8


def grid_model(logs, E, cap_days, sd, wd0, ad):
    out, daily = {}, (E / cap_days if cap_days else 0)
    for d in sd:
        if d < wd0 or d > ad: out[d] = "na"
        else:
            lg = logs.get(d, 0); out[d] = "ok" if lg + .05 >= daily else "now" if d == ad else "warn" if lg > 0 else "bad"
    return out


def open_person_view(ctx_factory, mock, weekend=False, width=1440, touch=False):
    pg = ctx_factory(width=width, height=900 if width > 500 else 844, touch=touch)
    if weekend:
        def bd(route):
            r = route.fetch(); d = r.json(); d["S24"]["people"]["Nikita"]["logs"]["2026-11-07"] = 3.0; d["S24"]["people"]["Sumit"]["logs"]["2026-11-08"] = 8.0
            route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
        pg.route("**/data/burndown.json*", bd)
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelector('[data-tab=bd]').click()"); pg.click("[data-bdview=person]"); pg.wait_for_selector("#dgrid"); return pg


def test_cells_match_the_model(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock)
    data = pg.evaluate("() => { const s = BD.S24; return {sd: sprintDays(s), wd: workDays(s.win), people: s.people, ad: asOfIST().slice(0, 10)}; }")
    for r in pg.locator("#dgrid .dgr:not(.dgh)").all():
        name = r.locator(".dgn").inner_text().strip(); p = data["people"][name]; cells = r.locator(".dgc").all()
        exp = grid_model(p["logs"], p["E"], len(data["wd"]), data["sd"], data["wd"][0], data["ad"])
        for d, c in zip(data["sd"], cells):
            cls = c.get_attribute("class").split()[1]; assert cls == exp[d], (name, d, cls, exp[d])
            if cls in ("ok", "warn", "bad"): assert c.inner_text() == f"{round(p['logs'].get(d, 0), 1):g}", (name, d, c.inner_text())
        assert r.locator(".dgt").inner_text() == f"{round(sum(h for d, h in p['logs'].items() if d <= data['ad']), 1):g}"


def test_day_labels_are_weekday_and_date_not_letters(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock); heads = [h.replace("\n", " ") for h in pg.locator("#dgrid .dgh span").all_inner_texts()]
    assert heads[1:11] == ["Mon 9 Nov", "Tue 10 Nov", "Wed 11 Nov", "Thu 12 Nov", "Fri 13 Nov", "Mon 16 Nov", "Tue 17 Nov", "Wed 18 Nov", "Thu 19 Nov", "Fri 20 Nov"], heads
    assert heads[-1] == "Total logged"


def test_each_weekend_day_with_time_has_its_own_dated_column_and_the_total_still_adds_up(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock, weekend=True); heads = [h.replace("\n", " ") for h in pg.locator("#dgrid .dgh span").all_inner_texts()]
    wk = [h for h in heads if h.startswith(("Sat ", "Sun "))]
    assert wk and all(h.split()[0] in ("Sat", "Sun") and h.split()[1].isdigit() for h in wk) and "Weekend" not in " ".join(heads) and "+" not in "".join(heads), heads      # named by weekday and date
    rows = {r.locator(".dgn").inner_text().strip(): r for r in pg.locator("#dgrid .dgr:not(.dgh)").all()}
    ex = lambda n: sum(float(c.inner_text() or 0) for c in rows[n].locator(".dgc.xtra").all())
    assert ex("Nikita") == 3 and ex("Sumit") == 8 and ex("Aditi") == 0
    assert all(rows["Nikita"].locator(".dgc.xtra").count() == len(wk) for _ in [0])
    cells = sum(float(c.inner_text() or 0) for c in rows["Nikita"].locator(".dgc").all() if c.inner_text() not in ("", "L")); assert abs(cells - float(rows["Nikita"].locator(".dgt").inner_text())) < .11      # xtra cells are inside .dgc, so the sum is the total
    assert all(c.get_attribute("class").split()[1] == "xtra" for c in rows["Nikita"].locator(".dgc.xtra").all())      # never judged green, amber or red


def test_no_weekend_logs_means_no_weekend_column(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock); heads = [h.replace("\n", " ") for h in pg.locator("#dgrid .dgh span").all_inner_texts()]
    assert not [h for h in heads if h.startswith(("Sat ", "Sun ", "Weekend"))], heads


def test_legend_uses_pace_words_and_the_same_tags(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock); pg.locator("#dgrid .ibtn").scroll_into_view_if_needed(); pg.wait_for_timeout(400); pg.locator("#dgrid .ibtn").hover(); pg.wait_for_selector("#gtip:not([hidden])")
    t = pg.inner_text("#gtip").lower(); assert "on pace" in t and "behind pace" in t and "nothing logged" in t and "daily pace target" in t and "calculation" in t
    assert pg.locator("#gtip .tag").count() == 3 and "missing" not in t and "behind on logging" not in t


def test_phone_grid_fits_without_sideways_scroll(ctx_factory, mock):
    pg = open_person_view(ctx_factory, mock, weekend=True, width=390, touch=True); pg.wait_for_timeout(300)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert pg.evaluate("[...document.querySelectorAll('#dgrid *')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1); }).length") == 0


def test_every_row_adds_up_to_its_total_including_the_planning_day(ctx_factory, mock):
    """17 Dec: Sprint 26 showed 3 h and 4 h logged in the total while every cell was blank, because the hours were logged on the Sprint Planning day."""
    pg = ctx_factory(width=1440)
    def bd(route):
        r = route.fetch(); d = r.json(); p = d["S24"]["people"]; p["Sumit"]["logs"]["2026-11-10"] = 3.0; p["Nikita"]["logs"]["2026-11-09"] = 1.5; p["Nikita"]["logs"]["2026-11-07"] = 2.0
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/burndown.json*", bd)
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelector('[data-tab=bd]').click()"); pg.click("[data-bdview=person]"); pg.wait_for_selector("#dgrid")
    rows = pg.evaluate("[...document.querySelectorAll('#dgrid .dgr:not(.dgh)')].map(r => [r.querySelector('.dgn').innerText.trim(), [...r.querySelectorAll('.dgc')].map(c => c.innerText.trim()), r.querySelector('.dgt').innerText.trim()])")
    assert rows
    for name, cells, total in rows:
        s = sum(float(c) for c in cells if c.replace('.', '', 1).isdigit()); assert abs(s - float(total)) < .06, (name, cells, total)
    sumit = [r for r in rows if r[0] == "Sumit"][0]; assert "3" in sumit[1], "the planning day cell shows the 3 h"
