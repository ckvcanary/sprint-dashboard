"""28 Dec 2026, QA8 visual findings. The sweep (real data, DASH_REAL=1) walks every page at the common laptop widths 1100 to 1440
in steps of 20 px and fails when an element's box runs past its card's right edge or two text boxes overlap. The other tests guard
the individual fixes (chips, Capacity table, Leave fields, Backlog row height, page head, text size, How it works, leave panel)."""
import os, re, pathlib, shutil, subprocess, sys, tempfile
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver
from conftest import ROOT
from test_ui_roles_25dec import go, ropen, TABS

pytestmark = pytest.mark.guard
real = pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data sweep: set DASH_REAL=1")
WIDTHS = list(range(1100, 1441, 20))

JS_SWEEP = """() => { const out = [];
  const vis = e => e.getBoundingClientRect().width > 0 && !e.closest('[hidden]') && !e.closest('svg,#gtip,.toasts,#toasts,.tipbox,.popover,dialog,[role=dialog]');
  const sec = document.querySelector('section[id^=v-]:not([hidden])'); if (!sec) return out;
  const cardOf = e => e.parentElement && e.parentElement.closest('.panel,.card,.tile,.fit,.mp,.capr');
  /* (a) a box that runs past the right edge of its card (scroll containers excepted: they clip on purpose) */
  sec.querySelectorAll('*').forEach(e => { if (!vis(e)) return; const pos = getComputedStyle(e).position; if (pos === 'absolute' || pos === 'fixed') return;
    if (e.closest('.xscroll,.tmwrap,.scroller,[data-scroll]')) return;
    const c = cardOf(e); if (!c || c === e) return; const cs = getComputedStyle(c); if (['auto', 'scroll'].includes(cs.overflowX)) return;
    let p = e.parentElement, scr = false; while (p && p !== c) { if (['auto', 'scroll', 'hidden', 'clip'].includes(getComputedStyle(p).overflowX)) { scr = true; break; } p = p.parentElement; } if (scr) return;
    const r = e.getBoundingClientRect(), cr = c.getBoundingClientRect(); if (r.height === 0) return;
    if (r.right - cr.right > 1.5) out.push('past card: ' + (e.id || e.className || e.tagName).toString().slice(0, 30) + ' in ' + (c.id || c.className).toString().slice(0, 24) + ' by ' + Math.round(r.right - cr.right) + 'px'); });
  /* (c) a box that is wider than its own width: its content is cut off or has to be scrolled sideways */
  sec.querySelectorAll('*').forEach(e => { if (!vis(e) || e.closest('.tmwrap,.xscroll,.cal,#lvteam,.dscroll')) return; const cs = getComputedStyle(e);
    if (['hidden', 'clip', 'auto', 'scroll'].includes(cs.overflowX) && e.scrollWidth - e.clientWidth > 1.5 && e.clientWidth > 40 && cs.textOverflow !== 'ellipsis') out.push('content wider than its box: ' + (e.id || e.className || e.tagName).toString().slice(0, 30) + ' by ' + (e.scrollWidth - e.clientWidth) + 'px'); });
  /* (d) a chip or pill that pokes out of its table cell */
  sec.querySelectorAll('td .cvc,td .bst,td .chip').forEach(e => { if (!vis(e)) return; const td = e.closest('td'), r = e.getBoundingClientRect(), t = td.getBoundingClientRect(); if (r.width && (r.right - t.right > 0.5 || t.left - r.left > 0.5)) out.push('chip outside its cell: "' + e.textContent.trim().slice(0, 18) + '" by ' + Math.round(Math.max(r.right - t.right, t.left - r.left)) + 'px'); });
  /* (b) two text boxes that overlap */
  const boxes = []; const w = document.createTreeWalker(sec, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim()) continue; const pe = n.parentElement; if (!pe || !vis(pe) || pe.closest('select,option,script,style,[aria-hidden=true],.sr')) continue;
    let hid = false, clipR = null, hidR = null; for (let a = pe; a && a !== sec; a = a.parentElement) { const cs = getComputedStyle(a); if (cs.visibility === 'hidden' || +cs.opacity === 0 || cs.display === 'none') { hid = true; break; }
      if (['hidden', 'clip'].includes(cs.overflowX) && !hidR) hidR = a.getBoundingClientRect();
      if (['hidden', 'clip', 'auto', 'scroll'].includes(cs.overflowX) ) { const ar = a.getBoundingClientRect(); clipR = clipR ? { left: Math.max(clipR.left, ar.left), right: Math.min(clipR.right, ar.right), top: Math.max(clipR.top, ar.top), bottom: Math.min(clipR.bottom, ar.bottom) } : ar; } } if (hid) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    if (hidR && getComputedStyle(pe).textOverflow !== 'ellipsis') [...rg.getClientRects()].forEach(r => { if (r.width > 2 && r.right - hidR.right > 1.5 && r.left < hidR.right) out.push('text clipped: "' + n.textContent.trim().slice(0, 20) + '" by ' + Math.round(r.right - hidR.right) + 'px'); });
    [...rg.getClientRects()].forEach(r => { if (r.width > 2 && r.height > 4 && (!clipR || (r.left >= clipR.left - 1 && r.right <= clipR.right + 1 && r.top >= clipR.top - 1 && r.bottom <= clipR.bottom + 1))) boxes.push({ r, pe, t: n.textContent.trim().slice(0, 20) }); }); }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i], b = boxes[j]; if (a.pe === b.pe) continue;
    const ox = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), oy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (ox > 2 && oy > 0.4 * Math.min(a.r.height, b.r.height) && oy > 3) out.push('text overlap: "' + a.t + '" / "' + b.t + '" ' + Math.round(ox) + 'x' + Math.round(oy)); }
  return [...new Set(out)].slice(0, 12); }"""


