"""Light theme: every piece of text on every page, with its open panels, meets WCAG contrast (4.5:1, 3:1 for large text) against the real background behind it."""
import pytest
import contrast_scan as cs

pytestmark = pytest.mark.guard


@pytest.mark.parametrize("tab", cs.TABS)
def test_light_theme_text_has_enough_contrast(ctx_factory, mock, tab):
    pg = ctx_factory(width=1440, scheme="light"); pg.add_init_script("localStorage.setItem('sd_theme','light')")
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.route("**/data/**", lambda r: r.abort())
    bad = cs.scan_page(pg, tab)
    assert not bad, [(b["sel"], b["text"], b["ratio"], b["fg"], b["bg"]) for b in bad[:6]]
