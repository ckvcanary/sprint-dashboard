"""Backlog page: stories that left a sprint unfinished. The page is checked with known data; the build logic is checked without Jira."""
import json, importlib.util, pathlib, pytest
from test_burndown_math import load, cells, num

pytestmark = pytest.mark.math
ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def it(k, left, a, tasks, now=(), s="Backlog", sp=None, t=None, ep="PROD-1", eT="An epic"):
    ts = [{"k": f"{k}-{n}", "t": f"Task {n}", "a": a2, "s": "In Progress", "h": h, "l": l, "r": max(0, h - l)} for n, (a2, h, l) in enumerate(tasks, 1)]
    return {"k": k, "t": t or f"Story {k}", "ty": "Story", "ep": ep, "epT": eT, "a": a, "sp": sp, "s": s, "lab": [], "left": left, "leftOn": "2026-12-01", "now": list(now), "tasks": ts, "nt": len(ts),
            "eo": sum(x[1] for x in tasks), "lg": sum(x[2] for x in tasks), "rem": sum(max(0, x[1] - x[2]) for x in tasks)}


DATA = {"asOf": "2026-12-16T10:00:00Z", "from": 20, "sprints": {"24": "closed", "25": "active", "26": "future"}, "items": [
    it("PROD-8001", 25, "Nikita", [("Nikita", 10, 2), ("Nikita", 6, 0)], sp=3),
    it("PROD-8002", 25, "Sumit", [("Sumit", 40, 0)], now=[26], sp=5),
    it("PROD-8003", 24, "Aditi", [("Aditi", 8, 8)]),
    it("PROD-8004", 20, None, [])]}
NOTES = {"PROD-8001": {"S25": "Not completed in Sprint 25."}}


def open_backlog(ctx_factory, mock, width=1440, data=DATA):
    pg, M, info = load(ctx_factory, mock, "baseline", width=width)
    pg.route("**/data/backlog.json*", lambda r: r.fulfill(body=json.dumps(data), content_type="application/json"))
    pg.route("**/data/backlog_notes.json*", lambda r: r.fulfill(body=json.dumps(NOTES), content_type="application/json"))
    pg.reload(); pg.wait_for_selector('[data-tab="backlog"]'); pg.evaluate("tab = 'backlog'; show()"); pg.wait_for_selector("#bksp", state="attached")
    # the filters sit behind the Filter button on every screen (27 Dec 2026): tests that choose one go through pg.select_option, which opens it as a person does
    return pg


