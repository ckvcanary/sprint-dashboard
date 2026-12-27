"""Pre-deploy checks on the REAL data in data/ (run by tests/predeploy.sh; skipped in the normal suite unless DASH_REAL=1).
What it protects, in one place, so a deploy never ships a known class of bug again:
  1 numbers that must agree across pages (Scrum, Capacity, Burndown, Backlog) for every sprint and person, against an independent count from the raw data
  2 ten times the real data still renders fast and without errors
  3 hundreds of random clicks leave no errors and nothing stuck open
  4 desktop layout: no sideways scroll, nothing off screen, no overlapping cells, no (i) touching its label, no clipped text (1024 to 1920 px, light and dark)
  5 phone quality bar ("like a trading app"): the same, plus 44 px tap targets, text at least 11 px and no card touching the screen edge (320 to 430 px, light and dark)
Run:  DASH_REAL=1 DASH_PASSWORD=x python3 -m pytest tests/test_predeploy_realdata.py -q"""
import os, pathlib, random, shutil, subprocess, sys, tempfile
import pytest
from conftest import ROOT
import mockserver

pytestmark = pytest.mark.skipif(os.environ.get("DASH_REAL") != "1", reason="real-data checks: run tests/predeploy.sh (or set DASH_REAL=1)")
TASK_C = ["Done", "Fixed", "Deployed to Test", "Deployed to UAT", "Deployed to Prod", "Invalid", "Deferred"]
STORY_C = ["Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"]
PAGES = ["map", "people", "backlog", "retro", "cap", "bd", "leave", "log", "how"]


@pytest.fixture(scope="module")
def site():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], check=True, capture_output=True, cwd=ROOT)
    s = pathlib.Path(tempfile.mkdtemp()); pristine = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pristine)
    (s / "index.html").write_text((ROOT / "index.html").read_text())
    m = mockserver.Mock(s, pristine); m.reset(); yield m; m.srv.shutdown()


