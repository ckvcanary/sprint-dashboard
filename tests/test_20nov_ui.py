"""20 Nov 2026 changes: four burndown cards, success text, toasts on the right edge, Sprint end marker, Completed verdict, ticket panel details"""
import json, re
import pytest
from test_burndown import open_bd
from test_info_tips import hover

pytestmark = pytest.mark.guard
SIZES = [(1440, 900), (1280, 800), (1024, 768), (820, 900), (390, 844)]


# ---------------------------------------------------------------- four cards
def test_four_cards_in_the_agreed_order_with_the_timeline(page):
    open_bd(page)
    # the label text without its (i) button: a later pass wraps the last word and the button in <span class="nw"> (no orphaned button), so the first text node alone
    # was 'Sprint' on some runs and 'Sprint timeline' on others (flaky, 1 in 3 runs, 24 Dec 2026)
    labels = page.evaluate("() => [...document.querySelectorAll('#daywidgets .dwc .fl')].map(e => { const c = e.cloneNode(true); c.querySelectorAll('.ibtn').forEach(b => b.remove()); return c.textContent.replace(/\\s+/g, ' ').trim(); })")
    assert labels == ["Sprint timeline", "Sprint day", "Capacity day", "Sprint success"], labels
    assert page.locator("#wtimeline b").inner_text() == "9 – 20 Nov" and page.locator("#wtimeline em").inner_text() == "Sprint 24 · 10 working days"


