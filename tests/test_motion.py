"""Motion (24 Dec 2026): small treats that run once, 150 to 250 ms, transform and opacity only; no animation on a tab switch; all off with Reduce Motion;
no layout shift when the data arrives; smooth on a phone. Loading indicators (spinner, shimmer, the three-dot pulse) may loop only while something loads."""
import pytest

pytestmark = pytest.mark.guard
ANIMS = """() => document.getAnimations().map(a => { const t = a.effect && a.effect.getTiming ? a.effect.getTiming() : {}; const el = a.effect && a.effect.target; return { name: a.animationName || a.transitionProperty || '', dur: +t.duration || 0, it: t.iterations, cls: el ? (el.id || String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className)).slice(0, 40) : '' }; })"""
LOADING = ("mShim", "mFlow", "mDot", "rot", "rtgsh", "rtgpulse", "pulse", "spin")


def ctx(browser, mock, reduce=False, w=1440, h=900):
    c = browser.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce" if reduce else "no-preference", has_touch=w < 500, is_mobile=w < 500)
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d');")
    return c


def test_one_off_animations_stay_under_250_ms(browser, mock):
    c = ctx(browser, mock); pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    for t in ("map", "bd", "docs", "backlog"):
        pg.evaluate(f"() => {{ tab = '{t}'; if (tab === 'bd') bdView = 'person'; show(); motionIn(false); }}"); pg.wait_for_timeout(30)
        a = pg.evaluate(ANIMS); once = [x for x in a if x["it"] != float("inf") and x["it"] is not None and not any(k in x["name"] for k in LOADING)]
        assert once or t != "map", ("data arrival plays a short fade-in", t)
        assert all(x["dur"] <= 250 for x in once), [x for x in once if x["dur"] > 250][:5]
    c.close()


def test_a_tab_switch_does_not_animate(browser, mock):
    c = ctx(browser, mock); pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.wait_for_timeout(1000)
    pg.evaluate("() => { tab = 'backlog'; show(); }"); a = [x for x in pg.evaluate(ANIMS) if not any(k in x["name"] for k in LOADING) and x["it"] != float("inf")]
    assert not a, a[:5]
    c.close()


def test_nothing_animates_with_reduce_motion(browser, mock):
    c = ctx(browser, mock, reduce=True); pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("() => { tab = 'bd'; bdView = 'person'; DRAWN.clear(); show(); motionIn(false); }"); pg.wait_for_timeout(20)
    a = pg.evaluate(ANIMS); assert all(x["dur"] <= 1 for x in a), [x for x in a if x["dur"] > 1][:5]
    c.close()


def test_no_layout_shift_when_the_data_arrives(browser, mock):
    c = ctx(browser, mock); c.add_init_script("window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: 'layout-shift', buffered: true });")
    pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.wait_for_timeout(900)
    assert pg.evaluate("window.__cls") <= 0.02, pg.evaluate("window.__cls")
    c.close()


def test_scrolling_stays_smooth_on_a_phone(browser, mock):
    c = ctx(browser, mock, w=390, h=844); pg = c.new_page(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.evaluate("() => { tab = 'backlog'; show(); }"); pg.wait_for_timeout(300)
    fps = pg.evaluate("""() => new Promise(res => { let n = 0; const t0 = performance.now(); const f = () => { n++; window.scrollBy(0, 12); if (performance.now() - t0 < 1000) requestAnimationFrame(f); else res(n * 1000 / (performance.now() - t0)); }; requestAnimationFrame(f); })""")
    assert fps >= 20, fps      # headless and a loaded machine run slower than a phone; a real stutter shows well under this
    c.close()


def test_the_refresh_card_has_one_loading_sign_and_the_pulse_stays_in_the_design_system(page):
    d = page.locator("#rfprog .thinking i"); assert d.count() == 0 and page.locator("#rfprog .spark").count() == 1, "one loading sign only (26 Dec 2026): the spinner, no dots"
    css = page.evaluate("[...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch (e) { return []; } }).some(r => r.selectorText && r.selectorText.includes('.thinking i'))")
    assert not css, "28 Dec 2026: the dots are gone for good, so no CSS rule for them is kept"
