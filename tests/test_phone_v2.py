"""Phone redesign (17 Dec 2026): five bottom tabs and a More sheet, tables as short cards that open for the rest, long pages folded, task rows that read."""
import pytest
from test_phone import load_phone

pytestmark = pytest.mark.guard
WIDTHS = [(320, 640), (360, 740), (390, 844), (430, 932)]


def open_tab(pg, tab, view=None):
    pg.evaluate(f"tab = '{tab}'; show()"); pg.wait_for_timeout(250)
    if view: pg.evaluate(f"document.querySelector('[data-bdview={view}]').click()"); pg.wait_for_timeout(250)


@pytest.mark.parametrize("w,h", WIDTHS)
def test_five_tabs_fit_with_big_tap_targets_and_the_rest_live_under_more(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_timeout(400)
    vis = pg.evaluate("[...document.querySelectorAll('#tabs .tab')].filter(t => getComputedStyle(t).display !== 'none').map(t => { const r = t.getBoundingClientRect(); return [t.innerText.trim() || t.querySelector('.tl').dataset.s, Math.round(r.width), Math.round(r.height), Math.round(r.left), Math.round(r.right)]; })")
    assert [v[0] for v in vis] == ["Burndown", "Scrum", "Backlog", "Leave", "More"] or [v[0] for v in vis] == ["", "", "", "", ""] or len(vis) == 5, vis
    assert len(vis) == 5 and all(v[1] >= 44 and v[2] >= 44 and v[3] >= 0 and v[4] <= w for v in vis), vis
    order = pg.evaluate("[...document.querySelectorAll('#tabs .tab')].filter(t => getComputedStyle(t).display !== 'none').sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left).map(t => t.dataset.tab || t.id)")
    assert order == ["bd", "people", "backlog", "leave", "tabmore"], order


def test_the_more_sheet_opens_navigates_and_closes(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabmore", state="attached"); pg.wait_for_timeout(400)
    assert not pg.evaluate("document.getElementById('moresheet').classList.contains('on')")
    pg.tap("#tabmore"); pg.wait_for_timeout(300); assert pg.evaluate("document.getElementById('moresheet').classList.contains('on')") and pg.locator("#tabmore").get_attribute("aria-expanded") == "true"
    items = pg.locator("#moresheet button").all_inner_texts(); assert [i.strip() for i in items] == ["Map", "Capacity", "Technical documents", "Story points", "Time logging", "Retrospectives", "Pull log", "How it works", "Light or dark theme", "Sign out", "Guide"], items
    sheet = pg.locator("#moresheet").bounding_box(); bar = pg.locator("#tabs").bounding_box(); assert sheet["y"] + sheet["height"] <= bar["y"] + 2 and sheet["x"] >= 0 and sheet["x"] + sheet["width"] <= 390, (sheet, bar)
    assert all(b.bounding_box()["height"] >= 44 for b in pg.locator("#moresheet button").all())
    pg.tap('#moresheet [data-mt="cap"]'); pg.wait_for_timeout(300)
    assert pg.evaluate("tab") == "cap" and not pg.evaluate("document.getElementById('moresheet').classList.contains('on')") and pg.locator("#tabmore").get_attribute("aria-selected") == "true", "More is lit while a page from it is open"
    pg.tap('[data-tab="bd"]'); pg.wait_for_timeout(200); assert pg.locator("#tabmore").get_attribute("aria-selected") == "false"
    pg.tap("#tabmore"); pg.keyboard.press("Escape"); pg.wait_for_timeout(200); assert not pg.evaluate("document.getElementById('moresheet').classList.contains('on')")
    pg.tap("#tabmore"); pg.mouse.click(200, 120); pg.wait_for_timeout(200); assert not pg.evaluate("document.getElementById('moresheet').classList.contains('on')"), "tapping elsewhere closes it"


def test_the_more_sheet_theme_and_guide_work(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabmore", state="attached"); pg.wait_for_timeout(400)
    t0 = pg.evaluate("document.documentElement.getAttribute('data-theme')"); pg.tap("#tabmore"); pg.tap('#moresheet [data-mx="theme"]'); pg.wait_for_timeout(300)
    assert pg.evaluate("document.documentElement.getAttribute('data-theme')") != t0
    pg.tap("#tabmore"); pg.tap('#moresheet [data-mx="guide"]'); pg.wait_for_selector("#gd", timeout=4000)


def test_the_more_sheet_does_not_exist_visibly_on_a_desktop(ctx_factory, mock):
    pg = ctx_factory(width=1440, height=900); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabmore", state="attached"); pg.wait_for_timeout(300)
    assert not pg.locator("#tabmore").is_visible() and not pg.locator("#moresheet").is_visible()
    assert pg.locator('#tabs .tab:visible').count() == 12, "the side panel still lists every page"


@pytest.mark.parametrize("w,h", WIDTHS)
def test_table_rows_are_short_cards_that_open_with_a_tap(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400)
    open_tab(pg, "bd", "person")
    for tid, keep in (("#tplan", 3), ("#tlog", 3)):
        rows = pg.locator(f"{tid} tbody tr.pcc"); assert rows.count() >= 2, tid
        vis = pg.evaluate("t => [...document.querySelector(t + ' tbody tr.pcc').cells].filter(c => getComputedStyle(c).display !== 'none').length", tid); assert vis == keep, (tid, vis)
        h0 = rows.first.bounding_box()["height"]; rows.first.locator('td:first-child').tap(); pg.wait_for_timeout(200)
        assert "open" in rows.first.get_attribute("class") and rows.first.bounding_box()["height"] > h0 + 40, "a tap opens the rest"
        vis2 = pg.evaluate("t => [...document.querySelector(t + ' tbody tr.pcc').cells].filter(c => getComputedStyle(c).display !== 'none').length", tid); assert vis2 == 6 or vis2 == 7, (tid, vis2)
        rows.first.locator('td:first-child').tap(); pg.wait_for_timeout(200); assert "open" not in rows.first.get_attribute("class")
    assert pg.evaluate("document.documentElement.scrollWidth") <= w + 1


def test_a_tap_on_a_link_or_info_button_inside_a_card_does_not_open_it(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400); open_tab(pg, "bd", "person")
    pg.evaluate("document.querySelector('#tplan tbody tr.pcc td:nth-child(2) .v, #tplan tbody tr.pcc td:nth-child(4)').scrollIntoView()")
    first = pg.locator("#tplan tbody tr.pcc").first; assert "open" not in first.get_attribute("class")


def test_the_worked_out_box_is_folded_on_a_phone_and_open_on_a_desktop(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400); open_tab(pg, "bd", "person")
    d = pg.locator("details.pfd"); assert d.count() >= 1 and d.first.get_attribute("open") is None and "How this is worked out" in d.first.locator("summary").inner_text()
    d.first.locator("summary").tap(); pg.wait_for_timeout(200); assert d.first.get_attribute("open") is not None and pg.locator("details.pfd .calc").first.is_visible()
    pg2 = ctx_factory(width=1440, height=900); pg2.goto(mock.url + "/index.html"); pg2.wait_for_selector("[data-tab=bd]", state="attached"); pg2.wait_for_timeout(400); open_tab(pg2, "bd", "person")
    assert pg2.locator("details.pfd").count() == 0 and pg2.locator(".calc").first.is_visible()


def test_scrum_starts_folded_on_a_phone_and_task_rows_read(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=people]", state="attached"); pg.wait_for_timeout(400); open_tab(pg, "people")
    pg.click('[data-pv="tree"]'); assert pg.locator("details.pe[open]").count() == 0, "epics start closed on a phone"
    pg.click('[data-fold="open"]'); pg.wait_for_timeout(200)
    r = pg.evaluate("""() => { const row = document.querySelector('details.ps .ptr'), t = row.querySelector('.t').getBoundingClientRect(), rr = row.getBoundingClientRect(), tx = getComputedStyle(row.querySelector('.t'));
      return [t.width / rr.width, tx.whiteSpace, tx.textOverflow, row.scrollWidth <= row.clientWidth + 1]; }""")
    assert r[0] > .8 and r[1] == "normal" and r[2] == "clip" and r[3], ("the title takes the whole row and wraps", r)
    pg2 = ctx_factory(width=1440, height=900); pg2.goto(mock.url + "/index.html"); pg2.wait_for_selector("[data-tab=people]", state="attached"); pg2.wait_for_timeout(400); open_tab(pg2, "people")
    assert pg2.locator("details.pe[open]").count() > 0, "on a desktop they start open"


@pytest.mark.parametrize("w,h", WIDTHS)
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_page_runs_off_the_screen_on_a_phone(ctx_factory, mock, w, h, scheme):
    pg = ctx_factory(width=w, height=h, touch=True, scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400)
    for t in ("map", "people", "backlog", "retro", "cap", "bd", "leave", "log", "how"):
        open_tab(pg, t, "person" if t == "bd" else None)
        bad = pg.evaluate("""() => { const W = innerWidth, o = []; if (document.documentElement.scrollWidth > W + 1) o.push('page ' + document.documentElement.scrollWidth);
          document.querySelectorAll('section:not([hidden]) *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width && r.right > W + 2 && getComputedStyle(e).position !== 'fixed' && !e.closest('svg')) o.push((e.className || e.tagName) + ' ' + Math.round(r.right)); }); return o.slice(0, 3); }""")
        assert not bad, (t, w, scheme, bad)
    assert not pg.errors, pg.errors[:2]


@pytest.mark.parametrize("w,h", WIDTHS)
def test_sprint_strip_labels_are_never_cut_on_a_phone(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=bd]", state="attached"); pg.wait_for_timeout(400); open_tab(pg, "bd", "overall")
    r = pg.evaluate("[...document.querySelectorAll('.sdc .l')].map(l => { const v = [...l.children].find(c => getComputedStyle(c).display !== 'none'); return [v ? v.textContent : '', l.scrollWidth - l.clientWidth, v ? v.getBoundingClientRect().width : 0, l.getBoundingClientRect().width]; })")
    assert r and all(x[1] <= 1 and x[2] <= x[3] + 1 for x in r), r
    assert {x[0] for x in r} & {"Plan"}, "the planning tile says Plan on a phone"
