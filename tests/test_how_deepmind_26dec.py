"""How it works, launch-page finish (26 Dec 2026): one ring of light clipped inside the hero, calm motion, AA headline, no overflow, seven steps in order."""
import os, re
import pytest

pytestmark = pytest.mark.guard
SHOTS = os.environ.get("HOW_SHOTS")


def open_how(pg):
    pg.click('[data-tab="how"]'); pg.wait_for_selector(".cxhero"); pg.evaluate("document.querySelectorAll('#v-how .reveal').forEach(e => e.classList.add('in'))")


def lum(c):
    r, g, b = [int(float(x)) / 255 for x in re.findall(r"[\d.]+", c)[:3]]
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def ratio(a, b):
    x, y = sorted([lum(a), lum(b)], reverse=True); return (x + .05) / (y + .05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_ring_is_clipped_inside_the_hero_and_headline_is_readable(ctx_factory, mock, scheme):
    pg = ctx_factory(scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxhero')).overflow") == "hidden"
    hero = pg.evaluate("(() => { const r = document.querySelector('.cxhero').getBoundingClientRect(), p = document.querySelector('.cxpaper').getBoundingClientRect(); return [r.left >= p.left - 1, r.right <= p.right + 1]; })()")
    assert hero == [True, True]
    ink = pg.evaluate("getComputedStyle(document.querySelector('.cxbig')).color"); bg = pg.evaluate("getComputedStyle(document.querySelector('.cxpaper')).backgroundColor")
    assert ratio(ink, bg) >= 4.5, (ink, bg)
    em = pg.evaluate("getComputedStyle(document.querySelector('.cxbig em')).color"); assert ratio(em, bg) >= 4.5, (em, bg)
    if SHOTS: pg.screenshot(path=f"{SHOTS}/how-{scheme}-1440.png", full_page=True)


def test_breathing_stops_under_reduced_motion(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxcore'), '::before').animationName") == "cxb"
    pg.emulate_media(reduced_motion="reduce")
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxcore'), '::before').animationName") == "none"


@pytest.mark.parametrize("w", [320, 390, 768, 1024, 1440])
def test_no_horizontal_overflow(ctx_factory, mock, w):
    pg = ctx_factory(width=w, height=900); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), w
    assert pg.evaluate("document.querySelector('.cxpaper').scrollWidth <= document.querySelector('.cxpaper').clientWidth + 1"), w
    if w <= 720:      # small screens: text 11 px or more, taps 44 px
        small = pg.evaluate("[...document.querySelectorAll('.cxpaper *')].filter(e => e.children.length === 0 && e.textContent.trim() && parseFloat(getComputedStyle(e).fontSize) < 11).length"); assert small == 0
        tall = pg.evaluate("[...document.querySelectorAll('.cxpaper button:not(.ibtn), .cxpaper summary')].filter(e => e.offsetParent && e.getBoundingClientRect().height < 44 - .5).length"); assert tall == 0, pg.evaluate("[...document.querySelectorAll('.cxpaper button:not(.ibtn), .cxpaper summary')].filter(e => e.offsetParent && e.getBoundingClientRect().height < 43.5).map(e => e.className + '|' + Math.round(e.getBoundingClientRect().height)).join(' ')")
    if SHOTS and w == 390: pg.screenshot(path=f"{SHOTS}/how-390.png", full_page=True)


def test_seven_steps_in_order(page):
    open_how(page)
    nums = page.locator(".cxp .cxn").all_inner_texts(); assert nums == ["01", "02", "03", "04", "05", "06", "07"]
    titles = [t.lower() for t in page.locator(".cxp .cxt").all_inner_texts()]
    for want, got in zip(["journey", "refreshes", "kept", "backlog", "rules", "account", "links"], titles): assert want in got, (want, got)
    for i in ("hwdata", "hwfiles", "hwbacklog", "hwrules", "hwleave", "hxm"): assert page.locator("#" + i).count() == 1, i
    assert page.locator(".cxfacts").count() == 0 and page.locator(".cxtag").count() == 0
    tease = page.locator(".cxhero .cxtease").inner_text(); assert 0 < len(tease) < 60 and "\u2014" not in tease and "Jira" in tease
