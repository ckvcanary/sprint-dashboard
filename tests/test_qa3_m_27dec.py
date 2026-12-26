"""QA round 3, fixer M (27 Dec 2026): N3-03 separators never start a line, QA2-08 and QA2-22 legend swatches, N3-01 verdict pill, N3-07 caption never cut,
N3-02 phone Last refreshed label, QA2-18 and QA2-20 How it works hero in the app palette, and the retrospective verdict and page-fill fixes (R3-01 to R3-03)."""
import re
from pathlib import Path
import pytest

pytestmark = pytest.mark.guard
ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "template.html").read_text()
PDF = (ROOT / "scripts" / "retro_pdf.py").read_text()


def test_n3_03_a_separator_trails_its_item_and_only_on_one_line_strips():
    assert '.bchk .bch>span:not(:last-child)::after{content:"·"' in SRC and "min-width:1280px" in SRC[SRC.index('.bchk .bch>span:not(:last-child)::after') - 40:SRC.index('.bchk .bch>span:not(:last-child)::after')]
    assert ".bchk .bch>span+span::before" not in SRC


def test_qa2_08_the_strip_legend_has_a_visible_swatch_per_tile_kind_and_today_only_when_there_is_one():
    i = SRC.index('<div class="key stripkey"'); legend = SRC[i:SRC.index("</div>", i)]
    for word in ("Sprint Planning, no capacity", "Past day", "Coming day"): assert word in legend
    assert "sd.some(d => d === ad)" in legend and "Capacity day</span>" not in legend
    assert ".stripkey .sk{border-color:var(--lineStrong)" in SRC


def test_qa2_22_chart_legend_swatches_have_an_outline():
    assert ".bdleg i{background:color-mix(in srgb,var(--line) 70%,var(--lineStrong));border:1px solid var(--lineStrong);opacity:1" in SRC


def test_n3_01_the_verdict_pill_is_never_narrower_than_its_caption():
    assert ".fit td.vd .tag{min-width:140px;text-align:center}" in SRC


def test_n3_07_a_widget_caption_wraps_it_is_never_cut():
    assert ".dwc em{white-space:normal;overflow:visible;text-overflow:clip" in SRC


def test_n3_02_the_phone_refresh_card_keeps_its_label():
    assert "@media (max-width:720px){.hr .rfcard .fl{font-size:11px!important" in SRC


def test_qa2_20_the_how_it_works_hero_uses_the_app_palette_and_says_the_title_once():
    css = SRC[SRC.index(".cxpaper{--cx-ink"):SRC.index(".cxhero{position")]
    assert "#faf8f3" not in css and "#a85a00" not in css and "rgba(240,176,60" not in css and "#ffd27a" not in css
    assert "--cx-em:var(--blue)" in css and "--cx-paper:var(--soft)" in css
    assert '<span class="cxtag">' not in SRC
    assert "min-height:600px" not in SRC


def test_r3_01_a_successful_sprint_with_nothing_open_has_no_second_panel():
    assert 'if word == "SUCCESS" and not open_tasks and not why:' in PDF and "ver_html = re.sub" in PDF and ".whybox.v{{margin-top:0;flex:1}}" not in PDF


def test_r3_03_the_not_delivered_key_shows_only_when_something_is_not_delivered():
    assert "any_open_story" in PDF and "undel" in PDF


def test_n3_02_in_a_browser_the_phone_card_shows_its_label(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    fs = pg.evaluate("getComputedStyle(document.querySelector('.rfcard .fl')).fontSize"); assert fs == "11px"
    assert pg.evaluate("document.querySelector('.rfcard .fl').getBoundingClientRect().width") > 60


@pytest.mark.parametrize("w", [768, 1101, 1280, 1440])
def test_n3_07_no_widget_text_is_cut_at_any_width(ctx_factory, mock, w):
    pg = ctx_factory(width=w); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.evaluate("document.querySelector('.tab[data-tab=\"bd\"]').click()"); pg.wait_for_selector("#daywidgets")
    cut = pg.evaluate("[...document.querySelectorAll('#daywidgets .dwc em,#daywidgets .dwc b')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)")
    assert cut == []
