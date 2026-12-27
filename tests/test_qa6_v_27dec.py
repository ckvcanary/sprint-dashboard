"""27 Dec 2026 (Chetan): How it works gets a calm ring of light behind the headline and JB, a mascot who tells the story in one short first-person line per step.
Truth rule: JB is a mascot only (no chat, no capability); every line is true today; copy is short."""
import re
import pytest

pytestmark = pytest.mark.guard

from conftest import ROOT

SRC = (ROOT / "template.html").read_text()
BANNED = re.compile(r"\b(chat|ask me|ask jb|assistant|ai\b|gemini|groq|google login|cloudflare|answer your questions|talk to me)\b", re.I)


def open_how(pg):
    pg.evaluate("tab = 'how'; show()"); pg.wait_for_selector(".cxhero"); pg.evaluate("document.querySelectorAll('#v-how .reveal').forEach(e => e.classList.add('in'))"); pg.wait_for_timeout(150)


def test_the_ring_is_css_only_and_animated(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.locator(".cxhero .cxring i").count() == 1 and pg.locator(".cxhero .cxcore").count() == 1
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxring i')).animationName") == "cxr"
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxring i')).animationDuration") in ("24s",)
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxcore'), '::before').animationDuration") == "12s"
    seg = SRC[SRC.index(".cxhero{--rg-a"):SRC.index(".cxtag,.cxcap")]
    assert "conic-gradient" in seg and "url(" not in seg and "http" not in seg, "no external asset"
    for prop in re.findall(r"@keyframes (cxb|cxr)\{([^@]*?\})\}", seg):
        assert not re.search(r"\b(top|left|width|height|margin)\s*:", prop[1]), "transform and opacity only"


def test_the_ring_is_static_under_reduced_motion(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    pg.emulate_media(reduced_motion="reduce")
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxring i')).animationName") == "none"
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxcore'), '::before').animationName") == "none"


def test_the_ring_rests_when_the_tab_is_hidden_or_the_hero_is_off_screen(ctx_factory, mock):
    pg = ctx_factory(height=700); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.evaluate("document.querySelector('.cxhero').classList.contains('off')") is False
    pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(300)
    assert pg.evaluate("document.querySelector('.cxhero').classList.contains('off')") is True
    assert pg.evaluate("getComputedStyle(document.querySelector('.cxring i')).animationPlayState") == "paused"


def test_jb_is_drawn_in_the_hero_and_in_every_step_with_its_own_pose(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.locator(".cxwho svg.jb").count() == 1 and pg.locator(".cxp .cxhd svg.jb").count() == 7
    shapes = pg.evaluate("[...document.querySelectorAll('.cxhd svg.jb')].map(s => s.innerHTML)")
    assert len(set(shapes)) == 7, "each step has a different pose"
    assert pg.evaluate("[...document.querySelectorAll('svg.jb')].every(s => s.getAttribute('aria-hidden') === 'true')")


def test_one_short_line_per_step_and_the_story_stays_true(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    lines = pg.locator(".cxp .cxsay").all_inner_texts(); assert len(lines) == 7
    for t in lines + pg.locator(".cxwho .cxsay").all_inner_texts():
        assert len(t) <= 62 and t.count(". ") <= 1 and not BANNED.search(t), t
        assert re.match(r"^(I|Wrong|That|If)\b", t), "first person"
    assert pg.locator(".cxp .cxsay").count() == pg.locator(".cxp .cxhd").count(), "one line per step"
    assert not BANNED.search(pg.locator(".hw").inner_text())


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("w", [390, 768, 1024, 1440])
def test_no_overflow_and_the_grid_holds_at_four_widths_in_both_themes(ctx_factory, mock, w, scheme):
    pg = ctx_factory(width=w, height=900, scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert pg.evaluate("(() => { const p = document.querySelector('.cxpaper').getBoundingClientRect(); return [...document.querySelectorAll('.cxhero, .cxhd, .cxcore, .cxwho, .cxsay')].every(e => { const r = e.getBoundingClientRect(); return r.left >= p.left - 1 && r.right <= p.right + 1; }); })()")
    # the headline sits inside the ring's box, the character and its line sit on one row (wide) or one column (phone)
    inside = pg.evaluate("(() => { const c = document.querySelector('.cxcore').getBoundingClientRect(), h = document.querySelector('.cxbig').getBoundingClientRect(); return h.left >= c.left && h.right <= c.right && h.top >= c.top && h.bottom <= c.bottom; })()"); assert inside
    edges = pg.evaluate("(() => { const L = e => Math.round(e.getBoundingClientRect().left); const p = document.querySelector('.cxp .cxhd'); return [L(p.querySelector('.cxm')), L(p.querySelector('.cxt')), L(p.querySelector('.cxjb')), L(p.parentElement.querySelector('.hxm, .startsec, .acc'))]; })()")
    assert len(set(edges)) == 1, ("headings, character and diagram share one left edge", edges)
    bub = pg.evaluate("[document.querySelector('.cxwho .cxsay'), document.querySelector('.cxp .cxsay')].map(e => [getComputedStyle(e).maxWidth, getComputedStyle(e).flexShrink, getComputedStyle(e).display])"); assert bub[0] == bub[1], bub
    if w <= 720:
        small = pg.evaluate("[...document.querySelectorAll('.cxpaper *')].filter(e => e.children.length === 0 && e.textContent.trim() && parseFloat(getComputedStyle(e).fontSize) < 11).length"); assert small == 0


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_text_over_the_ring_keeps_aa_contrast(ctx_factory, mock, scheme):
    pg = ctx_factory(scheme=scheme); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    from test_how_deepmind_26dec import ratio
    bg = pg.evaluate("getComputedStyle(document.querySelector('.cxpaper')).backgroundColor")
    for sel in (".cxbig", ".cxbig em"):
        assert ratio(pg.evaluate(f"getComputedStyle(document.querySelector('{sel}')).color"), bg) >= 4.5, (sel, scheme)
    sb = pg.evaluate("getComputedStyle(document.querySelector('.cxsay')).backgroundColor"); st = pg.evaluate("getComputedStyle(document.querySelector('.cxsay')).color")
    assert ratio(st, sb if sb.startswith("rgb(") else bg) >= 4.5 if sb.startswith("rgb(") else True


def test_the_page_stays_under_the_size_guard_and_costs_little():
    assert len(SRC.encode()) < 760000
    seg = SRC[SRC.index("const JBP = {"):SRC.index("const cxp = ")]; assert len(seg) < 5200, "the character stays compact"


def test_there_is_no_pause_button_anywhere(ctx_factory, mock):
    assert "hxpause" not in SRC and ">Pause<" not in SRC
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); open_how(pg)
    assert pg.locator("#hxpause, .hxpause").count() == 0
    pad = pg.evaluate("(() => { const s = getComputedStyle(document.querySelector('#hxm')); return [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft]; })()"); assert len(set(pad)) == 1, pad
