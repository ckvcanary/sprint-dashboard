"""Wave 3 area A (28 Dec 2026, Chetan): math panels without zero noise, Team calendar with dots and counts only, How it works lights always moving.
The calendar must hold 100 people on one day without a cell growing, fit its card at every width, and keep names in the popover."""
import json, os
import pytest
from test_people_leave import leave_page

SHOTS = "/private/tmp/claude-501/-Users-chetankumarverma-Desktop-Jira-Agent/21dd7634-2352-4deb-a34b-4ea8490899fe/scratchpad/shots"
WIDTHS = [1440, 1280, 1024, 768, 390]


def crowd(n):
    out = [{"name": f"Person {i:03d}", "date": "2026-12-25", "hours": 8 if i % 3 else 4} for i in range(n)]
    out += [{"name": "Sumit", "date": "2026-12-28", "hours": 8}, {"name": "Nikita", "date": "2026-12-28", "hours": 4}, {"name": "Aditi", "date": "2026-12-29", "hours": 8}]
    return out


def cal(ctx_factory, mock, width, scheme="light", n=100, shot=None):
    pg = leave_page(ctx_factory, mock, saved={"_all": crowd(n)}, who=None, width=width); pg.emulate_media(color_scheme=scheme)
    pg.evaluate("n => { for (let i = 0; i < n; i++) LV_PEOPLE.push('Person ' + String(i).padStart(3, '0')); lvMonth = '2026-12'; renderLeave(); }", n)      # the page lists seven people; the extra names stand in for a company of 100
    pg.wait_for_timeout(250); pg.locator("#lvteam").scroll_into_view_if_needed()
    if shot: pg.locator("#lvteam").screenshot(path=f"{SHOTS}/{shot}")
    return pg


@pytest.mark.parametrize("width", WIDTHS)
def test_a_cell_never_holds_a_name_and_never_grows_with_100_people(ctx_factory, mock, width):
    pg = cal(ctx_factory, mock, width, shot=f"cal_{width}_light.png")
    r = pg.evaluate("""() => { const cs = [...document.querySelectorAll('#lvteam .tmcell:not(.pad)')], h = cs.map(c => Math.round(c.getBoundingClientRect().height));
      return { names: cs.filter(c => /Person|Sumit|Nikita|Aditi/.test(c.innerText)).length, hs: [...new Set(h)], over: cs.filter(c => c.scrollHeight > c.clientHeight + 1 || c.scrollWidth > c.clientWidth + 1).length,
        big: document.querySelector('#lvteam .tmcell[data-d="2026-12-25"]').innerText.trim() }; }""")
    assert r["names"] == 0 and len(r["hs"]) == 1 and r["over"] == 0 and r["big"] == "25\n100", r


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_grid_fits_its_card_and_the_page(ctx_factory, mock, width, scheme):
    pg = cal(ctx_factory, mock, width, scheme, shot=f"cal_{width}_{scheme}.png")
    r = pg.evaluate("""() => { const t = document.querySelector('#lvteam').getBoundingClientRect(), g = document.querySelector('#lvteam .tmgrid').getBoundingClientRect(), b = [...document.querySelectorAll('#lvteam .tmtools > *, #lvteam .tmtools button')].map(e => e.getBoundingClientRect()),
      sun = document.querySelectorAll('#lvteam .tmw')[6].getBoundingClientRect(), fs = document.querySelector('#lvfs'), f = fs ? fs.getBoundingClientRect() : null;
      return { grid: [g.left - t.left, t.right - g.right], page: document.documentElement.scrollWidth - document.documentElement.clientWidth, sun: sun.right - t.right, fs: f && f.width ? [f.left - t.left, t.right - f.right] : null, tools: Math.max(0, ...b.map(x => x.right - t.right)), vw: innerWidth, tr: t.right }; }""")
    assert r["page"] <= 0 and r["grid"][0] >= 0 and r["grid"][1] >= 0 and r["sun"] <= 0 and r["tools"] <= 0.5 and (r["fs"] is None or min(r["fs"]) >= 0) and r["tr"] <= r["vw"] + .5, r


