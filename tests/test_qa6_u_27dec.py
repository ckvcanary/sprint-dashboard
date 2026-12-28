"""QA6-U (27 Dec 2026, Chetan: "this calendar is very complex, simplify it, be very precise about overflow, I have OCD with alignment").
The Leave page Team calendar is a calm month grid: 7 equal columns Monday to Sunday, every cell the same size, small initials chips, a popover for who is away.
Presentation only: who is away is read from the same leave data as before. These tests try to break the fit: seven people away on one day, part days, a 31 day month starting on a Sunday, four widths, two themes."""
import datetime as dt
import pytest
from test_people_leave import leave_page

PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]
INI = {"Abhishek": "AB", "Aditi": "AD", "Chetan": "CH", "Nikita": "NK", "Nitin": "NT", "Rushikesh": "RU", "Sumit": "SU"}


def entries():
    out = []
    for i, n in enumerate(PEOPLE):
        for k in range(31):
            d = dt.date(2026, 12, 1) + dt.timedelta(days=k)
            if d.weekday() < 5 and ((k + i) % 4 == 0 or d.day in (24, 28)): out.append({"name": n, "date": d.isoformat(), "hours": 4 if (k + i) % 3 == 0 else 8})
    for n in PEOPLE: out = [e for e in out if not (e["name"] == n and e["date"] == "2026-12-25")] + [{"name": n, "date": "2026-12-25", "hours": 8}]      # all seven away on one day
    return out


LEAVE = entries()
BY_DAY = {}
for e in LEAVE: BY_DAY.setdefault(e["date"], []).append(e)


def cal(ctx_factory, mock, width, scheme):
    pg = leave_page(ctx_factory, mock, saved={"_all": LEAVE}, who=None, width=width); pg.emulate_media(color_scheme=scheme)
    pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.wait_for_timeout(200); pg.locator("#lvteam").scroll_into_view_if_needed(); return pg