@pytest.fixture(scope="module")
def rsite():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); pristine = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pristine)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, pristine); m.reset(); yield m; m.srv.shutdown()


def sweep(browser, site, scheme):
    c, pg = ropen(browser, site, 1440, scheme); bad = []
    for w in WIDTHS:
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(150)
        for t in TABS:
            go(pg, t)
            views = ["overall", "person"] if t in ("bd", "tlog") else [None]
            for v in views:
                if v and pg.query_selector(f'[data-bdview="{v}"]') and t == "bd": pg.click(f'[data-bdview="{v}"]'); pg.wait_for_timeout(120)
                bad += [f"{w}px {t}{'/' + v if v else ''}: {x}" for x in pg.evaluate(JS_SWEEP)]
    c.close()
    seen = {}      # one line per problem with the widths it shows at
    for b in bad:
        w, rest = b.split("px ", 1); key = re.sub(r" by \d+px| \d+x\d+$", "", rest); seen.setdefault(key, []).append(w)
    return [f"{k}  [{v[0]}..{v[-1]}px, {len(v)} widths]" for k, v in seen.items()]


@real
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_box_past_its_card_and_no_text_overlap_at_laptop_widths(browser, rsite, scheme):
    bad = sweep(browser, rsite, scheme)
    assert not bad, "\n".join(bad[:40])


# ---------------------------------------------------------------- the single fixes, on the fixture data (no real data needed)
from test_alignment import open_all


def tab_at(ctx_factory, mock, tab, width, scheme="light"):
    pg = open_all(ctx_factory, mock, width, scheme); go(pg, tab); pg.wait_for_timeout(150); return pg


@pytest.mark.parametrize("width", [1136, 1180, 1280, 1440])
@pytest.mark.parametrize("tab", ["docs", "pts", "tlog"])
def test_chips_stay_inside_their_cells_and_the_table_inside_its_card(ctx_factory, mock, tab, width):
    pg = tab_at(ctx_factory, mock, tab, width)
    bad = pg.evaluate("""() => { const out = []; document.querySelectorAll('#v-%s .cvt td .cvc, #v-%s .cvt td .bst').forEach(e => { const t = e.closest('td').getBoundingClientRect(), r = e.getBoundingClientRect(); if (r.right - t.right > 0.5 || t.left - r.left > 0.5) out.push(e.textContent); });
      document.querySelectorAll('#v-%s .cvwrap').forEach(w => { if (w.scrollWidth - w.clientWidth > 1.5) out.push('wrap scrolls ' + (w.scrollWidth - w.clientWidth)); }); return out; }""" % (tab, tab, tab))
    assert not bad, bad[:5]


@pytest.mark.parametrize("width", [1136, 1160, 1195, 1280])
def test_capacity_table_fits_its_card(ctx_factory, mock, width):
    pg = tab_at(ctx_factory, mock, "cap", width)
    over = pg.evaluate("() => { const t = document.querySelector('#v-cap table.capx'), c = t.closest('.panel'); return Math.round(t.getBoundingClientRect().right - c.getBoundingClientRect().right); }")
    assert over <= 0, over


def test_leave_dates_have_one_path_the_calendar_and_no_native_picker_icon(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "leave", 1280)
    d = pg.evaluate("() => { let r = ''; for (const ss of document.styleSheets) { let rs = []; try { rs = ss.cssRules; } catch (e) { continue; } for (const x of rs) if (x.selectorText && /#v-leave.*calendar-picker-indicator/.test(x.selectorText)) r = x.style.display; } return r; }")      # the pseudo element has no reliable computed style, so the rule itself is read
    assert d == "none", d
    assert pg.evaluate("() => document.querySelectorAll('#lvfrom, #lvto').length") == 2      # the fields stay (typeable) and the calendar clicks fill them
    r = pg.evaluate("() => { const t = document.querySelector('.dtv[data-for=lvfrom]'), i = document.querySelector('#lvfrom'); return [Math.round(getComputedStyle(t).right.replace('px', ''))]; }")
    assert r[0] <= 14, r      # no room kept for the removed icon