def test_day_label_sizes_are_one_scale(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1440)
    s = pg.evaluate("[...new Set([...document.querySelectorAll('#lvteam .tmw, #lvteam .tmcell .n')].map(e => getComputedStyle(e).fontSize))]")
    assert len(s) <= 2, s


@pytest.mark.parametrize("width", [1440, 390])
def test_the_popover_lists_everyone_and_scrolls_inside(ctx_factory, mock, width):
    pg = cal(ctx_factory, mock, width)
    pg.locator('#lvteam .tmcell[data-d="2026-12-25"]').scroll_into_view_if_needed(); pg.evaluate("document.querySelector('#lvteam .tmcell[data-d=\"2026-12-25\"]').click()")
    pg.wait_for_selector(".lvtip")
    r = pg.evaluate("(() => { const t = document.querySelector('.lvtip'), b = t.getBoundingClientRect(); return [t.innerText.includes('Person 099'), t.scrollHeight > t.clientHeight, b.top >= 0 && b.bottom <= innerHeight + .5, getComputedStyle(t).overflowY]; })()")
    assert r[0] and r[1] and r[2] and r[3] in ("auto", "scroll"), r


def test_dots_show_a_person_each_and_a_part_day_is_half(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1440)
    c = pg.locator('#lvteam .tmcell[data-d="2026-12-28"]')
    assert c.locator(".tmdot").count() == 2 and c.locator(".tmdot.part").count() == 1 and c.locator(".tmchip.count").count() == 0
    assert pg.locator('#lvteam .tmcell[data-d="2026-12-25"] .tmchip.count').inner_text() == "100"


def test_full_screen_keeps_the_grid_inside(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1280); pg.click("#lvfs"); pg.wait_for_timeout(250)
    r = pg.evaluate("(() => { const t = document.querySelector('#lvteam').getBoundingClientRect(), g = document.querySelector('#lvteam .tmgrid').getBoundingClientRect(), f = document.querySelector('#lvfs').getBoundingClientRect(); return [g.right <= t.right + .5, f.right <= innerWidth, document.querySelector('#lvteam').scrollWidth <= document.querySelector('#lvteam').clientWidth + 1]; })()")
    assert all(r), r


# ---- math panels
def test_a_person_without_leave_has_no_zero_noise(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())
    from test_math_panels import cap_page
    cap_page(pg, [], ["Nikita"], people=("Nikita", "Sumit")); pg.wait_for_timeout(200)
    leave_block = pg.locator('#v-cap [data-p="leave"]')
    assert leave_block.count() == 0 or "None" in leave_block.first.inner_text()
    assert "of leave = " not in pg.locator("#v-cap").inner_text()
    assert pg.locator("#v-cap .mtl", has_text="Leave").first.inner_text().split("\n")[1:2] == ["None"]
    pg.locator("#v-cap").screenshot(path=f"{SHOTS}/cap_noleave.png")


# ---- tagline
def test_the_how_tagline_is_new(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="how"]')
    assert pg.locator(".cxtease").inner_text() == "From Jira to your screen, one step at a time."


# ---- How it works lights always move
def lights(pg):
    return pg.evaluate("""() => { const dots = [...document.querySelectorAll('#hxlines .hxd')].map(c => { const r = c.getBoundingClientRect(); return [Math.round(r.left * 10) / 10, Math.round(r.top * 10) / 10]; }),
      ring = getComputedStyle(document.querySelector('.cxhero .cxring i')).getPropertyValue('--cxa'), lt = document.querySelector('.cxs .lt:not(.gl)'), dash = lt ? getComputedStyle(lt).strokeDashoffset : '';
      return { dots, ring, dash, still: document.querySelector('#hxlines').classList.contains('still'), paused: document.querySelector('#hxlines').animationsPaused() }; }""")


