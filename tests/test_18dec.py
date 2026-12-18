"""18 Dec 2026 review: linked work items say status AND sprint, epics never described as 'no deployment', calendar badge never covers a day number, table header alignment."""
import json, pytest
from test_burndown_math import load
from test_people_leave import leave_page
from test_backlog import open_backlog, DATA

pytestmark = pytest.mark.math
LEAVE = {"_all": [{"name": n, "date": d, "hours": 8} for n in ("Sumit", "Aditi") for d in ("2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31")]}


def boxes_overlap(a, b): return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])


@pytest.mark.parametrize("width", [320, 360, 390, 430, 720, 1024, 1440])
def test_leave_badge_never_covers_the_day_number(ctx_factory, mock, width):
    pg = leave_page(ctx_factory, mock, saved=LEAVE, width=width)
    pg.evaluate("() => { const m = document.querySelector('#lvmt'); }")
    for _ in range(2):                       # December 2026 is two months ahead of the sample sprint data: step the month until the badges show
        if pg.locator("#lvcal .lvd .o").count(): break
        pg.click("#lvnext") if pg.locator("#lvnext").count() else None
    bad = pg.evaluate("""() => [...document.querySelectorAll('#lvcal .lvd[data-d]')].map(c => { const o = c.querySelector('.o'); if (!o) return null;
        const r = document.createRange(), n = [...c.childNodes].find(x => x.nodeType === 3 && x.textContent.trim()) || c.querySelector('.n'); if (!n) return null; r.selectNodeContents(n);
        const a = r.getBoundingClientRect(), b = o.getBoundingClientRect(); const hit = !(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top); return hit ? c.dataset.d : null; }).filter(Boolean)""")
    assert bad == [], f"badge covers the number on {bad} at {width}px"


def test_table_headers_with_an_info_button_sit_on_the_same_line(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    tops = pg.evaluate("""() => [...document.querySelectorAll('.bkt2')].map(tb => [...tb.querySelectorAll('thead th')].map(th => { const w = document.createTreeWalker(th, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (n.textContent.trim()) { const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); return [Math.round(b.top * 2) / 2, Math.round(b.bottom * 2) / 2]; } return null; }).filter(Boolean))""")
    for tb in tops: assert len(tb) >= 5 and max(t[0] for t in tb) - min(t[0] for t in tb) <= 1, f"header text is not on one line: {tb}"
    gaps = pg.evaluate("""() => [...document.querySelectorAll('.bkt2 thead th .ibtn')].map(i => { const p = i.previousSibling; const r = document.createRange(); r.selectNodeContents(p); return Math.round(i.getBoundingClientRect().left - r.getBoundingClientRect().right); })""")
    assert gaps and all(g >= 6 for g in gaps), f"the (i) touches the label: {gaps}"


def test_closed_box_never_says_epics_have_no_deployment(page):
    t = page.evaluate("() => JSON.stringify(TT.closed) + JSON.stringify(TT.success)")
    assert "For user stories and sub-tasks, Done means the work does not involve any deployment" in t
    assert "An epic can include deployments" in t or "an epic can include deployments" in t
    assert "Means the work does not involve any deployment" in t and "(epic)" in t


def test_info_boxes_use_the_one_planning_day_convention(page):
    t = page.evaluate("() => JSON.stringify(TT.day) + JSON.stringify(TT.capday)")
    assert "The first 2 are Sprint Planning" not in t and "(6) − (1) = 5 of 9" in t


def test_a_linked_item_says_its_status_and_its_sprint(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline")
    html = pg.evaluate("""() => { const k = Object.keys(D.info).find(x => D.info[x].lk && D.info[x].lk.length) || 'X'; D.info[k].lk = [{t: 'relates to', k: 'PROD-9', s: 'Linked story', st: 'Backlog', sp: 'Sprint 26'}, {t: 'relates to', k: 'PROD-8', s: 'Other', st: 'Backlog', sp: ''}, {t: 'relates to', k: 'PROD-7', s: 'Old', st: 'Done'}]; return linkBlock(k); }""")
    assert "Status: Backlog · In Sprint 26" in html and "Status: Backlog · Not in an active or coming sprint" in html
    assert "Status: Done<" in html and "In Sprint" not in html.split("PROD-7")[1]
