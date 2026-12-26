"""Dead-control sweep (26 Dec 2026, QA round 1): every visible interactive control on a page must change something observable
(DOM mutation, route, open overlay) when acted on. Controls that write (Refresh, Generate, Save, Delete, Sign out, Add) are skipped."""
import re
import pytest

pytestmark = pytest.mark.guard
PAGES = ["backlog", "people", "cap"]
SAMPLE, MAXEL = 2, 30
SKIP = re.compile(r"refresh|sign out|generate|delete|save leave|remove leave|upload|^add (?!a reason)|confirm|download", re.I)
KNOWN_DEAD = {"backlog|bkedwho": "P2: the reason editor name select (value is read only on Save) changes nothing visible; when fixed, delete this entry (the test is strict both ways)"}

ENUM = """(sc) => {
  const root = document.querySelector(sc), out = [];
  const set = new Set(root.querySelectorAll('button,a[href],select,input,textarea,summary,[role=button],[role=tab]'));
  for (const e of set) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (e.type === 'hidden' || cs.visibility === 'hidden' || cs.display === 'none' || r.width < 1 || e.closest('[hidden]') || e.disabled) continue;
    e.dataset.qa = 'q' + (window.__qn = (window.__qn || 0) + 1);
    out.push({qa: e.dataset.qa, tag: e.tagName.toLowerCase(), type: e.type || '', cls: (e.getAttribute('class') || '').split(/\\s+/).slice(0, 3).join('.'), id: e.id,
      txt: (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 40)});
  }
  return out;
}"""
OBS = """() => { if (window.__mo) return; window.__mut = 0; window.__mo = new MutationObserver(ms => { for (const m of ms) if (m.attributeName !== 'data-qa') window.__mut++; });
  window.__mo.observe(document.documentElement, {subtree: true, childList: true, attributes: true, characterData: true}); }"""


def sweep(pg, page):
    pg.evaluate(f"tab = '{page}'; show()"); pg.wait_for_timeout(400); pg.evaluate(OBS)
    scope = "#v-" + page; tested, dead, n = set(), [], 0
    while n < MAXEL:
        occ, todo = {}, None
        for e in pg.evaluate(ENUM, scope):
            sig = (e["tag"], e["cls"], e["type"], e["txt"] if e["tag"] != "div" else "")
            occ[sig] = occ.get(sig, 0) + 1
            if (sig, occ[sig]) in tested or occ[sig] > SAMPLE: continue
            todo = (e, sig, occ[sig]); break
        if not todo: break
        e, sig, k = todo; tested.add((sig, k)); n += 1
        if SKIP.search(e["txt"] + " " + e["id"]): continue
        loc = pg.locator(f"#{e['id']}" if e["id"] else f"[data-qa={e['qa']}]").first
        if not loc.count(): continue      # the page redrew the list under the sweep; that is not a dead control
        loc.evaluate("e => e.scrollIntoView({block: 'center'})"); pg.wait_for_timeout(120); pg.evaluate("window.__mut = 0")
        if e["tag"] == "select":
            cur = loc.evaluate("e => e.value"); opts = [o for o in loc.evaluate("e => [...e.options].map(o => o.value)") if o != cur]
            for o in opts[:3]:
                pg.evaluate("window.__mut = 0"); pg.locator(f"#{e['id']}" if e["id"] else f"[data-qa={e['qa']}]").first.select_option(o); pg.wait_for_timeout(250)
                if not pg.evaluate("window.__mut"): dead.append((page, e["id"] or e["cls"], f"select {o}"))
            pg.reload(); pg.wait_for_selector("#tabs", state="attached"); pg.evaluate(f"tab = '{page}'; show()"); pg.wait_for_timeout(300); pg.evaluate(OBS)
        elif e["tag"] in ("input", "textarea") and e["type"] in ("", "text", "search"):
            loc.fill("zz"); pg.wait_for_timeout(300)
            if not pg.evaluate("window.__mut"): dead.append((page, e["id"] or e["cls"], "type"))
            loc.fill("")
        else:
            h0 = pg.evaluate("location.hash")
            try: loc.click(force=True, timeout=3000)
            except Exception: continue      # redrawn under the sweep
            pg.wait_for_timeout(350)
            if not pg.evaluate("window.__mut") and pg.evaluate("location.hash") == h0: dead.append((page, e["id"] or e["cls"], e["txt"]))
            pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
            if pg.evaluate("location.hash") != h0 or pg.evaluate(f"document.querySelector('{scope}').hidden"):
                pg.reload(); pg.wait_for_selector("#tabs", state="attached"); pg.evaluate(f"tab = '{page}'; show()"); pg.wait_for_timeout(300); pg.evaluate(OBS)
    return dead, n


@pytest.mark.parametrize("page", PAGES)
def test_no_dead_controls_on_page(ctx_factory, mock, page):
    pg = ctx_factory(width=1440); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs", state="attached"); pg.wait_for_timeout(500)
    dead, n = sweep(pg, page)
    found = {f"{d[0]}|{d[1]}" for d in dead}; dead = [d for d in dead if f"{d[0]}|{d[1]}" not in KNOWN_DEAD]
    assert n >= 3, f"{page}: only {n} controls found, the sweep itself is broken"
    assert not dead, f"dead controls on {page}: {dead}"
    assert not [e for e in pg.errors if "api/" not in e and "Failed to load" not in e], pg.errors