def moving(pg):
    pg.evaluate("document.querySelector('#hxm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(400)
    a = lights(pg); pg.wait_for_timeout(700); b = lights(pg)
    assert not a["still"] and not b["paused"], (a, b)
    assert a["dots"] and a["dots"] != b["dots"], ("Pull diagram lights do not move", a, b)
    pg.evaluate("document.querySelector('.cxhero').scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
    h1 = lights(pg); pg.wait_for_timeout(700); h2 = lights(pg)
    assert h1["ring"] != h2["ring"], ("hero ring does not move", h1["ring"], h2["ring"])


def how(ctx_factory, mock, width=1440, scheme="light"):
    pg = ctx_factory(width=width, scheme=scheme, now=None); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="how"]'); pg.wait_for_selector("#hxm", state="attached"); return pg


def test_lights_move_on_a_direct_click(ctx_factory, mock):
    moving(how(ctx_factory, mock))


def test_lights_move_after_going_away_and_back(ctx_factory, mock):
    pg = how(ctx_factory, mock); moving(pg)
    for tab in ("map", "cap", "bd"):
        pg.click(f'[data-tab="{tab}"]'); pg.wait_for_timeout(300); pg.click('[data-tab="how"]'); pg.wait_for_selector("#hxlines .hxd", state="attached"); moving(pg)


def test_lights_move_after_a_hidden_tab_is_shown_again(ctx_factory, mock):
    pg = how(ctx_factory, mock); moving(pg)
    pg.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(300)
    pg.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => false}); document.dispatchEvent(new Event('visibilitychange'))"); moving(pg)


def test_lights_move_after_the_theme_changes(ctx_factory, mock):
    pg = how(ctx_factory, mock); pg.evaluate("document.documentElement.setAttribute('data-theme','dark')"); moving(pg)
    pg.evaluate("document.documentElement.setAttribute('data-theme','light')"); moving(pg)


def test_lights_move_after_a_resize(ctx_factory, mock):
    pg = how(ctx_factory, mock); pg.set_viewport_size({"width": 1200, "height": 800}); pg.wait_for_timeout(300); moving(pg)
    pg.set_viewport_size({"width": 600, "height": 800}); pg.wait_for_timeout(300); pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(400); moving(pg)


def test_lights_move_after_a_reload_on_the_page(ctx_factory, mock):
    pg = how(ctx_factory, mock); pg.reload(); pg.wait_for_function("D.stories.length > 0")
    if not pg.locator("#hxlines .hxd").count(): pg.click('[data-tab="how"]')
    pg.wait_for_selector("#hxlines .hxd", state="attached"); moving(pg)


def test_lights_move_when_the_page_was_scrolled_away_during_a_redraw(ctx_factory, mock):
    pg = how(ctx_factory, mock); pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(300)
    pg.evaluate("window.dispatchEvent(new Event('resize'))"); pg.wait_for_timeout(300); moving(pg)
    pg.screenshot(path=f"{SHOTS}/how_after.png")


def test_a_stale_watcher_cannot_rest_a_new_render(ctx_factory, mock):
    pg = how(ctx_factory, mock)
    for _ in range(3): pg.click('[data-tab="bd"]'); pg.click('[data-tab="how"]')
    assert pg.evaluate("hxRest === false && cxOff.length >= 3"), pg.evaluate("[hxRest, cxOff.length]")
    moving(pg)


def test_real_reduce_motion_keeps_it_still(ctx_factory, mock):
    pg = ctx_factory(width=1440, now=None); pg.emulate_media(reduced_motion="reduce"); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="how"]'); pg.wait_for_selector("#hxlines", state="attached")
    assert pg.evaluate("document.querySelector('#hxlines').classList.contains('still')")