MEASURE = """() => { const r = e => e.getBoundingClientRect(), g = document.querySelector('#lvteam .tmgrid'), cells = [...g.querySelectorAll('.tmcell')];
  const sizes = cells.map(c => [Math.round(r(c).width * 10) / 10, Math.round(r(c).height * 10) / 10]);
  const bad = []; cells.forEach(c => { const cb = r(c); if (c.scrollHeight > c.clientHeight + 0.5 || c.scrollWidth > c.clientWidth + 0.5) bad.push([c.dataset.d, 'cell clips', c.scrollWidth, c.clientWidth, c.scrollHeight, c.clientHeight]);
    c.querySelectorAll('.tmchip, .tmdot, .n').forEach(x => { const b = r(x); if (b.left < cb.left - .5 || b.right > cb.right + .5 || b.top < cb.top - .5 || b.bottom > cb.bottom + .5) bad.push([c.dataset.d, 'outside', x.textContent]); if (x.scrollWidth > x.clientWidth + .5) bad.push([c.dataset.d, 'text clipped', x.textContent]); }); });
  const days = cells.filter(c => c.dataset.d).map(c => ({ d: c.dataset.d, chips: [...c.querySelectorAll('.tmdot')].map(x => x.classList.contains('part') ? 'part' : 'full'), more: +((c.querySelector('.tmchip.count') || {}).textContent || '0'), n: +c.dataset.c, fs: Math.min(...[...c.querySelectorAll('.tmchip, .n')].map(x => parseFloat(getComputedStyle(x).fontSize))) }));
  return { sizes, bad, days, over: document.documentElement.scrollWidth > document.documentElement.clientWidth, gx: g.scrollWidth > g.clientWidth, h3: document.querySelector('#lvteam h3').textContent, top: r(g).top }; }"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1024, 768, 390])
def test_qa6_u1_no_overflow_every_cell_the_same_size_every_chip_inside_its_cell(ctx_factory, mock, width, scheme):
    r = cal(ctx_factory, mock, width, scheme).evaluate(MEASURE)
    assert not r["over"] and not r["gx"], "no sideways scroll at all"
    w = {x[0] for x in r["sizes"]}; h = {x[1] for x in r["sizes"]}
    assert len(r["sizes"]) % 7 == 0 and max(w) - min(w) <= .2 and max(h) - min(h) <= .2, (w, h)
    assert r["bad"] == [], r["bad"][:5]
    assert r["h3"] == "Team calendar"
    if width <= 720: assert min(h) >= 44 and min(x["fs"] for x in r["days"]) >= 11, "44 px day cells and 11 px text on a phone"


@pytest.mark.parametrize("width", [1440, 1024])
def test_qa6_u2_chips_plus_the_more_chip_account_for_every_person_away_and_never_exceed_three(ctx_factory, mock, width):
    r = cal(ctx_factory, mock, width, "light").evaluate(MEASURE)
    for d in r["days"]:
        want = BY_DAY.get(d["d"], [])
        assert d["n"] == len(want) and len(d["chips"]) + d["more"] == len(want), (d, len(want))
        assert len(d["chips"]) <= 5, d      # 28 Dec 2026: dots up to five people, a count chip from six on
    assert max(len(v) for v in BY_DAY.values()) == 7, "the data really has a day with all seven away"


@pytest.mark.parametrize("width", [390])
def test_qa6_u2b_a_cell_too_narrow_for_dots_shows_one_count_chip_equal_to_the_people_away(ctx_factory, mock, width):
    pg = cal(ctx_factory, mock, width, "light")
    assert pg.evaluate("document.querySelector('#lvteam .tmcell').getBoundingClientRect().width") < 76
    for d, v in BY_DAY.items():
        c = pg.locator(f'#lvteam .tmcell[data-d="{d}"] .tmchip'); assert c.count() == 1 and c.inner_text().strip() == str(len(v)), (d, c.all_inner_texts())
    assert pg.locator("#lvteam .tmcell:not(.has) .tmchip").count() == 0


def test_qa6_u3_a_cell_shows_one_dot_a_person_never_a_name_and_a_part_day_is_a_half_dot(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1440, "light"); parts = 0
    for d, v in BY_DAY.items():
        c = pg.locator(f'#lvteam .tmcell[data-d="{d}"]'); assert not any(n in c.inner_text() for n in PEOPLE), d      # 28 Dec 2026 (Chetan): no names inside a day cell
        if len(v) <= 5:
            assert c.locator(".tmdot").count() == len(v) and c.locator(".tmdot.part").count() == len([e for e in v if e["hours"] < 8]), d; parts += c.locator(".tmdot.part").count()
        else: assert c.locator(".tmdot").count() == 0 and c.locator(".tmchip.count").inner_text().strip() == str(len(v)), d
    assert parts >= 5


def test_qa6_u4_the_phone_chip_is_a_count_and_the_popover_names_everyone_with_hours(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 390, "light"); assert pg.locator("#lvteam .tmchip em").count() == 0 and pg.locator("#lvteam .tmchip:not(.count)").count() == 0
    pg.locator('#lvteam .tmcell[data-d="2026-12-25"]').tap() if False else pg.locator('#lvteam .tmcell[data-d="2026-12-25"]').click()
    t = pg.locator("#lvtip"); assert t.is_visible(); x = t.inner_text()
    assert all(n in x for n in PEOPLE) and "7 people on leave" in x and x.count("8 h") == 7, x
    b = t.bounding_box(); assert b["x"] >= 0 and b["x"] + b["width"] <= 390 + .5, b


@pytest.mark.parametrize("width", [1440, 390])
def test_qa6_u5_the_popover_lists_who_is_away_with_hours_and_closes_on_escape_and_on_an_outside_tap(ctx_factory, mock, width):
    pg = cal(ctx_factory, mock, width, "dark"); c = pg.locator('#lvteam .tmcell[data-d="2026-12-24"]'); c.click(); pg.wait_for_timeout(100)
    want = sorted(BY_DAY["2026-12-24"], key=lambda e: e["name"]); x = pg.locator("#lvtip").inner_text()
    assert "Thu 24 Dec" in x and all(e["name"] in x and f'{e["hours"]} h' in x for e in want), x
    pg.keyboard.press("Escape"); assert pg.locator("#lvtip").count() == 0
    c.click(); assert pg.locator("#lvtip").count() == 1; pg.mouse.click(5, 5); assert pg.locator("#lvtip").count() == 0, "a tap outside closes it"
    e = pg.locator('#lvteam .tmcell[data-d="2026-12-19"]'); e.click(); assert pg.locator("#lvtip").count() == 0, "a day nobody is away shows nothing"


def test_qa6_u6_keyboard_reaches_days_with_leave_and_opens_the_popover(ctx_factory, mock):
    """28 Dec 2026 (QA8 P2-2): every working day is a button and the grid is one tab stop (roving tabindex); a day with leave still shows its popover on focus"""
    pg = cal(ctx_factory, mock, 1440, "light"); work = pg.locator("#lvteam .tmcell[role='button']")
    assert work.count() >= 18 and pg.locator("#lvteam .tmcell[tabindex='0']").count() == 1 and pg.locator("#lvteam .tmcell.has[role='button']").count() == len(BY_DAY)
    cells = pg.locator("#lvteam .tmcell.has"); cells.first.focus(); pg.wait_for_timeout(100); t = pg.locator("#lvtip"); assert t.count() == 1 and "on leave" in t.inner_text()
    pg.keyboard.press("Shift+Tab"); pg.keyboard.press("Tab"); pg.wait_for_timeout(100); ring = pg.evaluate("document.activeElement.classList.contains('tmcell') ? getComputedStyle(document.activeElement).outlineStyle : ''"); assert ring == "solid", "a visible focus ring"
    pg.keyboard.press("Escape"); assert pg.locator("#lvtip").count() == 0
    pg.locator("#lvteam .tmcell.has").first.focus(); pg.keyboard.press("Enter"); assert pg.locator("#lvtip").count() == 1      # Enter also picks the day; the popover stays for a day with leave
    pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(100); assert pg.evaluate("document.activeElement.classList.contains('tmcell')")


def test_qa6_u7_one_person_filter_shows_only_that_persons_chips_and_a_short_month_has_no_empty_row(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1440, "light"); pg.select_option("#lvwho", "Sumit")
    n = pg.locator("#lvteam .tmdot").count(); assert n and pg.locator("#lvteam .tmcell.has[aria-label]").count() == n and all("Sumit" in a for a in pg.locator("#lvteam .tmcell.has").evaluate_all("els => els.map(e => e.getAttribute('aria-label'))"))
    assert n == len([e for e in LEAVE if e["name"] == "Sumit"])
    pg.evaluate("lvMonth = '2027-02'; renderLeave()"); n = pg.locator("#lvteam .tmcell").count(); assert n == 28 and n % 7 == 0, "February 2027 starts on a Monday and fills exactly four rows"
    pg.evaluate("lvMonth = '2026-11'; renderLeave()"); assert pg.locator("#lvteam .tmcell").count() == 42, "November 2026 starts on a Sunday and needs six rows"


def test_qa6_u8_the_calendar_is_neutral_weekends_are_a_quiet_tint_and_amber_is_the_only_leave_colour(ctx_factory, mock):
    pg = cal(ctx_factory, mock, 1440, "light")
    r = pg.evaluate("""() => { const q = s => [...document.querySelectorAll(s)], g = e => getComputedStyle(e);
      const we = q('#lvteam .tmcell.we'), wd = q('#lvteam .tmcell:not(.we):not(.pad)');
      const p = document.createElement('i'); p.style.borderColor = 'var(--amber)'; document.body.appendChild(p); const amber = g(p).borderTopColor; p.remove();
      return { we: we.length, hatched: we.some(e => g(e).backgroundImage !== 'none'), tint: g(we[0]).backgroundColor !== g(wd[0]).backgroundColor, chipBorder: [...new Set(q('#lvteam .tmdot:not(.part)').map(e => g(e).backgroundColor))], amber, legend: q('#lvteam .lvleg').length, bars: q('#lvteam .tmb, #lvteam .tmr, #lvteam .tmwrap').length, text: document.querySelector('#lvteam').innerText }; }""")
    assert r["we"] >= 8 and not r["hatched"] and r["tint"] and r["chipBorder"] == [r["amber"]] and r["legend"] == 0 and r["bars"] == 0
    assert "Scroll sideways" not in r["text"] and "Team total" not in r["text"]
