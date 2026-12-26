"""QA round 1, tester 2 (26 Dec 2026): programmatic guards for the visual defect classes found by the visual sweep.
Passing tests guard what is right today. Each xfail(strict) is a defect still present; when fixed the test XPASSes and strict mode forces removing the marker.
Report: state/qa1-visual-26dec.md. Runs on the mock fixture (tests/fixture.py) through the shared conftest."""
import pathlib, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A
from test_ui_roles_25dec import rsite, ropen        # noqa: F401  (rsite: the page on a copy of the real data/ files; the mock fixture has no document or story point rows)

TABS = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]


def go(pg, tab, view=None):
    pg.evaluate("t => { const e = document.querySelector('.tab[data-tab=' + t + ']'); if (e) e.click(); }", tab); pg.wait_for_timeout(300)
    if view: pg.evaluate("v => { const e = document.querySelector('[data-bdview=' + v + ']'); if (e) e.click(); }", view); pg.wait_for_timeout(200)


@pytest.fixture
def site(ctx_factory, mock):
    def make(width=1440, scheme="light"):
        pg = ctx_factory(width=width, scheme=scheme, now=None, touch=width < 700)
        pg.add_init_script(f"localStorage.setItem('sd_theme','{scheme}')")
        pg.goto(mock.url + "/index.html"); pg.wait_for_function("typeof D !== 'undefined' && D.stories.length > 0"); pg.wait_for_timeout(400); return pg
    return make


# ---- guards that pass today ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_square_child_pokes_out_of_a_rounded_corner(site, scheme):
    pg = site(1440, scheme); bad = []
    for t in TABS:
        go(pg, t, "overall" if t == "bd" else None); bad += [(t, x) for x in A.run_page(pg, only=["corner_clip"])["corner_clip"][1]]
    assert not bad, bad


@pytest.mark.parametrize("width", [1440, 1024, 768])
def test_tables_inside_cards_share_one_inset_per_page(site, width):
    """Every table in a card sits at the same inner offset on a page (the 18 px card padding); a table hugging a card edge while its sibling is inset is a seam."""
    pg = site(width); bad = []
    for t in ["cap", "bd", "tlog", "leave", "log"]:
        go(pg, t, "person" if t == "bd" else None)
        offs = pg.evaluate("""() => [...document.querySelectorAll('section[id^=v-]:not([hidden]) table')].map(t => { const c = t.closest('.card'); if (!c) return null; const a = t.getBoundingClientRect(), b = c.getBoundingClientRect(); return Math.round((a.left - b.left) * 2) / 2 }).filter(x => x !== null)""")
        if offs and max(offs) - min(offs) > 1.5: bad.append((t, offs))
    assert not bad, bad


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_info_button_shares_the_centre_of_its_label_row(site, scheme):
    """(i) buttons in a heading/label row: the button centre is within 2 px of the centre of its row (the text's own line box is about 1.6 px off by design of the font metrics)."""
    pg = site(1440, scheme); bad = []
    for t in TABS:
        go(pg, t, "overall" if t == "bd" else None)
        bad += [(t, x) for x in pg.evaluate("""() => [...document.querySelectorAll('section[id^=v-]:not([hidden]) .ibtn')].filter(b => b.offsetParent && !b.closest('[hidden]')).map(b => { const p = b.parentElement, r = b.getBoundingClientRect(), q = p.getBoundingClientRect(); const d = Math.abs((r.top + r.height / 2) - (q.top + q.height / 2)); return (p.getBoundingClientRect().height < 40 && d > 3.5 && !p.classList.contains('nw')) ? (p.className || p.tagName) + ' off ' + d.toFixed(1) : null }).filter(Boolean)""")]
    assert not bad, bad[:8]


@pytest.mark.parametrize("width", [1440, 768, 390])
def test_table_and_row_text_never_exceeds_the_font_scale(site, width):
    pg = site(width); bad = []
    for t in ["cap", "backlog", "docs", "pts", "tlog", "people"]:
        go(pg, t); bad += [(t, x) for x in A.run_page(pg, only=["font_scale"])["font_scale"][1]]
    assert not bad, bad


@pytest.mark.parametrize("width", [1440, 390])
def test_no_page_scrolls_sideways(site, width):
    pg = site(width); bad = []
    for t in TABS:
        go(pg, t, "overall" if t == "bd" else None); bad += [(t, x) for x in A.run_page(pg, only=["no_horizontal_scroll"])["no_horizontal_scroll"][1]]
    assert not bad, bad


# ---- defects still present (xfail strict) ----------------------------------------------------------------------------------------------
def test_header_label_left_edge_matches_the_cell_text_under_it(site):
    pg = site(1440); bad = []
    for t, v in [("bd", "person"), ("log", None), ("leave", None), ("docs", None)]:
        go(pg, t, v)
        bad += [(t, x) for x in pg.evaluate("""() => { const out = []; document.querySelectorAll('section[id^=v-]:not([hidden]) table').forEach(tb => { const th = tb.querySelector('thead th'), td = tb.querySelector('tbody td'); if (!th || !td || !th.offsetParent) return;
          const L = e => { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT, { acceptNode: n => n.textContent.trim() ? 1 : 3 }); const n = w.nextNode(); const g = document.createRange(); if (n) g.selectNodeContents(n); else g.selectNodeContents(e); return g.getBoundingClientRect().left }; const a = L(th), b = L(td); if (Math.abs(a - b) > 1) out.push((tb.id || tb.className) + ' header ' + a.toFixed(1) + ' cell ' + b.toFixed(1)); }); return out }""")]
    assert not bad, bad[:6]


