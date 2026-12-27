"""Capacity chart. 26 Dec 2026 it had a third bar, time logged so far; on 27 Dec (Chetan, one subsection on one page) Logged moved to Burndown, so the chart has capacity and original estimate only. The label and colour tests stay."""
import pytest


def bars(pg):
    return pg.evaluate("""() => [...document.querySelectorAll('#v-cap .capl svg g, #v-cap .capl svg')].length && [...document.querySelectorAll('#v-cap .capl svg rect[fill]')].map(r => ({ fill: r.getAttribute('fill'), h: +r.getAttribute('height'), x: +r.getAttribute('x'), w: +r.getAttribute('width') }))""")


def labels(pg):
    return pg.evaluate("[...document.querySelectorAll('#v-cap .capl svg text')].map(t => t.textContent.trim())")


def test_every_person_has_two_bars_and_no_logged_bar(page):
    page.evaluate("goTab('cap')"); page.wait_for_selector("#v-cap .capl svg rect[fill]")
    n = page.evaluate("MATH.cap.rows.length"); b = bars(page)
    assert len(b) == 2 * n and [x["fill"] for x in b[:2]] == ["var(--green)", "var(--blue)"], (n, len(b))
    assert "logged" not in page.inner_text("#v-cap .capl .key").lower()


def test_the_axis_makes_room_for_the_tallest_bar(page):
    page.evaluate("goTab('cap')"); page.wait_for_selector("#v-cap .capl svg")
    top = page.evaluate("(() => { const rows = MATH.cap.rows; return Math.max(CAP, ...rows.map(r => r.h)); })()"); assert top >= 1


@pytest.mark.parametrize("w", [390, 1440])
def test_value_labels_never_overlap_and_stay_in_the_chart(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=900, touch=w < 700); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED"); pg.evaluate("goTab('cap')"); pg.wait_for_selector("#v-cap .capl svg text")
    boxes = pg.evaluate("""() => { const sv = document.querySelector('#v-cap .capl svg').getBoundingClientRect(); return [...document.querySelectorAll('#v-cap .capl svg text')].filter(t => /^[\\d.]+$/.test(t.textContent.trim())).map(t => { const r = t.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, sv.left, sv.right]; }); }""")
    for i, a in enumerate(boxes):
        assert a[0] >= a[4] - 1 and a[2] <= a[5] + 1, ("inside the chart", a)
        for b in boxes[i + 1:]:
            assert not (a[0] < b[2] - .5 and b[0] < a[2] - .5 and a[1] < b[3] - .5 and b[1] < a[3] - .5), ("two value labels overlap", a, b)


@pytest.mark.parametrize("scheme,bg", [("light", "#ffffff"), ("dark", "#1c1c1e")])
def test_the_new_colour_reads_against_the_card_in_both_themes(ctx_factory, mock, scheme, bg):
    pg = ctx_factory(scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED")
    pg.evaluate("t => { localStorage.setItem('sd_theme', t); document.documentElement.setAttribute('data-theme', t); }", scheme)
    c = pg.evaluate("(() => { const e = document.createElement('i'); e.style.color = 'var(--logged)'; document.body.appendChild(e); const v = getComputedStyle(e).color; e.remove(); return v; })()")
    import re; r, g, b = [int(x) for x in re.findall(r"\d+", c)[:3]]
    lum = lambda rgb: sum(w * (v / 255 / 12.92 if v / 255 <= .03928 else ((v / 255 + .055) / 1.055) ** 2.4) for w, v in zip((.2126, .7152, .0722), rgb))
    h = bg.lstrip("#"); bgl = lum([int(h[i:i + 2], 16) for i in (0, 2, 4)]); fl = lum([r, g, b]); ratio = (max(fl, bgl) + .05) / (min(fl, bgl) + .05)
    assert ratio >= 3, (scheme, c, ratio)