def test_groups_newest_sprint_first_and_everything_is_listed(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    heads = [h.split("\n")[0] for h in pg.locator(".bkh").all_inner_texts()]
    assert heads == ["Moved out of Sprint 25", "Moved out of Sprint 24", "Moved out of Sprint 20"], heads
    assert pg.locator("tr[data-bkr]").count() == len(DATA["items"]), "no story is hidden"
    assert pg.locator('#v-backlog input[type="checkbox"]').count() == 0, "no tick boxes and no ideas switch"
    assert "Plan" not in pg.locator(".bkt2 thead").first.inner_text().replace("\n", " ").split()
    last = [r.get_attribute("data-bkr") for r in pg.locator("tr[data-bkr]").all()]
    assert last[-1] == "PROD-8004", "a story with no tasks and no estimate is listed last in its group"


def test_remaining_hours_is_estimate_minus_logged_per_task(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    row = {c[0]: c for c in cells(pg, ".bkt2") if len(c) > 5}
    assert num(row["PROD-8001"][7]) == 14 and num(row["PROD-8002"][7]) == 40      # (10 - 2) + (6 - 0) = 14
    assert num(pg.locator(".pplstats .stat").nth(2).locator("b").inner_text()) == 54


def test_reported_column_shows_the_created_date(ctx_factory, mock):
    d = json.loads(json.dumps(DATA)); d["items"][0]["cr"] = "2026-09-16"
    pg = open_backlog(ctx_factory, mock, data=d)
    heads = [h.strip().lower() for h in pg.locator(".bkt2 thead th").first.locator("xpath=..").locator("th").all_inner_texts()]
    assert heads[:6] == ["ticket", "user story", "epic", "moved out", "owner", "reported"], heads
    row = {c[0]: c for c in cells(pg, ".bkt2") if len(c) > 5}
    assert row["PROD-8001"][5] == "Wed 16 Sep" and row["PROD-8002"][5] == "–"      # no date in the data: a dash


def test_filters(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    pg.select_option("#bkwh", "sprint"); assert pg.locator("tr[data-bkr]").count() == 1 and "PROD-8002" in pg.locator("tr[data-bkr]").inner_text()
    pg.select_option("#bkwh", "backlog"); assert pg.locator("tr[data-bkr]").count() == 3
    pg.select_option("#bkwh", "All"); pg.select_option("#bksp", "24"); assert pg.locator("tr[data-bkr]").count() == 1
    pg.select_option("#bksp", "All"); pg.select_option("#bkwho", "Sumit"); assert pg.locator("tr[data-bkr]").count() == 1


def test_reason_and_open_tasks(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    assert "Not completed in Sprint 25." not in pg.locator('tr[data-bkr="PROD-8001"]').inner_text()      # the reason lives only in the opened properties
    pg.click('[data-bko="PROD-8001"]'); assert "Not completed in Sprint 25." in pg.locator("tr.bkmeta").inner_text(); assert pg.locator("tr.bkx").count() == 2
    pg.click('[data-bko="PROD-8001"]'); assert pg.locator("tr.bkx").count() == 0


def test_info_buttons_explain_and_sit_next_to_their_label(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    r = pg.evaluate("""() => [...document.querySelectorAll('#v-backlog .ibtn')].map(b => { const p = b.parentElement, rg = document.createRange(); rg.selectNodeContents(p); const tb = rg.getBoundingClientRect(), bb = b.getBoundingClientRect(), pr = p.getBoundingClientRect();
      return [b.dataset.tip, Math.round(bb.width), Math.round(bb.left - Math.min(tb.right, bb.left)), Math.round(Math.abs((bb.top + bb.bottom) / 2 - (pr.top + pr.bottom) / 2))]; })""")
    assert {x[0] for x in r} == {"@bkrem", "@bkin", "@bkdef"} and all(x[1] == 16 for x in r), r
    th = pg.evaluate("""() => { const b = document.querySelector('.bkt2 th .ibtn'), th = b.closest('th'), rg = document.createRange(); rg.selectNodeContents(th); const t = [...th.childNodes].find(n => n.nodeType === 3); const r2 = document.createRange(); r2.selectNodeContents(t); const tb = r2.getBoundingClientRect(), bb = b.getBoundingClientRect(), hb = th.getBoundingClientRect();
      return [bb.left - tb.right, Math.abs((bb.top + bb.bottom) / 2 - (hb.top + hb.bottom) / 2), Math.abs((tb.top + tb.bottom) / 2 - (hb.top + hb.bottom) / 2)]; }""")
    assert 0 <= th[0] <= 12 and th[1] <= 3 and th[2] <= 3, ("the (i) is not next to its header text or not on its line", th)
    for tip in ("@bkrem", "@bkin", "@bkdef"):
        pg.locator(f'#v-backlog .ibtn[data-tip="{tip}"]').first.hover(); pg.wait_for_timeout(250)
        assert len(pg.evaluate("document.querySelector('.tt.ttc') ? document.querySelector('.tt.ttc').innerText : ''")) > 40, tip
    assert "the rest are in the backlog" not in pg.locator(".pplstats").inner_text(), "the explanation lives under the (i), not as small print"


def test_no_data_says_so(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline")
    pg.route("**/data/backlog.json*", lambda r: r.fulfill(status=404, body="")); pg.reload(); pg.wait_for_selector('[data-tab="backlog"]'); pg.click('[data-tab="backlog"]')
    assert "not in the data yet" in pg.locator("#v-backlog").inner_text()


@pytest.mark.parametrize("w", [1440, 768, 390])
def test_no_sideways_scroll(ctx_factory, mock, w):
    pg = open_backlog(ctx_factory, mock, width=w); pg.click('[data-bko="PROD-8001"]')
    assert pg.evaluate("document.documentElement.scrollWidth") <= w + 1


# ---- the build logic, with a fake Jira
def hist(*moves): return {"histories": [{"created": d + "T10:00:00.000+0530", "items": [{"field": "Sprint", "fromString": a, "toString": b}]} for d, a, b in moves]}
def story(k, status="Backlog", moves=(), cur=None, summary="A story", sub=False, parent=None):
    f = {"summary": summary, "status": {"name": status}, "issuetype": {"name": "Story sub-task" if sub else "Story", "subtask": sub}, "assignee": {"displayName": "Nikita Shah"}, "created": "2026-09-10T10:00:00.000+0530",
         "customfield_10020": cur or [], "timeoriginalestimate": 3600 * 4, "timespent": 3600, "labels": [], "customfield_10044": 3}
    if parent: f["parent"] = {"key": parent}
    return {"key": k, "fields": f, "changelog": hist(*moves)}


def run(monkeypatch, tmp_path, tops, kids=(), ignore=None):
    (tmp_path / "x").mkdir(exist_ok=True); monkeypatch.setattr(R, "DATA", tmp_path)
    if ignore is not None: (tmp_path / "backlog_ignore.json").write_text(json.dumps(ignore))
    monkeypatch.setattr(R, "api", lambda path, body=None, method=None: {"values": [{"id": 1, "name": "Sprint 24", "state": "closed"}, {"id": 2, "name": "Sprint 25", "state": "active"}, {"id": 3, "name": "Sprint 26", "state": "future", "startDate": "2026-12-16T16:00:00.000Z"}], "isLast": True})
    def fake(jql, fields, expand=None):
        if jql.startswith("parent in"): return list(kids)
        if jql.startswith("key in"): return []
        return list(tops)
    monkeypatch.setattr(R, "search", fake); R.build_backlog(); return json.loads((tmp_path / "backlog.json").read_text())["items"]


def test_cleared_sprint_is_found_in_the_change_log(monkeypatch, tmp_path):
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 24", "")])])
    assert [(i["k"], i["left"], i["now"]) for i in out] == [("PROD-1", 24, [])]


def test_back_in_its_sprint_or_finished_is_not_listed(monkeypatch, tmp_path):      # finished means Done or Deployed (stories); Technical Review and In Documentation are not finished
    cur = [{"name": "Sprint 25", "state": "active"}]
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 25", "")], cur=cur),
                                      story("PROD-2", status="Done", moves=[("2026-11-23", "Sprint 24", "")]),
                                      story("PROD-3", status="Deployed to UAT", moves=[("2026-11-23", "Sprint 24", "")]),
                                      story("PROD-4", status="Technical Review", moves=[("2026-11-23", "Sprint 24", "")]),
                                      story("PROD-5", status="In Documentation", moves=[("2026-11-23", "Sprint 24", "")])])
    assert [i["k"] for i in out] == ["PROD-4", "PROD-5"], "Technical Review and In Documentation are still open work"


def test_a_sprint_that_never_started_is_only_replanning(monkeypatch, tmp_path):
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 24", "Sprint 24, Sprint 25"), ("2026-12-10", "Sprint 24, Sprint 25", "Sprint 26")], cur=[{"name": "Sprint 26", "state": "future"}])])
    assert out == [] or out[0]["left"] != 26


def test_remaining_hours_and_closed_tasks(monkeypatch, tmp_path):
    kids = [story("PROD-11", status="In Progress", sub=True, parent="PROD-1"), story("PROD-12", status="Done", sub=True, parent="PROD-1"), story("PROD-13", status="Technical Review", sub=True, parent="PROD-1")]
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 24", "")])], kids)
    assert out[0]["nt"] == 2 and out[0]["rem"] == 6.0, "(4 h) - (1 h) = 3 h on each of two open tasks; the Done task is finished, the Technical Review task is not"


def test_every_task_closed_means_nothing_to_take_again(monkeypatch, tmp_path):
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 24", "")])], [story("PROD-11", status="Done", sub=True, parent="PROD-1")])
    assert out == []


def test_stray_clean_up_keeps_the_real_sprint_not_the_date(monkeypatch, tmp_path):
    s = story("PROD-1", moves=[("2026-12-11", "Sprint 24, Sprint 25", "")])
    out = run(monkeypatch, tmp_path, [s], ignore={"sprint25": ["PROD-1"], "exclude": []})
    assert out[0]["left"] == 24 and out[0]["leftOn"] == ""


def test_excluded_ticket_is_never_listed(monkeypatch, tmp_path):
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=[("2026-11-23", "Sprint 24", "")])], ignore={"sprint25": [], "exclude": ["PROD-1"]})
    assert out == []


def test_new_backlog_parent_takes_the_sprint_from_its_title(monkeypatch, tmp_path):
    out = run(monkeypatch, tmp_path, [story("PROD-1", summary="User Story: Something -- Sprint 25 Backlog")])
    assert out[0]["left"] == 25


# ---- alignment and phone layout
@pytest.mark.parametrize("w", [1440, 1300, 1280])      # 28 Dec QA10: below 1280 px the Backlog is the stacked card
def test_table_header_and_cells_line_up(ctx_factory, mock, w):
    pg = open_backlog(ctx_factory, mock, width=w); pg.click('[data-bko="PROD-8001"]')
    r = pg.evaluate("""() => { const t = document.querySelector('.bkt2'), out = {hd: [], left: []};
      const th = [...t.querySelectorAll('thead th')], row = t.querySelector('tbody tr[data-bkr]'), task = t.querySelector('tr.bkx');
      th.forEach((h, i) => { const hb = h.getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(h); const tb = r.getBoundingClientRect(); out.hd.push([Math.abs((tb.top + tb.bottom) / 2 - (hb.top + hb.bottom) / 2), hb.height]);
        [row, task].forEach(tr => { const c = tr.cells[i]; if (!c || c.classList.contains('bke') || !c.innerText.trim()) return; const rr = document.createRange(); rr.selectNodeContents(c); const right = getComputedStyle(h).textAlign === 'right' || getComputedStyle(h).textAlign === 'end'; const tws = document.createTreeWalker(h, NodeFilter.SHOW_TEXT), tl = []; while (tws.nextNode()) if (tws.currentNode.textContent.trim() && !tws.currentNode.parentElement.closest('.ibtn')) tl.push(tws.currentNode); const tn = tl[0], tr2 = document.createRange(); if (tn) tr2.selectNodeContents(tn); const lr = tn ? tr2.getBoundingClientRect().right : tb.right; out.left.push([i, right ? Math.abs(rr.getBoundingClientRect().right - lr) : Math.abs(rr.getBoundingClientRect().left - tb.left)]); }); });      // number columns are right-aligned: compare their right edges
      return out; }""")
    assert all(d <= 3 for d, h in r["hd"]), ("header text is not vertically centred", r["hd"])
    assert max(h for d, h in r["hd"]) <= 56 and len({round(h) for d, h in r["hd"] if h}) == 1, ("headers differ in height", r["hd"])
    assert all(d <= (30 if w < 1250 else 20) for i, d in r["left"] if i not in (1, 2)), ("a cell does not start under its header", [x for x in r["left"] if x[1] > 12])
    assert all(d <= 32 for i, d in r["left"] if i == 1), ("story or task title is indented by more than the chevron", [x for x in r["left"] if x[0] == 1])      # the story title sits 20 px in (chevron), and the task titles line up with it


@pytest.mark.parametrize("w", [1100, 1024, 768, 390, 360, 320])
def test_phone_cards_are_tidy(ctx_factory, mock, w):
    pg = open_backlog(ctx_factory, mock, width=w); pg.click('[data-bko="PROD-8001"]')
    r = pg.evaluate("""() => { const bad = [], W = innerWidth;
      document.querySelectorAll('.bkt2 tr').forEach(tr => { const cs = [...tr.cells].filter(c => getComputedStyle(c).display !== 'none'); const b = tr.getBoundingClientRect();
        if (b.left < -1 || b.right > W + 1) bad.push('card off screen ' + Math.round(b.right));
        cs.forEach(c => { const rr = c.getBoundingClientRect(); if (rr.right > b.right + 1 || rr.left < b.left - 1) bad.push('cell outside its card: ' + (c.dataset.l || '')); if (!c.innerText.trim() && !c.querySelector('input')) bad.push('empty row shown: ' + (c.dataset.l || '')); });
        const rows = cs.filter(c => c !== cs[0] && c.dataset.l && !c.classList.contains('bkt') && c.querySelector('.v, b, .bst')); const rights = rows.map(c => Math.round((c.lastElementChild || c).getBoundingClientRect().right));
        if (getComputedStyle(tr).display === 'grid') { rows.forEach(c => { const v = (c.lastElementChild || c).getBoundingClientRect(), cr = c.getBoundingClientRect(); if (Math.abs(v.left - cr.left) > 2) bad.push('value not under its label: ' + c.dataset.l); }); return; }      // 721 to 1120 px: four-column card, label over value (audit BL08)
        if (rights.length > 1 && Math.max(...rights) - Math.min(...rights) > 2) bad.push('values not aligned on the right: ' + rights.join(','));
      }); return bad; }""")
    assert not r, r
    assert pg.evaluate("document.documentElement.scrollWidth") <= w + 1


def test_stat_cards_add_up_with_the_data(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    vals = pg.locator(".pplstats .stat b").all_inner_texts()
    assert vals[0] == str(len(DATA["items"])) and vals[1] == str(sum(i["nt"] if i["tasks"] else 1 for i in DATA["items"]))      # a story with no sub-tasks counts as one task and num(vals[2]) == round(sum(i["rem"] for i in DATA["items"]), 1) and vals[3] == str(sum(1 for i in DATA["items"] if i["now"]))


def test_the_heading_explains_what_counts_as_backlog(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    b = pg.locator("#v-backlog h2.pgtitle .ibtn"); assert b.count() == 1 and b.get_attribute("data-tip") == "@bkdef"
    r = pg.evaluate("(() => { const h = document.querySelector('#v-backlog h2.pgtitle'), b = h.querySelector('.ibtn'), w = document.createTreeWalker(h, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (n.textContent.trim() === 'Backlog') break; const rg = document.createRange(); rg.selectNodeContents(n); const t = rg.getBoundingClientRect(), x = b.getBoundingClientRect(); return [x.left - t.right, Math.abs((x.top + x.bottom) / 2 - (t.top + t.bottom) / 2)]; })()")
    assert 0 <= r[0] <= 16 and r[1] <= 4, ("the (i) sits next to the heading", r)
    b.hover(); pg.wait_for_timeout(250); tt = pg.evaluate("document.querySelector('.tt.ttc').innerText")
    assert "taken out of a sprint" in tt and "Finished work is never listed" in tt and "Trace" not in tt, tt      # 26 Dec 2026: three plain sentences, nothing more


def test_a_removal_from_a_sprint_jira_still_calls_future_counts_once_its_start_date_has_passed(monkeypatch, tmp_path):
    # Sprint 26 was never started with Jira's Start button, but its planned start (16 Dec) is past: taking a story out of it on 18 Dec is a real move to the backlog
    moves = [("2026-12-16", "Sprint 25", "Sprint 26"), ("2026-12-18", "Sprint 26", "")]
    out = run(monkeypatch, tmp_path, [story("PROD-1", moves=moves)])
    assert [(i["k"], i["left"], i["now"]) for i in out] == [("PROD-1", 26, [])]
    out = run(monkeypatch, tmp_path, [story("PROD-2", moves=[("2026-12-10", "Sprint 25", "Sprint 26"), ("2026-12-12", "Sprint 26", "")])])
    assert [i["left"] for i in out] == [25], "a removal before the planned start is still only re-planning"


def test_a_click_anywhere_on_the_story_row_opens_it_but_links_and_buttons_keep_their_own_job(ctx_factory, mock):
    """26 Dec 2026: only the small title button used to open a story, so a click in the grid did nothing."""
    pg = open_backlog(ctx_factory, mock)
    row = pg.locator('tr[data-bkr="PROD-8001"]'); assert pg.locator('[data-bko="PROD-8001"]').get_attribute("aria-expanded") == "false"
    row.locator("td").nth(2).click(); assert pg.locator('[data-bko="PROD-8001"]').get_attribute("aria-expanded") == "true" and pg.locator("tr.bkx").count() == 2      # the owner cell
    pg.locator('tr[data-bkr="PROD-8001"] td').nth(3).click(); assert pg.locator('[data-bko="PROD-8001"]').get_attribute("aria-expanded") == "false"      # the reported cell closes it again
    pg.locator('[data-bki="PROD-8001"]').click(); assert pg.locator('[data-bko="PROD-8001"]').get_attribute("aria-expanded") == "false", "the ticket number opens the ticket panel, it does not unfold the row"
