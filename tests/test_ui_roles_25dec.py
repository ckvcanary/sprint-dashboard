"""25 Dec 2026 evening audits (Chetan's bug round, Step 0). They look for what the old tests never looked at:
same-role controls with different heights, content cut by an ancestor, the same label three times in one card.
Each audit prints what it found, so a failure names the page and the element."""
import pytest
from test_alignment import open_all

pytestmark = pytest.mark.guard
TABS = ["map", "people", "backlog", "cap", "bd", "tlog", "leave", "docs", "pts", "retro", "log", "how"]

JS_ROLE = """() => { const out = [], seen = new Set();
  const vis = e => e.offsetParent !== null && e.getBoundingClientRect().width > 0 && !e.closest('[hidden]');
  const isCtl = e => e.matches('button,select,input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=range])') && !e.matches('.ibtn,.tab,.tl,[data-nosize]') && !e.closest('.tabs,#tabs,svg,.cal,.tmwrap');
  document.querySelectorAll('main *, section[id^=v-] *').forEach(p => { if (seen.has(p) || !vis(p)) return; seen.add(p);
    const kids = [...p.children].filter(c => vis(c) && isCtl(c) && c.getBoundingClientRect().height < 60 && !c.matches('[data-s],[data-k],[data-covi],.card,.mmc,.mbtn'));  /* content cards that happen to be buttons are not controls */ if (kids.length < 2) return;
    const hs = kids.map(c => Math.round(c.getBoundingClientRect().height)); const mn = Math.min(...hs), mx = Math.max(...hs);
    if (mx - mn > 2) out.push((p.id || p.className || p.tagName).toString().slice(0, 40) + ' :: ' + kids.map((c, i) => (c.innerText || c.value || c.tagName).trim().slice(0, 16) + '=' + hs[i]).join(', ')); });
  return out.slice(0, 8); }"""

JS_DUP = """() => { const out = [];
  document.querySelectorAll('section[id^=v-]:not([hidden]) .mp').forEach(card => {      /* a math panel: each label once (Chetan, B3); data tables repeat names and numbers by design */
    if (card.closest('[hidden]') || card.getBoundingClientRect().width === 0 || card.closest('#v-people, #v-backlog, #v-tlog, #v-docs, #v-pts')) return; /* data rows repeat names and statuses on purpose */
    const c = {}; const w = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode, t = n.textContent.replace(/\\s+/g, ' ').trim(); if (t.length < 5 || /^[\\d.,:%+\\-() hdpts/]+$/i.test(t)) continue;
      const pe = n.parentElement; if (!pe || pe.closest('[hidden]') || pe.getBoundingClientRect().width === 0) continue; c[t] = (c[t] || 0) + 1; }
    Object.entries(c).forEach(([t, k]) => { if (k >= 3) out.push((card.id || card.className).toString().slice(0, 30) + ' :: "' + t.slice(0, 40) + '" x' + k); }); });
  return out.slice(0, 8); }"""

JS_CLIP = """() => { const out = [];
  document.querySelectorAll('section[id^=v-]:not([hidden]) *').forEach(e => { if (e.closest('svg,[hidden],#gtip')) return; const cs = getComputedStyle(e);
    if (!['hidden', 'clip'].includes(cs.overflowX) && !['hidden', 'clip'].includes(cs.overflowY)) return;
    const r = e.getBoundingClientRect(); if (r.width === 0) return;
    [...e.children].forEach(c => { if (c.closest('[hidden]') || (e.matches('details:not([open])') && c.tagName !== 'SUMMARY')) return;      /* a closed details paints nothing but its summary */
      const cr = c.getBoundingClientRect(); if (cr.width === 0 || cr.height === 0) return;
      const pos = getComputedStyle(c).position; if (pos === 'absolute' || pos === 'fixed') return;
      const x = Math.max(r.left - cr.left, cr.right - r.right), y = Math.max(r.top - cr.top, cr.bottom - r.bottom);
      if ((x > 2 || y > 2) && Math.max(x, y) < 300) out.push((e.className || e.tagName).toString().slice(0, 28) + ' cuts ' + (c.className || c.tagName).toString().slice(0, 28) + ' by ' + Math.round(Math.max(x, y)) + 'px'); }); });
  return [...new Set(out)].slice(0, 8); }"""


def go(pg, tab):
    pg.evaluate("t => document.querySelector('.tab[data-tab=' + t + ']').click()", tab); pg.wait_for_timeout(250)  # same handler a tap reaches; works for tabs a phone keeps under More
    if tab == "how": pg.evaluate("document.querySelectorAll('.acc details').forEach(d => d.open = true)")


@pytest.mark.parametrize("width", [1280, 390])
def test_same_role_controls_share_one_height(ctx_factory, mock, width):
    pg = open_all(ctx_factory, mock, width); bad = []
    for t in TABS:
        go(pg, t); bad += [(t, x) for x in pg.evaluate(JS_ROLE)]
    assert not bad, bad[:6]


@pytest.mark.parametrize("width", [1280, 390])
def test_no_label_repeats_three_times_inside_one_card(ctx_factory, mock, width):
    pg = open_all(ctx_factory, mock, width); bad = []
    for t in TABS:
        go(pg, t)
        if t == "cap":  # open the first math panel the way a user does
            pg.evaluate("(document.querySelector('#v-cap tbody tr')||{click(){}}).click()"); pg.wait_for_timeout(200)
            pg.evaluate("document.querySelectorAll('#v-cap details').forEach(d => d.open = true)")
        bad += [(t, x) for x in pg.evaluate(JS_DUP)]
    assert not bad, bad[:6]


@pytest.mark.parametrize("width", [1280, 390])
def test_no_ancestor_cuts_a_child_box(ctx_factory, mock, width):
    pg = open_all(ctx_factory, mock, width); bad = []
    for t in TABS:
        go(pg, t); bad += [(t, x) for x in pg.evaluate(JS_CLIP)]
    assert not bad, bad[:6]


# ---- the same three audits on the REAL data (the sample data hides what real tickets show). Run with DASH_REAL=1.
import os, pathlib, shutil, subprocess, sys, tempfile
import mockserver
from conftest import ROOT
real = pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data audit: set DASH_REAL=1")


@pytest.fixture(scope="module")
def rsite():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); pristine = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pristine)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, pristine); m.reset(); yield m; m.srv.shutdown()


def ropen(browser, site, width, scheme):
    c = browser.new_context(viewport={"width": width, "height": 900 if width > 700 else 844}, color_scheme=scheme, **({"has_touch": True, "is_mobile": True} if width < 700 else {}))
    c.add_init_script(f"localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','{scheme}')")
    pg = c.new_page(); pg.set_default_timeout(12000)
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(site.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); return c, pg


@real
@pytest.mark.parametrize("width,scheme", [(1440, "dark"), (1440, "light"), (390, "light")])
def test_real_data_roles_duplicates_and_clipping(browser, rsite, width, scheme):
    c, pg = ropen(browser, rsite, width, scheme); bad = []
    for t in TABS:
        go(pg, t)
        for name, js in (("role", JS_ROLE), ("dup", JS_DUP), ("clip", JS_CLIP)): bad += [(t, name, x) for x in pg.evaluate(js)]
    c.close()
    assert not bad, "\n".join(map(str, bad[:25]))