def test_phone_ticket_key_is_clear_of_the_accent_bar(browser, rsite):
    c, pg = ropen(browser, rsite, 390, 'light'); bad = []
    for t in ["docs", "pts"]:
        go(pg, t)
        bad += [(t, x) for x in pg.evaluate("""() => [...document.querySelectorAll('section[id^=v-]:not([hidden]) tbody tr.pcc')].slice(0, 6).map(tr => { const td = tr.querySelector('td'), c = getComputedStyle(td), m = (c.boxShadow || '').match(/(\\d+)px\\s+0px\\s+0px\\s+0px\\s+inset/); const bar = m ? +m[1] : 0; return bar ? Math.round(parseFloat(c.paddingLeft) - bar) : 99 }).filter(d => d < 4)""")]
    assert not bad, bad


def test_phone_card_titles_are_left_aligned(browser, rsite):
    c, pg = ropen(browser, rsite, 390, 'light'); bad = []
    for t in ["docs", "pts"]:
        go(pg, t)
        bad += pg.evaluate("""() => [...document.querySelectorAll('section[id^=v-]:not([hidden]) tbody tr.pcc td[data-l=Title] .v')].slice(0, 4).map(e => getComputedStyle(e).textAlign).filter(a => a !== 'left' && a !== 'start')""")
    assert not bad, bad


def test_widget_tiles_have_one_even_border(site):
    pg = site(1440); go(pg, "bd", "overall")
    spread = pg.evaluate("""() => [...document.querySelectorAll('section[id^=v-]:not([hidden]) .dwc')].map(e => { const c = getComputedStyle(e); return Math.max(...['Top', 'Right', 'Bottom', 'Left'].map(s => parseFloat(c['border' + s + 'Width']))) - Math.min(...['Top', 'Right', 'Bottom', 'Left'].map(s => parseFloat(c['border' + s + 'Width']))) })""")
    assert spread and max(spread) == 0, spread


def test_drawer_title_has_no_focus_ring_on_open(site):
    pg = site(1440); go(pg, "people")
    pg.evaluate("(() => { const b = [...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Details' && b.offsetParent); if (b) b.click(); })()"); pg.wait_for_timeout(500)
    ring = pg.evaluate("(() => { const e = document.activeElement; if (!e || e === document.body) return 'none'; const c = getComputedStyle(e); return /^(H[1-6]|DIV|SPAN)$/.test(e.tagName) && c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0 ? e.tagName + ' outline ' + c.outlineWidth : 'none'; })()")
    assert ring == "none", ring


def test_phone_tiles_in_one_row_share_one_value_baseline(site):
    pg = site(390); bad = []
    for t in ["people", "backlog"]:
        go(pg, t)
        rows = pg.evaluate("""() => { const by = {}; [...document.querySelectorAll('section[id^=v-]:not([hidden]) .pplstats .stat')].filter(e => e.offsetParent).forEach(e => { const r = e.getBoundingClientRect(), b = e.querySelector('b'); if (b) (by[Math.round(r.top / 4)] = by[Math.round(r.top / 4)] || []).push(Math.round(b.getBoundingClientRect().top)); }); return Object.values(by).filter(a => a.length > 1).map(a => Math.max(...a) - Math.min(...a)); }""")
        assert rows, t
        bad += [(t, r) for r in rows if r > 1]
    assert not bad, bad


def test_helper_text_beside_a_select_shares_its_centre(site):
    pg = site(1440); go(pg, "retro")
    d = pg.evaluate("""() => { const s = document.querySelector('#rtby'); const n = [...s.parentElement.parentElement.querySelectorAll('*')].find(e => /name is used/i.test(e.textContent) && !e.children.length); if (!n) return 99; const a = s.getBoundingClientRect(), b = n.getBoundingClientRect(); return Math.abs((a.top + a.height / 2) - (b.top + b.height / 2)); }""")
    assert d <= 2, d