@pytest.mark.parametrize("w,h", SIZES)
def test_four_cards_never_overflow_or_overlap(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html"); open_bd(pg)
    r = pg.evaluate("""() => { const cs = [...document.querySelectorAll('#daywidgets .dwc')], out = { cards: cs.length, bad: [], lefts: new Set(), tops: new Set() };
      cs.forEach(c => { const b = c.querySelector('b'), q = c.getBoundingClientRect(); if (b.scrollWidth > b.clientWidth + 1) out.bad.push(c.id + ' text wider than its card'); if (q.right > innerWidth + 1 || q.left < -1) out.bad.push(c.id + ' outside the screen'); out.lefts.add(Math.round(q.left)); out.tops.add(Math.round(q.top)); });
      for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++) { const a = cs[i].getBoundingClientRect(), b = cs[j].getBoundingClientRect(); if (a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1) out.bad.push('overlap ' + cs[i].id + ' ' + cs[j].id); }
      return { cards: out.cards, bad: out.bad, cols: out.lefts.size, rows: out.tops.size, page: document.documentElement.scrollWidth - innerWidth }; }""")
    assert r["cards"] == 4 and not r["bad"] and r["page"] <= 1, r
    assert (r["cols"], r["rows"]) == ((4, 1) if w > 1100 else (2, 2)), r      # one row of four on a laptop, two by two on a tablet or phone
    assert not pg.errors, pg.errors


def test_success_text_has_no_rate_of_one(page):
    open_bd(page); t = hover(page, page.locator("#wsuccess .ibtn")); x = t.inner_text()
    assert "Share of committed tasks that are closed" in x and "rate of 1" not in x.lower() and "100%" not in x.split("Calculation")[0].split("Example")[0], x


# ---------------------------------------------------------------- toasts
def test_toast_text_is_short_and_sits_top_right(page):
    page.evaluate("notify({kind: 'success', title: 'Pulled from Jira', text: '12 tickets updated', meta: '1,041 tickets read'})")
    t = page.locator(".tst.success"); t.wait_for(); page.wait_for_timeout(300)
    b = t.bounding_box(); vp = page.viewport_size
    assert vp["width"] - (b["x"] + b["width"]) <= 28 and b["y"] <= 28 and b["height"] <= 90, (b, vp)      # top right corner of the screen
    assert t.inner_text().replace("\n", " ").replace("×", "").split() == "Pulled from Jira 12 tickets updated 1,041 tickets read".split()


def test_toast_on_a_phone_sits_at_the_very_top_and_covers_no_refresh_button(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844); pg.goto(mock.url + "/index.html"); pg.wait_for_function("() => document.querySelectorAll('#mlist .item, #mlist button, #map .card').length > 0")
    pg.evaluate("notify({kind: 'info', title: 'Pulled from Jira', text: 'No tickets updated', meta: '1,041 tickets read'})"); t = pg.locator(".tst.info"); t.wait_for(); pg.wait_for_timeout(300)
    b = t.bounding_box()
    hdr = pg.evaluate("() => Math.max(...[...document.querySelectorAll('#rfbtn, #guidebtn, .rfcard')].map(e => e.getBoundingClientRect()).filter(r => r.width > 0).map(r => r.bottom))")
    assert b["x"] >= 0 and b["x"] + b["width"] <= 391 and hdr - 1 <= b["y"] <= hdr + 24, (b, hdr)      # 25 Dec 2026: just below the slim phone header (was "the very top" before the header became one slim bar), never over its buttons
    hit = pg.evaluate("""b => [...document.querySelectorAll('#rfbtn, #guidebtn, .rfcard .ibtn')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.top < 200 && !(r.right < b.x || r.left > b.x + b.width || r.bottom < b.y || r.top > b.y + b.height); }).map(e => e.id || e.className)""", b)
    assert not hit, hit      # the toast never covers the Refresh button, the Guide button or the (i) next to Last refreshed


# ---------------------------------------------------------------- Sprint end marker
def test_the_last_friday_is_marked_as_sprint_end(page):
    open_bd(page)
    r = page.evaluate("""() => { const g = [...document.querySelectorAll('#cw svg g.bnd')]; const last = g[g.length - 1], rc = last.querySelector('rect');
      return { n: g.length, text: last.textContent, end: +rc.getAttribute('x') + +rc.getAttribute('width'), plot: BDV.L + BDV.pw, start: +rc.getAttribute('x'), lastSlot: BDV.L + (BDV.slots - 1) / BDV.slots * BDV.pw, title: last.querySelector('title').textContent, slots: BDV.slots }; }""")
    assert r["n"] == 2 and "SPRINT END" in r["text"] and abs(r["end"] - r["plot"]) < .5 and abs(r["start"] - r["lastSlot"]) < .5 and r["slots"] == 10, r      # the band sits exactly on the last working day, Friday
    assert "Sprint end: Fri 20 Nov, Day 10" in r["title"]
    assert "Sprint end · Fri 20 Nov" in page.locator(".bdleg").inner_text()


# ---------------------------------------------------------------- verdict
def test_verdict_is_completed_when_the_remaining_estimate_is_zero(page):
    open_bd(page)
    r = page.evaluate("""() => { const s = BD.S24, wd = workDays(s.win), at = asOfIST(), ad = at.slice(0, 10), mk = (E, burn) => person('X', { E, logs: burn, burn }, wd, at, ad, []);
      return [mk(52, { '2026-11-11': 52 }), mk(0, {}), mk(52, { '2026-11-11': 10 })].map(x => [x.vd, x.vc]); }""")
    assert r[0] == ["Completed", "ok"] and r[1] == ["No work planned", "nil"] and r[2][0] in ("Achievable", "Not achievable"), r      # 52 h estimated and 0 h left is Completed, not Achievable


# ---------------------------------------------------------------- ticket panel
def story_panel(page, key="PROD-9101"):
    page.evaluate("closeD()"); page.wait_for_timeout(350)      # a panel that is already open covers the map
    page.click(f'#map .card[data-s="{key}"]'); d = page.locator("#drawer.on"); d.wait_for(); return d


def task_panel(page, task, story="PROD-9101"):
    d = story_panel(page, story); d.locator(f'[data-t="{task}"]').click(); page.wait_for_function("document.querySelector('#drawer h2')?.textContent.length > 0 && !!document.querySelector('#drawer .kind.task')"); return page.locator("#drawer.on")


def test_task_panel_shows_reporter_assignee_due_date_labels_and_where_it_lives(page):
    d = task_panel(page, "PROD-9111"); facts = page.evaluate("() => Object.fromEntries([...document.querySelectorAll('#drawer .fact')].map(f => [f.querySelector(':scope > span').childNodes[0].textContent.trim(), f.querySelector('b').textContent.trim()]))")
    assert facts["Assignee"] == "Nikita" and facts["Reporter"] == "Chetan Kumar Verma" and facts["Due date"] == "Fri 20 Nov", facts
    assert [l.inner_text() for l in d.locator(".lbl").all()] == ["frontend"]
    w = d.locator(".where").inner_text(); assert "Product Development" in w and "PROD board" in w and "Space" in w and "Board" in w


def test_time_bars_show_estimate_and_logged_with_the_share_logged(page):
    d = task_panel(page, "PROD-9111"); assert d.locator(".trk").count() == 2
    assert d.locator(".tpct").inner_text() == "88% logged" and "8 h" in d.locator(".tb").nth(0).inner_text() and "7 h" in d.locator(".tb").nth(1).inner_text()
    w = d.evaluate("() => [...document.querySelectorAll('#drawer .trk i')].map(i => parseFloat(i.style.width))"); assert w[0] == 100 and abs(w[1] - 87.5) < .1, w      # two bars on one scale
    d = task_panel(page, "PROD-9113"); assert d.locator(".tpct").inner_text() == "0% logged"
    d = task_panel(page, "PROD-9112"); assert d.locator(".tpct").inner_text() == "113% logged" and d.locator(".tpct.over").count() == 1 and d.locator(".trk i.log.over").count() == 1      # over the estimate is red


def test_story_and_epic_panels_add_up_their_tasks(page):
    d = story_panel(page); assert d.locator(".tpct").inner_text() == "64% logged" and "18 h" in d.locator(".tb").nth(0).inner_text() and "11.5 h" in d.locator(".tb").nth(1).inner_text()      # (7 + 4.5 + 0) / (8 + 4 + 6)
    assert [l.inner_text() for l in d.locator(".lbl").all()] == ["zippy", "documentation-task"] and d.locator(".lbl.doc").count() == 1      # the documentation label stands out
    page.keyboard.press("Escape"); page.click('#map .card.epic[data-e="PROD-9001"]'); e = page.locator("#drawer.on"); e.wait_for()
    assert "reporter" in e.inner_text().lower() and e.locator(".tpct").inner_text() == "70% logged", e.inner_text()      # (11.5 + 4) / (18 + 4)


def test_linked_work_items_are_listed_in_the_panel(page):
    d = story_panel(page); lk = d.locator(".item.lkd"); assert lk.count() == 1 and "PROD-9102" in lk.inner_text() and "Linked" in lk.inner_text() and "block" not in lk.inner_text().lower() and "In Testing" in lk.inner_text()
    assert lk.get_attribute("href").endswith("/browse/PROD-9102") and lk.get_attribute("target") == "_blank" and "linked work items (1)" in d.inner_text().lower()
    d = task_panel(page, "PROD-9111"); assert "Linked" in d.locator(".item.lkd").inner_text() and "block" not in d.locator(".item.lkd").inner_text().lower()
    d = task_panel(page, "PROD-9113"); assert "linked work items (0)" in d.inner_text().lower() and "No linked work items in Jira" in d.inner_text()
    order = d.evaluate("() => [...document.querySelectorAll('#drawer .sec .lb')].map(x => x.textContent.replace(/ \\(\\d+\\)$/, ''))")
    assert order.index("Linked work items") < order.index("Comments"), order      # linked items come before the comments


def test_map_page_says_which_space_and_board_it_belongs_to(page):
    t = page.locator("#scopebar").inner_text().replace("\n", " "); assert "Space" in t and "Product Development" in t and "Board" in t and "PROD board" in t, t


def test_old_data_without_the_new_fields_still_opens_cleanly(ctx_factory, mock):
    def strip(route):
        r = route.fetch(); b = r.json(); b.pop("info", None); b.pop("scope", None); route.fulfill(response=r, body=json.dumps(b))
    pg = ctx_factory(); pg.route("**/data/map.json*", strip); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    d = story_panel(pg); assert "appear after the next refresh" in d.inner_text() and "Product Development" in d.inner_text() and not pg.errors, pg.errors      # falls back to the known space and board names


@pytest.mark.parametrize("w,h", [(1440, 900), (390, 844)])
def test_panel_fits_the_screen(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html"); pg.wait_for_function("() => document.querySelectorAll('#mlist .item, #mlist button, #map .card').length > 0")
    pg.evaluate("openItem('s', 'PROD-9101')"); pg.wait_for_selector("#drawer.on"); pg.wait_for_timeout(300)
    r = pg.evaluate("() => { const d = document.querySelector('#drawer'); return { over: d.scrollWidth - d.clientWidth, bars: [...d.querySelectorAll('.tb')].every(t => t.scrollWidth <= t.clientWidth + 1), facts: [...d.querySelectorAll('.fact')].every(f => f.scrollWidth <= f.clientWidth + 1) }; }")
    assert r["over"] <= 1 and r["bars"] and r["facts"], r
    pg.evaluate("openItem('t', 'PROD-9111')"); pg.wait_for_timeout(200)
    r = pg.evaluate("() => { const d = document.querySelector('#drawer'); return d.scrollWidth - d.clientWidth; }"); assert r <= 1


# ---------------------------------------------------------------- chart labels
def test_now_label_finds_a_free_spot_in_awkward_places(page):
    open_bd(page)
    r = page.evaluate("""() => { const box = [60, 16, 1000 - 16 + 6, 16 + 238], out = [];
      const lines = [[[600, 40], [900, 200], [984, 236]], [[600, 60], [984, 238]]];      // two lines falling to the bottom right, like the real chart
      [[984, 236], [984, 120], [984, 30], [500, 236], [500, 30], [60, 236]].forEach(([x, y]) => { const p = placeNowLabel(x, y, 89, 12, box, lines, [[60, 16, 200, 38], [906, 16, 984, 38]]); const l = p.a === 'start' ? p.x : p.x - 89; out.push({ at: [x, y], rect: [l, p.y - 10, l + 89, p.y + 4], h: p.h }); });
      return { out, box }; }""")
    for o in r["out"]:
        l, t, rr, b = o["rect"]; assert l >= 60 - 2 and rr <= 1000 - 16 + 8 and t >= 16 and b <= 16 + 238, o      # inside the plot, never on the axis text below it
    low = r["out"][0]; l, t, rr, b = low["rect"]; dx, dy = low["at"]
    gap = max(0, l - (dx + 5), (dx - 5) - rr) + max(0, t - (dy + 5), (dy - 5) - b)
    assert low["rect"][3] <= 16 + 238 - 1 and (low["h"] == 0 and gap <= 28 or gap <= 28), low      # the case from the screenshot: a dot low on the right edge; since 25 Dec the label stays within 30 px of the dot (its halo keeps it readable over a line)


@pytest.mark.parametrize("w,h", [(1440, 900), (1024, 768), (390, 844)])
def test_no_chart_text_overlaps_other_chart_text(ctx_factory, mock, w, h):
    pg = ctx_factory(width=w, height=h); pg.goto(mock.url + "/index.html"); open_bd(pg); pg.evaluate("() => { bdDay = 3; setGuide(3, true); renderDay(); }"); pg.wait_for_timeout(250)
    bad = pg.evaluate("""() => { const out = []; document.querySelectorAll('#v-bd svg').forEach(svg => { const ts = [...svg.querySelectorAll('text')].filter(t => t.textContent.trim() && getComputedStyle(t).visibility !== 'hidden' && t.getAttribute('visibility') !== 'hidden' && !t.closest('[visibility=hidden]'));
        for (let i = 0; i < ts.length; i++) for (let j = i + 1; j < ts.length; j++) { if (/rotate/.test(ts[i].getAttribute('transform') || '') && /rotate/.test(ts[j].getAttribute('transform') || '')) continue; const a = ts[i].getBoundingClientRect(), b = ts[j].getBoundingClientRect(); const ow = Math.min(a.right, b.right) - Math.max(a.left, b.left), oh = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top); if (ow > 2 && oh > 2) out.push(ts[i].textContent.trim() + ' / ' + ts[j].textContent.trim()); } }); return out.slice(0, 8); }""")
    assert not bad, (w, bad)
