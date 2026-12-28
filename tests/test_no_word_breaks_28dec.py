"""28 Dec 2026 (Chetan): no word is ever broken in the middle, on any page, state, theme or width.
Walks every visible text node of the page on a copy of the REAL data/ files, takes the client rects of each word and fails when
one word sits on two lines at a place that is not an underscore, dot, hyphen or slash, or when a text box is narrower than three characters.
Run:  DASH_REAL=1 DASH_PASSWORD=x python3 -m pytest tests/test_no_word_breaks_28dec.py -q"""
import os, sys, pathlib
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A
from test_ui_roles_25dec import rsite, ropen, go, TABS      # noqa: F401

pytestmark = pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data sweep: set DASH_REAL=1")
WIDTHS = [1440, 1366, 1280, 1180, 1150, 1100, 1024, 900, 768, 600, 390, 360, 320]
JS = "() => {" + A.JS["word_break"] + "}"

EXPAND = """() => {
  const q = s => document.querySelectorAll(s);
  const b = [...q('button')].find(x => /^expand all$/i.test((x.innerText || '').trim()) && x.offsetParent); if (b) b.click();
  q('#v-people details, #v-backlog details, #v-cap details, #v-how details, #v-bd details, #v-docs details, #v-pts details, #v-tlog details').forEach(d => d.open = true);
  q('#v-backlog tr.pcc, #v-backlog .bkcard, #v-cap tbody tr, #v-bd table tbody tr').forEach(r => { try { r.classList.add('open'); } catch (e) {} });
}"""


def sweep(pg, tab):
    go(pg, tab); pg.wait_for_timeout(250)
    out = [("default", pg.evaluate(JS))]
    pg.evaluate(EXPAND); pg.wait_for_timeout(250)
    out.append(("expanded", pg.evaluate(JS)))
    if tab in ("cap", "bd"):          # a click on a table row opens the math panel
        pg.evaluate("(document.querySelector('#v-%s tbody tr')||{click(){}}).click()" % tab); pg.wait_for_timeout(250)
        pg.evaluate("document.querySelectorAll('#v-cap details, #v-bd details').forEach(d => d.open = true)")
        out.append(("math", pg.evaluate(JS)))
    # the ticket panel
    if pg.evaluate("(() => { const e = document.querySelector('#v-%s [data-pk], #v-%s [data-k]'); if (!e) return false; e.click(); return true; })()" % (tab, tab)):
        pg.wait_for_timeout(300); out.append(("ticket panel", pg.evaluate(JS)))
        pg.evaluate("closeD(true)"); pg.wait_for_timeout(150)
    return out


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", WIDTHS)
def test_no_word_is_broken_mid_word(browser, rsite, width, scheme):
    c, pg = ropen(browser, rsite, width, scheme); bad = []; n = 0
    try:
        for t in TABS:
            for state, r in sweep(pg, t):
                n += r["n"]; bad += [f"{t}/{state}: {x}" for x in r["bad"]]
    finally: c.close()
    assert n > 2000, f"the sweep examined only {n} words"
    assert not bad, f"{width}px {scheme}:\n" + "\n".join(bad[:25])


@pytest.mark.parametrize("width", [1440, 1366, 1280, 1180, 1150, 1100, 1024])
def test_scrum_task_title_never_shrinks_to_a_sliver(browser, rsite, width):
    """P0 of 28 Dec: with Expand all the task title column was 9 px wide at 1150 px. From 1280 px it is at least 200 px; below that the row is stacked and the title has the whole row."""
    c, pg = ropen(browser, rsite, width, "light")
    try:
        go(pg, "people"); pg.evaluate(EXPAND); pg.wait_for_timeout(300)
        r = pg.evaluate("""() => { const t = [...document.querySelectorAll('#v-people .ptr:not(.hd) .t')].filter(e => e.offsetParent), rows = [...document.querySelectorAll('#v-people .ptr:not(.hd)')].filter(e => e.offsetParent);
          return { n: t.length, w: Math.min(...t.map(e => e.getBoundingClientRect().width)), h: Math.max(...rows.map(e => e.getBoundingClientRect().height)) }; }""")
    finally: c.close()
    assert r["n"] > 20, r
    assert r["w"] >= 200, f"{width}px: the narrowest task title is {r['w']:.0f} px wide"
    assert r["h"] < 300, f"{width}px: a task row is {r['h']:.0f} px tall"