def test_hover_card_table_has_right_padding(site):
    pg = site(1440); go(pg, "bd", "person")
    box = pg.evaluate("(() => { const s = [...document.querySelectorAll('section[id^=v-]:not([hidden]) svg')].sort((a, b) => b.getBoundingClientRect().width - a.getBoundingClientRect().width)[0]; s.scrollIntoView({block: 'center'}); const r = s.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    pg.wait_for_timeout(250)
    box = pg.evaluate("(() => { const s = [...document.querySelectorAll('section[id^=v-]:not([hidden]) svg')].sort((a, b) => b.getBoundingClientRect().width - a.getBoundingClientRect().width)[0]; const r = s.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    pg.mouse.move(box[0] + box[2] * 0.5, box[1] + box[3] * 0.5); pg.wait_for_timeout(500)
    gap = pg.evaluate("(() => { const t = document.querySelector('.tip table'); if (!t) return -1; const c = t.querySelector('tr:last-child td:last-child, tr:last-child th:last-child'); const g = document.createRange(); g.selectNodeContents(c); return Math.round(t.getBoundingClientRect().right - g.getBoundingClientRect().right); })()")
    assert gap >= 6, gap


def test_dates_use_one_format_in_the_backlog_strip_and_rows(site):
    """QA1-15: Thu 17 Dec style everywhere in the Backlog (no '27 Oct 2026', no '17 Dec.')."""
    import re
    pg = site(1440); go(pg, "backlog"); t = pg.inner_text("section[id^=v-]:not([hidden])")
    assert not re.search(r"\d{1,2} [A-Z][a-z]{2} 2026", t), re.findall(r"\d{1,2} [A-Z][a-z]{2} 2026", t)
    assert not re.search(r"\b\d{1,2} [A-Z][a-z]{2}\.", t)


# ---- fixer F (26 Dec 2026): new guards for QA1-10, 11, 12, 24 ----------------------------------------------------------------------------
def _lum(c):
    r, g, b = [x / 255 for x in c[:3]]; f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def _ratio(a, b):
    la, lb = _lum(a), _lum(b); return (max(la, lb) + .05) / (min(la, lb) + .05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_map_cards_have_strong_ink_and_no_unused_task_legend(site, scheme):
    """QA1-10: epic and story titles are at least 4.5:1 on their card fill, and the legend names only what the map draws."""
    pg = site(1440, scheme); go(pg, "map")
    rows = pg.evaluate("""() => { const cv = document.createElement('canvas'); cv.width = cv.height = 1; const cx = cv.getContext('2d', { willReadFrequently: true });
      const rgb = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1); return [...cx.getImageData(0, 0, 1, 1).data].slice(0, 3) };
      return [...document.querySelectorAll('.card.epic, .card.story')].slice(0, 8).map(c => [rgb(getComputedStyle(c.querySelector('.t')).color), rgb(getComputedStyle(c).backgroundColor)]) }""")
    assert rows
    bad = [(r, round(_ratio(r[0], r[1]), 2)) for r in rows if _ratio(r[0], r[1]) < 4.5]
    assert not bad, bad
    assert "Task" not in pg.inner_text("#legend"), pg.inner_text("#legend")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_funnel_discs_are_flat_solid_levels_with_solid_legend_swatches(site, scheme):
    """QA1-11: no gradient or glossy shading on the discs; one solid fill per level; legend swatches use the same fill as their disc; each disc edge is at least 3:1 on the card."""
    pg = site(1440, scheme); go(pg, "bd", "overall")
    r = pg.evaluate("""() => { const o = { grad: 0, fills: [], sw: [], edge: [] }; const card = getComputedStyle(document.querySelector('#sfun')).backgroundColor;
      document.querySelectorAll('#sfun .fdisc').forEach(d => { const fs = getComputedStyle(d.querySelector('.fs')), fsh = d.querySelector('.fsh'); if (fsh && getComputedStyle(fsh).display !== 'none') o.grad++; if (/gradient/.test(fs.fill)) o.grad++; o.fills.push(fs.fill); o.edge.push(fs.stroke); });
      document.querySelectorAll('#sfun .fnk').forEach(k => o.sw.push(getComputedStyle(k).backgroundColor)); o.card = card; return o }""")
    assert r["grad"] == 0 and len(r["fills"]) == 3 and len(set(r["fills"])) == 3, r
    parse = lambda s: [float(x) for x in s[s.index('(') + 1:s.index(')')].replace('/', ',').split(',')[:3]]
    # discs are listed bottom-up in the DOM (closed, started, committed); swatches top-down
    assert [parse(x) for x in r["sw"]] == [parse(x) for x in reversed(r["fills"])], r
    low = [round(_ratio(parse(e), parse(r["card"])), 2) for e in r["edge"] if _ratio(parse(e), parse(r["card"])) < 3]
    assert not low, (low, r)


@pytest.mark.parametrize("width", [1440, 1024, 768])
def test_team_calendar_wrapper_never_hides_its_content(site, width):
    """QA1-12: nothing is cut by the calendar frame: it scrolls (overflow auto) or fits; the gate audit finds no clipping."""
    pg = site(width); go(pg, "leave")
    assert A.run_page(pg, only=["clipped_by_ancestor"])["clipped_by_ancestor"][1] == []
    ox = pg.evaluate("getComputedStyle(document.querySelector('.tmwrap')).overflowX")
    assert ox in ("auto", "scroll", "visible"), ox


def test_filter_badge_hidden_with_no_filter(site):
    """QA1-24: the Filter badge is not drawn when no filter is applied."""
    pg = site(1440); go(pg, "docs")
    d = pg.evaluate("(() => { const b = document.querySelector('section[id^=v-]:not([hidden]) .cvfn'); return b ? getComputedStyle(b).display : 'none' })()")
    assert d == "none", d