@pytest.mark.parametrize("width", [1150, 1280])
@pytest.mark.parametrize("tab", ["cap", "tlog", "docs", "pts", "bd"])
def test_download_excel_stays_in_the_title_row(ctx_factory, mock, tab, width):
    pg = tab_at(ctx_factory, mock, tab, width); pg.wait_for_timeout(250)
    r = pg.evaluate("""() => { const b = document.querySelector('.xlbtn'), sec = b.closest('section'), h = sec.querySelector('h2.pgtitle'), hr = h.getBoundingClientRect(), br = b.getBoundingClientRect();
      return { inHead: sec.classList.contains('xlhead'), dy: Math.abs((br.top + br.bottom) / 2 - (hr.top + hr.bottom) / 2), right: Math.round(sec.getBoundingClientRect().right - br.right) }; }""")
    assert r["inHead"] and r["right"] <= 2 and (r["dy"] <= 4 or width < 1180), r      # 28 Dec QA10: below 1180 px the button keeps the top slot (same y on every page)


def test_backlog_title_wraps_in_full_with_no_clamp_and_the_full_title_on_hover_and_in_the_details(ctx_factory, mock):
    pg = tab_at(ctx_factory, mock, "backlog", 1280)
    r = pg.evaluate("""() => { const b = document.querySelector('#v-backlog tr.bkrow .bkopen'); const sp = b.querySelector('span'); const cs = getComputedStyle(sp);
      return { clamp: cs.webkitLineClamp, title: b.title, text: sp.textContent.trim(), lh: parseFloat(cs.lineHeight), h: sp.getBoundingClientRect().height }; }""")
    assert r["clamp"] in ("none", "") and r["title"] == r["text"], r      # QA9 (28 Dec 2026, owner rule): no truncation, the title wraps in full
    pg.evaluate("document.querySelector('#v-backlog tr.bkrow').click()"); pg.wait_for_timeout(200)
    det = pg.evaluate("() => [...document.querySelectorAll('#v-backlog tr.bkmeta dt')].map(e => e.textContent)")
    assert "User story" in det, det


@pytest.mark.parametrize("width", [1280, 1440])
def test_backlog_story_column_keeps_its_width(ctx_factory, mock, width):
    pg = tab_at(ctx_factory, mock, "backlog", width)
    w = pg.evaluate("() => Math.round(document.querySelector('#v-backlog .bkt2 th:nth-child(2)').getBoundingClientRect().width)")
    assert w >= (235 if width == 1280 else 250), w      # QA9: the Reported column is back, so 1280 keeps 235


@pytest.mark.parametrize("width", [768, 1100, 1280])
def test_no_table_heading_or_day_cell_text_is_under_11px(ctx_factory, mock, width):
    for tab, sel in (("backlog", "#v-backlog .bkt2 th"), ("tlog", "#v-tlog .dgc"), ("tlog", "#v-tlog .dgh small")):
        pg = tab_at(ctx_factory, mock, tab, width)
        small = pg.evaluate("s => [...document.querySelectorAll(s)].filter(e => e.getBoundingClientRect().width > 0 && parseFloat(getComputedStyle(e).fontSize) < 10.99).length", sel)
        assert small == 0, (tab, sel, small)


def test_how_it_works_reveal_is_idempotent_after_a_fast_jump(ctx_factory, mock):
    pg = open_all(ctx_factory, mock, 1280); go(pg, "how"); pg.wait_for_timeout(100)
    pg.evaluate("() => { const m = document.scrollingElement; m.scrollTo(0, 99999); document.querySelectorAll('#v-how, .main, main').forEach(e => { try { e.scrollTop = 99999; } catch (x) {} }); }")
    pg.evaluate("() => window.scrollTo(0, 0)"); pg.wait_for_timeout(120)      # back to the top well inside the 1 s fallback
    faint = pg.evaluate("() => [...document.querySelectorAll('#v-how .reveal')].filter(e => !e.classList.contains('in') && e.getBoundingClientRect().top < innerHeight + 120).length")
    assert faint == 0, faint
    n = pg.evaluate("() => [...document.querySelectorAll('#v-how .reveal.in')].length"); pg.evaluate("() => window.scrollTo(0, 0)")
    assert pg.evaluate("() => [...document.querySelectorAll('#v-how .reveal.in')].length") >= n      # once revealed, stays revealed


def test_capacity_math_lists_every_leave_day_after_the_sprint_end(ctx_factory, mock):
    pg = open_all(ctx_factory, mock, 1280)
    r = pg.evaluate("""() => { const b = BD[selOne], wd = workDays(b.win), last = wd[wd.length - 1], nm = Object.keys(b.people || {})[0] || 'Nikita';
      const add = d => dStr(dUTC(last) + d * 864e5); const days = [add(3), add(4), add(5)]; days.forEach(d => LEAVE_FLAT.push({ name: nm, date: d, hours: 8 }));
      const lv = mdLeave(nm, selOne); return { want: days, got: lv.skipped.map(x => x.d) }; }""")
    assert all(d in r["got"] for d in r["want"]), r
