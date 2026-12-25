"""Light and dark theme: every piece of text on every page, with its open panels, meets WCAG contrast (4.5:1, 3:1 for large text) against the real background behind it,
and every form field's outline stands out 3:1 from the card or page behind it (WCAG 1.4.11)."""
import pytest
import contrast_scan as cs

pytestmark = pytest.mark.guard


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("tab", cs.TABS)
def test_text_and_controls_have_enough_contrast(ctx_factory, mock, tab, theme):
    pg = ctx_factory(width=1440, scheme=theme); pg.add_init_script(f"localStorage.setItem('sd_theme','{theme}')")
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.route("**/data/**", lambda r: r.abort())
    bad = cs.scan_page(pg, tab)
    assert not bad, [(b["sel"], b["text"], b["ratio"], b["fg"], b["bg"]) for b in bad[:6]]
    ui = cs.scan_ui(pg, tab)
    assert not ui, ui[:6]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_dark_theme_is_neutral_and_level_colours_are_one_set(ctx_factory, mock, theme):
    pg = ctx_factory(width=1440, scheme=theme); pg.add_init_script(f"localStorage.setItem('sd_theme','{theme}')")
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    bg = pg.evaluate("getComputedStyle(document.body).backgroundImage")
    if theme == "dark":  # Chetan, 25 Dec 2026: neutral near-black page, no blue tint or gradient
        assert "gradient" not in bg, bg
        page = pg.evaluate("getComputedStyle(document.body).backgroundColor")
        r, g, b = [int(x) for x in page[page.index("(")+1:page.index(")")].split(",")[:3]]
        assert max(r, g, b) - min(r, g, b) <= 4 and max(r, g, b) <= 24, page
    v = pg.evaluate("['--epicInk','--storyInk','--taskInk'].map(k => getComputedStyle(document.documentElement).getPropertyValue(k).trim())")
    assert len(set(v)) == 3 and all(v), v
