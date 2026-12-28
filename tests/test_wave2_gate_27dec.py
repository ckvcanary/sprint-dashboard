"""27 Dec wave 2 coherence: 100 people on leave on one day (cell keeps its size, 3 names then +N, popover scrolls inside the screen),
and the Backlog row gradient is ONE continuous paint per row (no seam at a column edge)."""
import pytest
from test_people_leave import leave_page
from test_qa1_visual_26dec import site, go           # noqa: F401

pytestmark = pytest.mark.guard
DAY = "2026-12-16"


def hundred():
    return {"_all": [{"name": f"Person{i:03d}", "date": DAY, "hours": 8} for i in range(100)] + [{"name": "Sumit", "date": "2026-12-17", "hours": 8}]}


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_100_people_on_leave_one_day_keeps_the_cell_fixed_and_the_popover_inside_the_screen(ctx_factory, mock, width, scheme):
    pg = leave_page(ctx_factory, mock, saved={"_all": []}, who=None, width=width); pg.emulate_media(color_scheme=scheme)
    pg.evaluate("src => { for (let i = 0; i < 100; i++) LV_PEOPLE.push('Person' + String(i).padStart(3, '0')); setLeave(src); }", hundred())      # the page only accepts the team's names, so the 100 are added to the team list first
    pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pg.wait_for_timeout(300); pg.locator("#lvteam").scroll_into_view_if_needed()
    r = pg.evaluate("""d => { const c = document.querySelector(`#lvteam .tmcell[data-d="${d}"]`), o = document.querySelector('#lvteam .tmcell[data-d="2026-12-17"]'), b = c.getBoundingClientRect(), ob = o.getBoundingClientRect(),
      names = [...c.querySelectorAll('.tmchip:not(.more):not(.count)')].length, more = (c.querySelector('.tmchip.more') || {}).textContent || '', count = (c.querySelector('.tmchip.count') || {}).textContent || '';
      return { h: b.height, oh: ob.height, w: b.width, ow: ob.width, names, more, count, clip: c.scrollHeight > c.clientHeight + .5 || c.scrollWidth > c.clientWidth + .5, page: document.documentElement.scrollWidth > innerWidth }; }""", DAY)
    assert abs(r["h"] - r["oh"]) < .6 and abs(r["w"] - r["ow"]) < .6 and not r["clip"] and not r["page"], r
    assert r["names"] == 0 and r["count"] == "100", r      # 28 Dec (Chetan): a day cell never holds names; from 6 people on it shows one count chip at every width, the popover names them
    pg.evaluate("d => document.querySelector(`#lvteam .tmcell[data-d=\"${d}\"]`).click()", DAY); pg.wait_for_selector("#lvtip")
    t = pg.evaluate("() => { const e = document.getElementById('lvtip'), b = e.getBoundingClientRect(); return { top: b.top, bottom: b.bottom, left: b.left, right: b.right, vh: innerHeight, vw: innerWidth, sh: e.scrollHeight, ch: e.clientHeight, ov: getComputedStyle(e).overflowY, rows: e.querySelectorAll('div').length }; }")
    assert t["rows"] == 100 and t["top"] >= 0 and t["bottom"] <= t["vh"] + 1 and t["left"] >= 0 and t["right"] <= t["vw"] and t["ov"] == "auto" and t["sh"] > t["ch"], t
    pg.evaluate("document.getElementById('lvtip').scrollTop = 99999"); assert pg.evaluate("document.getElementById('lvtip').scrollTop") > 0


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1024])
def test_backlog_row_gradient_has_no_seam_at_a_column_edge(site, width, scheme):
    pg = site(width, scheme); go(pg, "backlog")
    r = pg.evaluate("""() => { const out = [];
      for (const tr of document.querySelectorAll('#v-backlog tr.bkrow, #v-backlog tr.bktask')) { if (!tr.offsetParent) continue;
        const rowBg = getComputedStyle(tr).backgroundImage; const cellBgs = [...tr.cells].map(td => getComputedStyle(td).backgroundImage + '|' + getComputedStyle(td).backgroundColor);
        out.push({ rowGradient: rowBg.includes('linear-gradient'), cellsPaint: cellBgs.some(x => !x.startsWith('none|rgba(0, 0, 0, 0)')) }); }
      return out; }""")
    assert r and all(x["rowGradient"] and not x["cellsPaint"] for x in r), r[:3]


# ---- Scrum rows on a phone (27 Dec, owner screenshot 159): a row's text never runs into its Details button, the page never gets wider than the screen ----
import os
ROW_CHECK = """() => { const P = [], vw = innerWidth, I = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  if (document.documentElement.scrollWidth > vw + 1) P.push('page wider than the screen: ' + document.documentElement.scrollWidth);
  for (const s of document.querySelectorAll('#v-people .pe > summary, #v-people .ps > summary')) { if (!s.offsetParent) continue; const d = s.querySelector('.pdet'); if (!d) continue; const db = d.getBoundingClientRect();
    for (const t of s.querySelectorAll('.tt, .pm, .kb, .pst')) { const tb = t.getBoundingClientRect(); if (tb.width && I(tb, db)) P.push(t.className + ' overlaps Details in ' + s.innerText.slice(0, 30).replace(/\\n/g, ' ')); }
    if (db.right > vw - 4 || db.left < 0) P.push('Details outside the screen'); const cs = getComputedStyle(d); if (cs.textAlign !== 'center' && cs.display !== 'flex' && cs.display !== 'inline-flex' && cs.display !== 'block') P.push('Details label not centred'); }
  for (const e of document.querySelectorAll('#v-people .pe > summary *, #v-people .ps > summary *')) { const b = e.getBoundingClientRect(); if (b.width && b.right > vw + 1) P.push('runs off the screen: ' + e.className); }
  return [...new Set(P)].slice(0, 6); }"""


@pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data check: DASH_REAL=1")
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("width", [320, 360, 390, 430])
def test_scrum_rows_on_a_phone_never_overlap_their_details_button_with_real_data(browser, width, theme):
    from test_predeploy_realdata import site as _s, open_page
    import mockserver, pathlib, tempfile, shutil
    root = pathlib.Path(__file__).resolve().parent.parent; s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(root / "data", pr)
    (s / "index.html").write_text((root / "index.html").read_text()); m = mockserver.Mock(s, pr); m.reset()
    try:
        c, pg, errs = open_page(browser, m, width, theme, True); bad = []
        pg.evaluate("() => { selOne = 'S26'; tab = 'people'; show(); }"); pg.wait_for_timeout(300)
        for who in pg.evaluate("[...document.querySelectorAll('#pplwho option')].map(o => o.value)"):
            pg.select_option("#pplwho", who); pg.wait_for_timeout(120)
            for b in pg.locator("#v-people button", has_text="Expand all").all(): b.click()
            pg.wait_for_timeout(150); bad += [f"{who}: {x}" for x in pg.evaluate(ROW_CHECK)]
        c.close(); assert bad == [], bad
    finally: m.srv.shutdown()