# ---- How it works: info boxes and Refresh limits alignment
HOW_JS = """() => { const out = []; const vw = innerWidth, vh = innerHeight, R = e => e.getBoundingClientRect();
  const cards = [...document.querySelectorAll('#hxm .chipc, #hxhub, #hxout, .hwflow .fnode')];
  const btns = [...document.querySelectorAll('#v-how .ibtn[data-tip]')].filter(b => R(b).width > 0);
  for (const b of btns) { b.scrollIntoView({block: 'center'}); b.dispatchEvent(new MouseEvent('click', {bubbles: true})); const g = document.getElementById('gtip'); if (g.hidden) { out.push([b.dataset.tip, 'no box']); continue; }
    const t = R(g), r = R(b), own = b.closest('.chipc, .fnode'), inx = !(t.right <= r.left || t.left >= r.right || t.bottom <= r.top || t.top >= r.bottom);
    const hitCards = btns.filter(o => o !== b && !(t.right <= R(o).left || t.left >= R(o).right || t.bottom <= R(o).top || t.top >= R(o).bottom)).length;
    const bad = []; if (t.left < -.5 || t.top < -.5 || t.right > vw + .5 || t.bottom > vh + .5) bad.push('outside'); if (inx) bad.push('covers its button'); if (hitCards && vw > 720) bad.push('covers ' + hitCards + ' other (i) buttons');
    if (/What each one means/i.test(g.innerText)) bad.push('heading'); if (bad.length) out.push([b.dataset.tip, bad.join()]);
    document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'})); }
  return [btns.length, out]; }"""


@pytest.mark.parametrize("width", [1440, 1024, 768, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_how_it_works_info_boxes_stay_beside_their_button(ctx_factory, mock, width, scheme):
    pg = how(ctx_factory, mock, width=width, scheme=scheme)
    pg.evaluate("document.querySelectorAll('#v-how details').forEach(d => d.open = true)")
    n, bad = pg.evaluate(HOW_JS)
    assert n >= 10 and not bad, bad


def test_the_jira_box_is_plain(ctx_factory, mock):
    pg = how(ctx_factory, mock); pg.evaluate("document.querySelector('#hxm .ibtn[data-tip=\"@n1\"]').click()")
    t = pg.locator("#gtip").inner_text(); assert "WHAT EACH ONE MEANS" not in t.upper() and "What it reads" in t and "What it never does" in t and "Read-only" not in t


@pytest.mark.parametrize("width", [1440, 1024, 768, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_refresh_limits_share_one_left_and_right_edge(ctx_factory, mock, width, scheme):
    pg = how(ctx_factory, mock, width=width, scheme=scheme); pg.evaluate("document.querySelectorAll('#v-how details').forEach(d => d.open = true)")
    r = pg.evaluate("""() => { const q = s => document.querySelector('#v-how .lim ' + s), R = e => e.getBoundingClientRect(), b = R(q('.capt b')), c = R(q('.capt span')), bar = R(q('.meter2')), tb = R(q('table')), t0 = q('table tbody td'), rg = document.createRange(); rg.selectNodeContents(t0.firstElementChild || t0);
      const cs = e => getComputedStyle(e); return { title: b.left, bar: [bar.left, bar.right], table: [tb.left, tb.right], count: c.right, cell: rg.getBoundingClientRect().left, size: [cs(q('.capt b')).fontSize, cs(q('.capt span')).fontSize], base: [b.bottom, c.bottom] }; }""")
    assert abs(r["title"] - r["bar"][0]) < .6 and abs(r["bar"][0] - r["table"][0]) < .6 and abs(r["bar"][1] - r["table"][1]) < .6 and abs(r["count"] - r["bar"][1]) < .6 and abs(r["cell"] - r["title"]) < 1.5, r
    assert r["size"][0] == r["size"][1] and abs(r["base"][0] - r["base"][1]) < 1.5, r


# ---- legends are short labels (28 Dec 2026)
def test_the_capacity_legend_is_a_short_label_with_its_note_under_the_i(ctx_factory, mock):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="cap"]'); pg.wait_for_selector(".keytop")
    k = [" ".join(x.split()) for x in pg.locator(".keytop > span").all_inner_texts()]
    assert k == ["Capacity after leave i", "Original estimate"] or [x.rstrip(" i") for x in k] == ["Capacity after leave", "Original estimate"], k
    pg.evaluate("document.querySelector('.keytop .ibtn').click()"); t = pg.locator("#gtip").inner_text(); assert "Sprint Planning" in t and "capacity days" in t.lower() or "fixed" in t.lower(), t