def open_page(browser, site, width=1440, theme="dark", phone=False):
    c = browser.new_context(viewport={"width": width, "height": 844 if phone else 900}, color_scheme=theme, **({"has_touch": True, "is_mobile": True, "device_scale_factor": 3} if phone else {}))
    c.add_init_script(f"localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','{theme}')")
    pg = c.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(site.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    return c, pg, errs


num = lambda s: float(str(s).replace("h", "").replace(",", "").replace("%", "").strip() or 0)


def sprints_with_burndown(pg):
    return [s for s in pg.evaluate("SP.map(s => s.id)") if s in pg.evaluate("Object.keys(BD)") and int(s[1:]) >= 24]


def people_of(pg, sp):
    return pg.evaluate(f"""() => {{ const n = new Set(); D.stories.filter(s => s.sprint === '{sp}').forEach(s => s.tasks.length ? s.tasks.forEach(t => t.a && n.add(t.a)) : (s.a && n.add(s.a))); return [...n].filter(x => ['Nikita', 'Nitin', 'Chetan', 'Sumit', 'Aditi', 'Rushikesh', 'Abhishek'].includes(x)).sort(); }}""")      # people are the India team only (Chetan, 24 Dec 2026; was: everyone but Edgar)


# ---------------------------------------------------------------- 1 numbers across pages
def test_scrum_capacity_and_burndown_agree_for_every_sprint_and_person(browser, site):
    c, pg, errs = open_page(browser, site); bad = []
    for sp in sprints_with_burndown(pg):
        for who in people_of(pg, sp):
            raw = pg.evaluate("""([sp, who, tc, sc]) => { let n = 0, closed = 0, h = 0;
                D.stories.filter(s => s.sprint === sp).forEach(s => { if (s.tasks.length) s.tasks.filter(t => t.a === who).forEach(t => { n++; h += t.h || 0; if (tc.includes(t.s)) closed++; }); else if (s.a === who) { n++; h += s.own || 0; if (sc.includes(s.s)) closed++; } });
                return { n, closed, h: Math.round(h * 10) / 10 }; }""", [sp, who, TASK_C, STORY_C])
            pg.evaluate(f"() => {{ selOne = '{sp}'; pplWho = '{who}'; pplView = 'task'; tab = 'people'; show(); }}")
            rows = pg.locator("#v-people .plist .ptr:not(.hd)").count()
            tiles = pg.evaluate("[...document.querySelectorAll('#v-people .pplstats .stat b')].map(b => b.innerText)")
            if rows != raw["n"]: bad.append(f"{sp} {who}: Scrum Tasks view lists {rows}, raw data {raw['n']}")
            if tiles and tiles[0] != f"{raw['closed']} of {raw['n']}": bad.append(f"{sp} {who}: Tasks closed tile {tiles[0]!r}, raw {raw['closed']} of {raw['n']}")
            if tiles and abs(num(tiles[-1]) - raw["h"]) > 0.11: bad.append(f"{sp} {who}: Scrum estimate {tiles[-1]} vs raw {raw['h']} h")
            pg.evaluate("() => { tab = 'cap'; show(); }")
            cap = pg.evaluate(f"""() => {{ const r = [...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim().startsWith('{who}')); return r ? [...r.cells].map(c => c.innerText.trim()) : null; }}""")
            if cap and abs(num(cap[1]) - raw["h"]) > 0.11: bad.append(f"{sp} {who}: Capacity estimate {cap[1]} vs raw {raw['h']} h")
            pg.evaluate(f"() => {{ bdView = 'person'; bdWho = '{who}'; tab = 'bd'; show(); }}")
            bd = pg.evaluate(f"""() => {{ const r = [...document.querySelectorAll('#tplan tbody tr')].find(r => r.cells[0].innerText.trim().startsWith('{who}')); return r ? [...r.cells].map(c => c.innerText.trim().split('\\n')[0]) : null; }}""")
            if bd and cap and abs(num(bd[2]) - num(cap[1])) > 0.11: bad.append(f"{sp} {who}: Burndown estimate {bd[2]} vs Capacity {cap[1]}")
            if bd and cap and abs(num(bd[1]) - num(cap[3])) > 0.11: bad.append(f"{sp} {who}: Burndown capacity {bd[1]} vs Capacity page {cap[3]}")
    c.close()
    assert not errs, errs[:3]
    assert bad == [], "\n".join(bad[:40])


def test_backlog_totals_add_up_for_everyone_and_each_person(browser, site):
    c, pg, errs = open_page(browser, site); bad = []
    pg.evaluate("() => { tab = 'backlog'; show(); }"); pg.wait_for_selector("#bkfb"); pg.click("#bkfb"); pg.wait_for_selector("#bkwho")      # the person drop-down lives in the Filter popover
    every = num(pg.locator("#v-backlog .pplstats .stat b").nth(1).inner_text()); s = 0
    for who in pg.evaluate("[...document.querySelectorAll('#bkwho option')].map(o => o.value).filter(v => v !== 'Everyone')"):
        pg.select_option("#bkwho", who)
        shown = pg.evaluate("[...document.querySelectorAll('#v-backlog .pplstats .stat b')].map(b => b.innerText)")
        raw = pg.evaluate("""(who) => { let t = 0, h = 0, n = 0; BK.items.forEach(i => { const own = (i.a || 'Unassigned') === who;
            const mine = i.tasks.length ? i.tasks.filter(x => (x.a || i.a || 'Unassigned') === who) : (own ? [{ r: i.rem }] : []); if (!mine.length && !own) return; n++; t += mine.length; h += mine.reduce((a, x) => a + (x.r || 0), 0); });
            return [n, t, Math.round(h * 10) / 10]; }""", who)
        if [num(shown[0]), num(shown[1]), round(num(shown[2]), 1)] != raw: bad.append(f"Backlog {who}: shown {shown[:3]}, raw stories / open tasks / hours {raw}")
        s += num(shown[1])
    if abs(s - every) > 0.01: bad.append(f"Backlog: Everyone shows {every} open tasks, the people add up to {s}")
    c.close()
    assert bad == [], "\n".join(bad)


# ---------------------------------------------------------------- 2 stress
def test_ten_times_the_data_still_renders_fast(browser, site):
    c, pg, errs = open_page(browser, site)
    pg.evaluate("""() => { const add = []; for (let k = 1; k <= 9; k++) D.stories.forEach(s => add.push(Object.assign({}, s, { key: s.key + 'x' + k, tasks: s.tasks.map(t => Object.assign({}, t, { key: t.key + 'x' + k })) })));
        D.stories = D.stories.concat(add); ingest(); }""")
    slow = []
    for t in PAGES:
        ms = pg.evaluate(f"() => {{ const t0 = performance.now(); tab = '{t}'; show(); document.body.getBoundingClientRect(); return performance.now() - t0; }}")
        if ms > 2000: slow.append(f"{t}: {round(ms)} ms")
    for v in ("epic", "story", "task", "tree"):
        ms = pg.evaluate(f"() => {{ const t0 = performance.now(); pplWho = 'Everyone'; pplView = '{v}'; pplAll = true; tab = 'people'; show(); document.body.getBoundingClientRect(); return performance.now() - t0; }}")
        if ms > 2000: slow.append(f"Scrum {v}: {round(ms)} ms")
    c.close()
    assert not errs, errs[:3]
    assert slow == [], slow


# ---------------------------------------------------------------- 3 random clicks
def test_random_clicks_leave_no_errors_and_nothing_stuck(browser, site):
    c, pg, errs = open_page(browser, site); random.seed(11); pg.set_default_timeout(800)
    for i in range(300):
        r = random.random()
        try:
            if r < .25: pg.evaluate(f"() => {{ tab = '{random.choice(PAGES)}'; show(); }}")
            elif r < .35: pg.evaluate(f"() => {{ selOne = '{random.choice(['S20', 'S24', 'S25', 'S26'])}'; show(); }}")
            elif r < .5 and pg.locator("#pplwho:visible").count(): pg.select_option("#pplwho", index=random.randrange(pg.locator("#pplwho option").count()))
            elif r < .6 and pg.locator("[data-pv]:visible").count(): pg.locator("[data-pv]:visible").nth(random.randrange(pg.locator("[data-pv]:visible").count())).click()
            elif r < .7 and pg.locator("[data-pkey]:visible").count(): pg.locator("[data-pkey]:visible").first.click()
            elif r < .78: pg.keyboard.press("Escape")
            elif r < .86 and pg.locator(".ibtn:visible").count(): pg.locator(".ibtn:visible").nth(random.randrange(pg.locator(".ibtn:visible").count())).hover()
            elif r < .93 and pg.locator("[data-bdview]:visible").count(): pg.locator("[data-bdview]:visible").nth(random.randrange(2)).click()
            else: pg.mouse.click(random.randrange(300, 1400), random.randrange(100, 880))
        except Exception as e:
            if not any(x in str(e) for x in ("Timeout", "not visible", "outside of the viewport", "not attached", "intercepts pointer")): raise
    pg.keyboard.press("Escape"); pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
    stuck = pg.evaluate("() => [...document.querySelectorAll('#drawer, #moresheet, .sheet')].filter(e => e.classList.contains('on')).map(e => e.id || e.className)")
    over = pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
    c.close()
    assert not errs, sorted(set(errs))[:4]
    assert not stuck and not over, (stuck, over)


# ---------------------------------------------------------------- 4 and 5 layout
STATES = [("map", "")] + [("people", f"pplWho = '{w}'; pplView = '{v}'; pplAll = true;") for w in ("Everyone", "Nikita", "Sumit") for v in ("epic", "story", "task", "tree")] + \
    [("backlog", ""), ("retro", ""), ("cap", ""), ("bd", "bdView = 'overall';"), ("bd", "bdView = 'person'; bdWho = 'Team';"), ("bd", "bdView = 'person'; bdWho = 'Rushikesh';"), ("leave", ""), ("log", ""), ("how", "")]

CHECK = """(phone) => { const P = [], vw = innerWidth;
  const vis = e => e.checkVisibility ? e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && e.getBoundingClientRect().width > 0 : e.offsetParent !== null;
  const inScroller = e => { for (let p = e.parentElement; p; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if ((o === 'auto' || o === 'scroll') && p.scrollWidth > p.clientWidth) return true; } return false; };
  const name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/).slice(0, 2).join('.') : '')) + ' "' + (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 24).replace(/\\n/g, ' ') + '"';
  if (document.documentElement.scrollWidth > vw + 1) P.push('page scrolls sideways (' + document.documentElement.scrollWidth + ' px)');
  const all = [...document.body.querySelectorAll('*')].filter(e => !e.closest('svg, #gtip, #gtipA, #toasts, .tt') && vis(e));
  for (const e of all) { const r = e.getBoundingClientRect(), pos = getComputedStyle(e).position;
    if ((r.right > vw + 1 || r.left < -1) && pos !== 'fixed' && !inScroller(e)) { P.push('off screen: ' + name(e)); break; } }
  for (const box of all) { const s = getComputedStyle(box); if (!(s.display.includes('flex') || s.display.includes('grid')) || s.flexDirection === 'column' || box.children.length > 14) continue;
    const kids = [...box.children].filter(k => vis(k) && !['absolute', 'fixed'].includes(getComputedStyle(k).position)).map(k => [k, k.getBoundingClientRect()]);
    let hit = false; for (let i = 0; i < kids.length && !hit; i++) for (let j = i + 1; j < kids.length; j++) { const a = kids[i][1], b = kids[j][1]; if (a.width < 2 || b.width < 2 || a.height < 2 || b.height < 2) continue;
      if (a.left < b.right - 2 && b.left < a.right - 2 && a.top < b.bottom - 2 && b.top < a.bottom - 2) { P.push('overlap: ' + name(kids[i][0]) + ' / ' + name(kids[j][0])); hit = true; break; } } }
  for (const i of all.filter(e => e.classList.contains('ibtn'))) { const r = i.getBoundingClientRect(), a = i.previousSibling; if (a && a.nodeType === 3 && a.textContent.trim() && parseFloat(getComputedStyle(i.parentElement).fontSize) > 0) { const g = document.createRange(); g.selectNodeContents(a); const t = g.getBoundingClientRect(); if (t.height && Math.abs((t.top + t.bottom) / 2 - (r.top + r.bottom) / 2) < 12 && r.left - t.right < 3 && r.left - t.right > -40) P.push('(i) touches its label: ' + a.textContent.trim().slice(0, 24)); } }
  for (const e of all) { const s = getComputedStyle(e); if ((s.overflow === 'hidden' || s.overflowX === 'hidden') && s.textOverflow !== 'ellipsis' && e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 1 && (s.clip === 'auto' || s.clip === '') && e.children.length === 0 && (e.innerText || '').trim()) P.push('clipped text: ' + name(e)); }
  if (phone) {
    for (const e of all.filter(e => e.matches('button, a[href], select, input:not([type=hidden]), [role=button], summary'))) { if (e.closest('p, li, .desc')) continue;
      const r = e.getBoundingClientRect(), af = getComputedStyle(e, '::after'), grow = af.content !== 'none' && af.position === 'absolute' ? Math.max(0, -parseFloat(af.top) || 0) : 0;
      const cal = e.classList.contains('lvd') || e.classList.contains('tmcell'), small = cal ? (r.height + 2 * grow < 43.5 || r.width + 2 * grow < (e.classList.contains('tmcell') ? 32 : 35.5)) : Math.min(r.width, r.height) + 2 * grow < 43.5;
      if (small) P.push('tap target under 44 px: ' + name(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
    const srOnly = e => { const s = getComputedStyle(e); return s.clip !== 'auto' && s.clip !== '' || (e.getBoundingClientRect().width <= 1 && s.overflow === 'hidden'); };
    for (const e of all) { if (srOnly(e)) continue; const t = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()), fs = parseFloat(getComputedStyle(e).fontSize);
      if (t && fs > 0 && fs < 11 && !e.classList.contains('ibtn')) P.push('text under 11 px: ' + name(e));
      for (const ps of ['::before', '::after']) { const c = getComputedStyle(e, ps); if (c.content && c.content !== 'none' && c.content !== '""' && c.content !== "''" && c.display !== 'none' && parseFloat(c.fontSize) < 11) P.push('text under 11 px (' + ps + '): ' + name(e)); } }
    for (const e of all.filter(e => e.matches('.panel, .stat, .card, table, .plist, details.pe, .pcc'))) { const r = e.getBoundingClientRect(); if (!inScroller(e) && (r.left < 8 || r.right > vw - 8)) P.push('card touches the screen edge: ' + name(e)); }
  }
  return [...new Set(P)]; }"""


def sweep(browser, site, widths, phone):
    bad = []
    for w in widths:
        for theme in ("dark", "light"):
            c, pg, errs = open_page(browser, site, w, theme, phone)
            for sp in ("S25", "S26"):
                for t, setup in STATES:
                    pg.evaluate(f"() => {{ selOne = '{sp}'; {setup} tab = '{t}'; show(); scrollTo(0, 0); }}"); pg.wait_for_timeout(30)
                    for x in pg.evaluate(CHECK, phone): bad.append(f"{w}px {theme} {sp} {t}{' ' + setup if setup else ''}: {x}")
            if errs: bad.append(f"{w}px {theme}: script errors {errs[:2]}")
            c.close()
    return sorted(set(bad))


def test_desktop_layout_sweep(browser, site):
    bad = sweep(browser, site, (1024, 1280, 1440, 1920), False)
    assert bad == [], f"{len(bad)} layout problems:\n" + "\n".join(bad[:60])


def test_phone_quality_sweep(browser, site):
    bad = sweep(browser, site, (320, 360, 390, 430), True)
    assert bad == [], f"{len(bad)} phone problems:\n" + "\n".join(bad[:80])
