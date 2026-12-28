"""Retrospectives: the page (upload, list, open, delete) against a pretend service, and api/retro.js against a pretend Blob store."""
import json, pathlib, re
import pytest
from test_burndown_math import load

pytestmark = pytest.mark.guard
ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "api" / "retro.js").read_text()
PDF = b"%PDF-1.4\n" + b"x" * 5000
ALLOWED = "https://sprint-dashboard-umber.vercel.app"


# ------------------------------------------------------------------ the page, with a pretend service
class Service:
    def __init__(self, files=None): self.files = list(files or []); self.calls = []; self.status = 200; self.fail = None; self.n = 0; self.parts = []
    def handle(self, route):
        r = route.request; url = r.url; m = r.method; self.calls.append((m, url))
        if m == "OPTIONS": return route.fulfill(status=204)
        if self.status != 200 and m != "GET": return route.fulfill(status=self.status, body=json.dumps({"state": "limit"}), content_type="application/json")
        if m == "GET" and "list=1" in url:
            if self.status in (404, 405): return route.fulfill(status=self.status, body="")
            return route.fulfill(status=200, body=json.dumps({"files": sorted(self.files, key=lambda f: f["at"], reverse=True), "maxBytes": 5000000}), content_type="application/json")
        if m == "GET": return route.fulfill(status=200, body=PDF, content_type="application/pdf")
        if m == "POST":
            q = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&")); self.n += 1; body = r.post_data_buffer or b""
            if self.fail: return route.fulfill(status=400, body=json.dumps({"state": "refused", "detail": self.fail}), content_type="application/json")
            if "part" in q:
                self.parts.append((q["id"], int(q["part"]), int(q["of"]), len(body)))
                if int(q["part"]) < int(q["of"]): return route.fulfill(status=200, body=json.dumps({"state": "part", "part": int(q["part"])}), content_type="application/json")
                body = b"x" * sum(p[3] for p in self.parts if p[0] == q["id"])
            from urllib.parse import unquote
            f = {"id": f"retro/{q['sprint']}/{1766000000000 + self.n}__{q['by']}__{unquote(q['name'])[:-4]}.pdf", "sprint": q["sprint"], "by": q["by"], "name": unquote(q["name"])[:-4], "at": f"2026-12-17T0{self.n}:30:00.000Z", "size": len(body)}
            self.files.append(f); return route.fulfill(status=200, body=json.dumps({"state": "saved", "file": f}), content_type="application/json")
        if m == "DELETE":
            from urllib.parse import unquote
            fid = unquote(url.split("file=", 1)[1].split("&")[0]); self.files = [f for f in self.files if f["id"] != fid]; return route.fulfill(status=200, body=json.dumps({"state": "deleted"}), content_type="application/json")
        route.fulfill(status=405, body="")


def F(sprint, by, name, at, size=1000): return {"id": f"retro/{sprint}/{abs(hash(name)) % 10**13:013d}__{by}__{name}.pdf", "sprint": sprint, "by": by, "name": name, "at": at, "size": size}


def open_retro(ctx_factory, mock, svc=None, width=1440):
    svc = svc or Service(); pg, M, info = load(ctx_factory, mock, "baseline", width=width)
    pg.route("**/api/retro*", svc.handle); pg.reload(); pg.wait_for_selector('[data-tab="retro"]', state="attached")
    pg.evaluate("tab = 'retro'; show()"); pg.wait_for_selector("#rtup"); pg.wait_for_timeout(250); return pg, svc


def who(pg, name):
    pg.select_option("#rtaskn", name); pg.click("[data-rtaskok]")


def pdf(name="Sprint25_Retro.pdf", data=PDF): return {"name": name, "mimeType": "application/pdf", "buffer": data}


def test_tab_sits_after_backlog_and_an_empty_list_says_so(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock)
    tabs = [t.strip() for t in pg.locator("#tabs .tab:not(#tabmore)").all_inner_texts()]; assert tabs.index("Retrospectives") == tabs.index("Story points") + 1
    assert "No retrospectives yet" in pg.locator("#rtlist").inner_text() and pg.locator("#rtgo").is_disabled()


def test_adding_needs_a_file_then_asks_the_name_then_everyone_sees_it(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock)
    assert pg.locator("#rtby").count() == 0 and "Your name" not in pg.inner_text("#v-retro"), "the page has no name field"; assert pg.locator("#rtgo").is_disabled(), "no file yet"; pg.set_input_files("#rtfile", pdf())
    pg.select_option("#rtsp", "S24"); assert pg.locator("#rtgo").is_enabled()
    pg.click("#rtgo"); who(pg, "Aditi"); pg.wait_for_function("document.querySelector('#rtlist table')"); t = pg.locator("#rtt-S24").inner_text()
    assert "Sprint25_Retro.pdf" in t and "Aditi" in t and "5 KB" in t and "IST" in t, t
    assert "Retrospective added" in pg.locator("#toasts").inner_text() and pg.locator("#rtmsg").inner_text() == "" and pg.locator("#rtgo").is_disabled(), "the file is cleared after upload"
    post = [c for c in svc.calls if c[0] == "POST"]; assert len(post) == 1 and "sprint=S24" in post[0][1] and "by=Aditi" in post[0][1] and "name=Sprint25_Retro.pdf" in post[0][1]
    other = open_second(ctx_factory, mock, svc); assert "Sprint25_Retro.pdf" in other.locator("#rtlist").inner_text(), "a second person sees the same list"


def open_second(ctx_factory, mock, svc):
    pg, M, info = load(ctx_factory, mock, "baseline"); pg.route("**/api/retro*", svc.handle); pg.reload(); pg.wait_for_selector('[data-tab="retro"]', state="attached")
    pg.evaluate("tab = 'retro'; show()"); pg.wait_for_selector("#rtup"); pg.wait_for_timeout(300); return pg


def test_the_list_follows_changes_made_by_someone_else(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); assert pg.locator("#rtlist table").count() == 0
    svc.files.append(F("S23", "Nikita", "Sprint23_Retro", "2026-11-11T10:00:00.000Z")); pg.evaluate("rtRefresh()"); pg.wait_for_function("document.querySelector('#rtlist table')")
    assert "Sprint23_Retro.pdf" in pg.locator("#rtlist").inner_text()


def test_bad_files_are_refused_before_anything_is_sent(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock)
    pg.set_input_files("#rtfile", {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"}); assert "Only PDF files" in pg.locator("#toasts").inner_text() and pg.locator("#rtgo").is_disabled()
    pg.set_input_files("#rtfile", {"name": "fake.pdf", "mimeType": "application/pdf", "buffer": b"<html>not a pdf</html>"}); assert "does not look like a PDF" in pg.locator("#toasts").inner_text() and pg.locator("#rtgo").is_disabled()
    pg.set_input_files("#rtfile", pdf("big.pdf", b"%PDF-" + b"0" * 5_100_000)); assert "limit is 5.0 MB" in pg.locator("#toasts").inner_text() and pg.locator("#rtgo").is_disabled()
    assert not [c for c in svc.calls if c[0] == "POST"]


def test_service_refusals_are_shown_in_plain_words(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.set_input_files("#rtfile", pdf())
    svc.fail = "Only PDF files can be added"; pg.click("#rtgo"); who(pg, "Aditi"); pg.wait_for_function("!document.querySelector('#rtgo').textContent.includes('Adding')")
    assert "Only PDF files can be added" in pg.locator("#toasts").inner_text()
    svc.fail = None; svc.status = 429; pg.click("#rtgo"); who(pg, "Aditi"); pg.wait_for_function("!document.querySelector('#rtgo').textContent.includes('Adding')")
    assert "daily limit of 60 changes" in pg.locator("#toasts").inner_text()


def test_delete_asks_first_and_can_be_cancelled(ctx_factory, mock):
    svc = Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z"), F("S23", "Nikita", "Sprint23_Retro", "2026-11-11T10:00:00.000Z")])
    pg, svc = open_retro(ctx_factory, mock, svc)
    pg.click('[aria-label="Delete Sprint24_Retro.pdf"]'); assert "Delete this file?" in pg.locator("#rtt-S24").inner_text()
    pg.click("[data-rtno]"); assert "Delete this file?" not in pg.locator("#rtlist").inner_text() and len(svc.files) == 2
    pg.click('[aria-label="Delete Sprint24_Retro.pdf"]'); pg.click("[data-rtyes]"); who(pg, "Chetan"); pg.wait_for_function("!document.querySelector('#rtt-S24')")
    assert [f["name"] for f in svc.files] == ["Sprint23_Retro"] and "Retrospective deleted" in pg.locator("#toasts").inner_text() and pg.locator("#rtmsg").inner_text() == "" and "Sprint23_Retro.pdf" in pg.locator("#rtlist").inner_text()
    d = [c for c in svc.calls if c[0] == "DELETE"]; assert len(d) == 1 and "by=Chetan" in d[0][1]


def test_delete_asks_the_name_and_cancel_deletes_nothing(ctx_factory, mock):
    svc = Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z")]); pg, svc = open_retro(ctx_factory, mock, svc)
    pg.click('[aria-label="Delete Sprint24_Retro.pdf"]'); pg.click("[data-rtyes]"); assert "Who is deleting this?" in pg.locator(".rtask").inner_text()
    pg.keyboard.press("Escape"); assert pg.locator(".rtask").count() == 0 and len(svc.files) == 1 and not [c for c in svc.calls if c[0] == "DELETE"]


def test_files_are_grouped_by_sprint_newest_first_filterable_and_open_in_a_new_tab(ctx_factory, mock):
    svc = Service([F("S22", "Chetan", "Sprint22_Retro", "2026-10-26T10:00:00.000Z"), F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z"), F("S24", "Aditi", "Sprint24_Notes", "2026-11-25T10:00:00.000Z")])
    pg, svc = open_retro(ctx_factory, mock, svc)
    assert [h.split("\n")[0] for h in pg.locator("#rtlist .bkh").all_inner_texts()] == ["Sprint 24", "Sprint 22"]
    assert pg.locator("#rtt-S24 tbody tr").count() == 2 and pg.locator("#rtt-S24 tbody tr").first.inner_text().startswith("Sprint24_Notes.pdf"), "newest first inside a sprint"
    dl = pg.locator("#rtt-S22 a[download]").first; assert "file=retro%2FS22%2F" in dl.get_attribute("href") and dl.get_attribute("href").endswith("&download=1") and dl.get_attribute("download") == "Sprint22_Retro.pdf"
    assert pg.locator("#rtt-S22 [data-rtv]").count() == 2, "the file name and a View button both open the viewer"
    pg.select_option("#rtfl", "S22"); assert pg.locator("#rtlist .bkh").count() == 1 and "Sprint 22" in pg.locator("#rtlist").inner_text()


def test_a_file_opens_inside_the_dashboard_and_can_still_be_downloaded(ctx_factory, mock):
    svc = Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z")]); pg, svc = open_retro(ctx_factory, mock, svc)
    pg.click('button.bkopen[data-rtv]'); pg.wait_for_selector("#rtv iframe")
    src = pg.locator("#rtv iframe").get_attribute("src"); assert "file=retro%2FS24%2F" in src and "download=1" not in src and src.endswith("#view=FitH"), src
    head = pg.locator("#rtv .rtvh"); assert "Sprint24_Retro.pdf" in head.inner_text() and "Sprint 24" in head.inner_text() and "Sumit" in head.inner_text()
    dl = pg.locator("#rtv a[download]"); assert dl.get_attribute("href").endswith("&download=1") and dl.get_attribute("download") == "Sprint24_Retro.pdf"
    assert pg.locator("#rtv a[target=_blank]").get_attribute("href") == src.split("#")[0], "a new tab is still possible"
    box = pg.locator("#rtv").bounding_box(); assert box["width"] >= 1439 and box["height"] >= 899, "the viewer covers the page"
    assert pg.evaluate("document.body.classList.contains('rtvopen')")
    pg.keyboard.press("Escape"); assert pg.locator("#rtv").count() == 0 and not pg.evaluate("document.body.classList.contains('rtvopen')")
    pg.click('[aria-label="View Sprint24_Retro.pdf"]'); pg.wait_for_selector("#rtv"); pg.click("#rtvx"); assert pg.locator("#rtv").count() == 0
    pg.click('[aria-label="View Sprint24_Retro.pdf"]'); pg.wait_for_selector("#rtv"); pg.evaluate("tab = 'cap'; show()"); assert pg.locator("#rtv").count() == 0, "leaving the page closes the viewer"


def test_not_switched_on_and_error_states(ctx_factory, mock):
    svc = Service(); svc.status = 404; pg, svc = open_retro(ctx_factory, mock, svc); assert "cannot be listed" not in pg.locator("#rtlist").inner_text() and "No retrospectives yet" in pg.locator("#rtlist").inner_text()      # F17: never says the whole feature is off above a working generator


def test_the_last_name_is_preselected_in_the_dialog_but_still_confirmed(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.set_input_files("#rtfile", pdf()); pg.click("#rtgo"); who(pg, "Rushikesh"); pg.wait_for_function("document.querySelector('#rtlist table')")
    pg.reload(); pg.wait_for_selector('[data-tab="retro"]', state="attached"); pg.evaluate("tab = 'retro'; show()"); pg.wait_for_selector("#rtfile", state="attached")
    pg.set_input_files("#rtfile", pdf("Another_Retro.pdf")); pg.click("#rtgo"); pg.wait_for_selector("#rtaskn")
    assert pg.locator("#rtaskn").input_value() == "Rushikesh" and pg.locator("[data-rtaskok]").is_enabled() and not [c for c in svc.calls if c[0] == "POST" and "Another" in c[1]], "pre-selected, nothing sent until confirmed"


@pytest.mark.parametrize("w", [1440, 1100, 768, 390, 320])
def test_page_fits_every_screen(ctx_factory, mock, w):
    svc = Service([F("S24", "Sumit", "A_very_long_sprint_retrospective_file_name_for_sprint_twenty_four_final_v3", "2026-11-24T10:00:00.000Z", 900000)])
    pg, svc = open_retro(ctx_factory, mock, svc, width=w); pg.set_input_files("#rtfile", pdf("Another_long_name_for_testing_the_upload_box_width_at_phone_sizes.pdf")); pg.wait_for_timeout(200); pg.click('[aria-label^="Delete A_very"]')
    assert pg.evaluate("document.documentElement.scrollWidth") <= w + 1
    bad = pg.evaluate("""() => { const W = innerWidth, o = []; document.querySelectorAll('#v-retro *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width && r.right > W + 1 && getComputedStyle(e).position !== 'absolute') o.push((e.className || e.tagName) + ' ' + Math.round(r.right)); }); return o.slice(0, 4); }""")
    assert not bad, bad


# ------------------------------------------------------------------ api/retro.js against a pretend Blob store
HARNESS = """async ({src, origin, method, url, headers, body, now, logs, files, more, tmp}) => {
  const store = new Map(); (files || []).forEach(f => store.set(f.path, {buf: f.buf ? new Uint8Array(f.buf) : new Uint8Array([37,80,68,70,45]), at: f.at, size: f.size}));
  for (let i = 0; i < (logs || 0); i++) store.set('retrolog/' + i + '.txt', {buf: new Uint8Array(1), at: Date.now() - 1000 * i, size: 1});
  (tmp || []).forEach(t => store.set(t.path, {buf: new Uint8Array(1), at: Date.now() - t.age, size: 1}));
  const calls = [];
  class B extends Uint8Array { toString(enc) { return Array.from(this).map(c => String.fromCharCode(c)).join(''); } }
  const Buffer = {isBuffer: x => x instanceof B, concat: parts => { const n = parts.reduce((a, p) => a + p.length, 0), o = new B(n); let k = 0; parts.forEach(p => { o.set(p, k); k += p.length; }); return o; }, from: x => { const o = new B(x.length); o.set(x); return o; }};
  const blob = {
    list: async ({prefix}) => ({blobs: [...store.entries()].filter(([p]) => p.startsWith(prefix)).map(([p, v]) => ({pathname: p, size: v.size == null ? v.buf.length : v.size, uploadedAt: new Date(v.at)})), hasMore: false}),
    put: async (p, b, o) => { calls.push(['put', p, o]); if (store.has(p) && !o.allowOverwrite) throw new Error('exists'); const buf = typeof b === 'string' ? new TextEncoder().encode(b) : b; store.set(p, {buf, at: Date.now()}); return {pathname: p}; },
    get: async (p) => { calls.push(['get', p]); const v = store.get(p); if (!v) return null; return {statusCode: 200, stream: new ReadableStream({start(c) { c.enqueue(v.buf); c.close(); }})}; },
    del: async (p) => { calls.push(['del', p]); (Array.isArray(p) ? p : [p]).forEach(x => store.delete(x)); },
  };
  const module = {exports: {}}; new Function('module', 'process', 'require', 'Buffer', 'Date', src)(module, {env: {}}, n => blob, Buffer, Date);
  const run = async (spec) => { const out = {headers: {}, chunks: []}; const res = {setHeader: (k, v) => out.headers[k] = v, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res, write: c => out.chunks.push(Array.from(c).length)};
    const mk = x => { if (Array.isArray(x)) return new B(x); const o = new B(x.n); o.set(x.head || [], 0); o.fill(x.fill, (x.head || []).length); return o; }; const bodyArr = spec.body == null ? null : mk(spec.body);      /* a big body is sent as {head, fill, n} so a 6.8 MB test does not travel as millions of numbers */ const req = {method: spec.method, url: spec.url, headers: Object.assign({}, spec.headers || {}, spec.origin ? {origin: spec.origin} : {}), body: bodyArr};
    await module.exports(req, res); out.calls = calls.slice(); out.paths = [...store.keys()]; out.stored = Object.fromEntries([...store.entries()].map(([k, v]) => [k, v.buf.length])); return out; };
  const first = await run({method, url, headers, body, origin}); const rest = []; for (const m of (more || [])) rest.push(await run(Object.assign({origin}, m))); first.more = rest; return first;
}"""


def api(page, **k):
    base = dict(src=SRC, origin=ALLOWED, method="GET", url="/api/retro?list=1", headers={}, body=None, now=0, logs=0, files=[]); base.update(k)
    return page.evaluate(HARNESS, base)


def up(page, sprint="S25", by="Aditi", name="Sprint25.pdf", body=None, **k):
    return api(page, method="POST", url=f"/api/retro?sprint={sprint}&by={by}&name={name}", body=list(PDF if body is None else body), **k)


def test_api_lists_newest_first_and_ignores_other_files(page):
    files = [{"path": "retro/S24/1763000000000__Sumit__Sprint24_Retro.pdf", "at": 1763000000000}, {"path": "retro/S25/1766000000000__Aditi__Sprint25.pdf", "at": 1766000000000}, {"path": "retro/junk.txt", "at": 1766000000001}]
    r = api(page, files=files); assert r["code"] == 200 and [f["name"] for f in r["body"]["files"]] == ["Sprint25", "Sprint24_Retro"] and r["body"]["maxBytes"] == 5000000 and r["headers"]["Cache-Control"] == "no-store"
    assert [f["by"] for f in r["body"]["files"]] == ["Aditi", "Sumit"] and [f["sprint"] for f in r["body"]["files"]] == ["S25", "S24"]


def test_api_upload_saves_a_private_pdf_and_logs_it(page):
    r = up(page, name="Sprint 25 <final>.pdf"); assert r["code"] == 200 and r["body"]["state"] == "saved"
    put = [c for c in r["calls"] if c[0] == "put" and c[1].startswith("retro/")][0]; assert put[2]["access"] == "private" and put[2]["allowOverwrite"] is False and put[2]["contentType"] == "application/pdf"
    assert re.fullmatch(r"retro/S25/\d{13}__Aditi__Sprint 25 _final\.pdf", put[1]), put[1]
    assert any(p.startswith("retrolog/") and "__upload__Aditi__" in p for p in r["paths"]), "every upload is logged"


@pytest.mark.parametrize("kw,code,word", [
    (dict(origin="https://evil.example"), 403, None), (dict(origin=None), 403, None),
    (dict(by="Mallory"), 400, "name"), (dict(by=""), 400, "name"), (dict(sprint="S25; rm"), 400, "sprint"), (dict(sprint="25"), 400, "sprint"),
    (dict(body=[]), 400, "empty"), (dict(body=list(b"<html>nope</html>")), 400, "PDF"), (dict(body=dict(head=list(b"%PDF-"), fill=48, n=5 + 3_600_000)), 413, "5 MB")])
def test_api_refuses_bad_uploads(page, kw, code, word):
    r = up(page, **kw) if "body" not in kw else api(page, method="POST", url="/api/retro?sprint=S25&by=Aditi&name=a.pdf", body=kw["body"])
    assert r["code"] == code and not [p for p in r["paths"] if p.startswith("retro/")], r
    if word: assert word.lower() in json.dumps(r["body"]).lower()


def test_api_stops_after_sixty_uploads_and_deletes_in_a_day(page):
    r = up(page, logs=60); assert r["code"] == 429 and r["body"]["state"] == "limit"
    r = up(page, logs=59); assert r["code"] == 200


def test_api_delete_is_checked_and_logged(page):
    path = "retro/S24/1763000000000__Sumit__Sprint24_Retro.pdf"; files = [{"path": path, "at": 1763000000000}]
    r = api(page, method="DELETE", url="/api/retro?file=" + path.replace("/", "%2F") + "&by=Chetan", files=files); assert r["code"] == 403 and path in r["paths"] and "Sumit" in r["body"]["detail"], "only the person who added a file can delete it (SEC-N3)"
    r = api(page, method="DELETE", url="/api/retro?file=" + path.replace("/", "%2F") + "&by=Sumit", files=files); assert r["code"] == 200 and path not in r["paths"] and any("__delete__Sumit__" in p for p in r["paths"])
    for bad in ("retro/../retrolog/1.txt", "retro/S24/x.pdf", "other/file.pdf", ""):
        r = api(page, method="DELETE", url="/api/retro?file=" + bad.replace("/", "%2F") + "&by=Chetan", files=files); assert r["code"] == 400 and path in r["paths"], bad
    r = api(page, method="DELETE", url="/api/retro?file=" + path.replace("/", "%2F") + "&by=Nobody", files=files); assert r["code"] == 400 and path in r["paths"]
    r = api(page, method="DELETE", url="/api/retro?file=" + path.replace("/", "%2F") + "&by=Chetan", origin="https://evil.example", files=files); assert r["code"] == 403 and path in r["paths"]


def test_api_error_never_returns_the_inner_message(page):
    """SEC-N8 (23 Dec 2026): a failure answers with a fixed message; the detail stays in the server log."""
    r = page.evaluate(HARNESS.replace("list: async ({prefix}) =>", "list: async ({prefix}) => { throw new Error('vercel_blob_rw_SECRET /internal/path'); }, _list: async ({prefix}) =>"),
                      dict(src=SRC, origin=ALLOWED, method="GET", url="/api/retro?list=1", headers={}, body=None, now=0, logs=0, files=[]))
    assert r["code"] == 500 and "SECRET" not in json.dumps(r["body"]) and "internal" not in json.dumps(r["body"]) and r["body"]["state"] == "error"


def test_api_opens_a_pdf_for_the_team_only(page):
    path = "retro/S24/1763000000000__Sumit__Sprint24_Retro.pdf"; q = "/api/retro?file=" + path.replace("/", "%2F"); files = [{"path": path, "at": 1763000000000}]
    r = api(page, url=q, files=files, origin=None, headers={"sec-fetch-site": "same-origin"}); assert r["code"] == 200 and r["headers"]["Content-Type"] == "application/pdf" and "Sprint24_Retro.pdf" in r["headers"]["Content-Disposition"] and sum(r["chunks"]) == 5
    assert "inline" in r["headers"]["Content-Disposition"] and "frame-ancestors" in r["headers"]["Content-Security-Policy"] and ALLOWED in r["headers"]["Content-Security-Policy"]
    r = api(page, url=q + "&download=1", files=files, origin=None, headers={"sec-fetch-site": "same-origin"}); assert r["code"] == 200 and r["headers"]["Content-Disposition"].startswith("attachment") and "Sprint24_Retro.pdf" in r["headers"]["Content-Disposition"]
    r = api(page, url=q, files=files, origin=None, headers={"sec-fetch-site": "cross-site"}); assert r["code"] == 403
    r = api(page, url=q, files=files, origin=None, headers={"sec-fetch-site": "cross-site", "referer": ALLOWED + "/"}); assert r["code"] == 403, "a Referer header alone is not enough any more (SEC-N3)"
    r = api(page, url=q, files=files, origin=None, headers={"sec-fetch-site": "none"}); assert r["code"] == 403, "a typed address (Sec-Fetch-Site none) is not enough any more"
    r = api(page, url="/api/retro?list=1", files=files, origin=None, headers={"referer": ALLOWED + "/"}); assert r["code"] == 403
    r = api(page, url="/api/retro?file=retro%2FS24%2Fmissing.pdf", origin=ALLOWED); assert r["code"] == 400
    r = api(page, url="/api/retro?file=" + "retro/S24/1763000000001__Sumit__Gone.pdf".replace("/", "%2F"), origin=ALLOWED); assert r["code"] == 404


def test_the_page_is_for_reading_earlier_retrospectives_and_adding_is_secondary(ctx_factory, mock):
    svc = Service([F("S24", "Sumit", "Sprint24_Retro", "2026-11-24T10:00:00.000Z")]); pg, svc = open_retro(ctx_factory, mock, svc)
    t = pg.locator("#v-retro").inner_text().lower()
    assert "read the retrospectives of earlier sprints" not in t and "add a retrospective" in t      # 27 Dec 2026: the intro sentence is cut
    assert "upload" not in t and "product manager" not in t and " pm feature" not in t, "the wording never calls it an upload feature or a feature for one person"
    assert pg.locator("#rtlist").bounding_box()["y"] < pg.locator("#rtup").bounding_box()["y"], "the files come first, the add form after them"
    pg.evaluate("tab = 'retro'; show()"); assert [g for g in pg.evaluate("GUIDE.filter(g => g.tab === 'retro').map(g => g.t + ' ' + g.x)")] and "upload" not in " ".join(pg.evaluate("GUIDE.filter(g => g.tab === 'retro').map(g => g.t + ' ' + g.x)")).lower()


def test_a_file_over_3_mb_is_sent_in_parts_and_added_as_one_file(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.select_option("#rtsp", "S24")
    pg.set_input_files("#rtfile", pdf("Big_Retro.pdf", b"%PDF-" + b"0" * 4_200_000)); pg.wait_for_selector("#rtgo:enabled", timeout=6000)
    pg.click("#rtgo"); who(pg, "Aditi"); pg.wait_for_function("document.querySelector('#rtlist table')")
    assert [(p[1], p[2], p[3]) for p in svc.parts] == [(1, 2, 3_000_000), (2, 2, 1_200_005)] and len({p[0] for p in svc.parts}) == 1, svc.parts
    assert "Big_Retro.pdf" in pg.locator("#rtt-S24").inner_text() and "4.2 MB" in pg.locator("#rtt-S24").inner_text() and "Retrospective added" in pg.locator("#toasts").inner_text() and pg.locator("#rtmsg").inner_text() == ""


def test_a_small_file_is_sent_in_one_request(ctx_factory, mock):
    pg, svc = open_retro(ctx_factory, mock); pg.set_input_files("#rtfile", pdf()); pg.click("#rtgo"); who(pg, "Aditi"); pg.wait_for_function("document.querySelector('#rtlist table')")
    assert svc.parts == [] and len([c for c in svc.calls if c[0] == "POST"]) == 1


PART = "/api/retro?sprint=S25&by=Aditi&name=Big.pdf&id=abcdefgh1234&part={}&of={}"


def post_part(page, i, of, body, **k):
    return api(page, method="POST", url=PART.format(i, of), body=list(body), **k)


def test_api_puts_the_parts_of_a_big_file_together_and_removes_them(page):
    a, b = PDF, b"y" * 3000
    r = api(page, method="POST", url=PART.format(1, 2), body=list(a), more=[dict(method="POST", url=PART.format(2, 2), body=list(b))])
    assert r["code"] == 200 and r["body"] == {"state": "part", "part": 1} and "retro-tmp/abcdefgh1234/1" in r["paths"]
    last = r["more"][0]; assert last["code"] == 200 and last["body"]["state"] == "saved" and last["body"]["file"]["size"] == len(a) + len(b)
    final = [p for p in last["paths"] if p.startswith("retro/S25/")]; assert len(final) == 1 and last["stored"][final[0]] == len(a) + len(b), "one file with every byte"
    assert not [p for p in last["paths"] if p.startswith("retro-tmp/")], "the parts are removed"


@pytest.mark.parametrize("url,code", [
    ("/api/retro?sprint=S25&by=Aditi&name=a.pdf&id=abcdefgh1234&part=3&of=2", 400), ("/api/retro?sprint=S25&by=Aditi&name=a.pdf&id=abcdefgh1234&part=1&of=9", 400), ("/api/retro?sprint=S25&by=Aditi&name=a.pdf&id=../x&part=1&of=2", 400),
    ("/api/retro?sprint=S25&by=Aditi&name=a.pdf&part=1&of=2", 400)])
def test_api_refuses_bad_part_requests(page, url, code):
    r = api(page, method="POST", url=url, body=list(PDF)); assert r["code"] == code and not [p for p in r["paths"] if p.startswith("retro/")]


def test_api_refuses_when_a_part_is_missing_or_the_total_is_over_5_mb(page):
    r = post_part(page, 2, 2, PDF); assert r["code"] == 400 and "missing" in json.dumps(r["body"]).lower() and not [p for p in r["paths"] if p.startswith("retro/")]
    big = b"z" * 3_400_000
    r = api(page, method="POST", url=PART.format(1, 2), body=dict(head=list(PDF), fill=122, n=len(PDF) + len(big)), more=[dict(method="POST", url=PART.format(2, 2), body=dict(head=[], fill=122, n=len(big)))])
    assert r["more"][0]["code"] == 413 and "5 MB" in json.dumps(r["more"][0]["body"]) and not [p for p in r["more"][0]["paths"] if p.startswith("retro/S25")], "6.8 MB in total is refused"
    r = api(page, method="POST", url=PART.format(1, 2), body=list(b"<html>" * 10), more=[dict(method="POST", url=PART.format(2, 2), body=list(b"x" * 10))])
    assert r["more"][0]["code"] == 400 and "PDF" in json.dumps(r["more"][0]["body"]), "the joined file must still be a PDF"


def test_api_removes_the_leftover_parts_of_old_unfinished_uploads(page):
    r = post_part(page, 1, 2, PDF, tmp=[{"path": "retro-tmp/oldoldold123/1", "age": 2 * 3600 * 1000}, {"path": "retro-tmp/fresh1234567/1", "age": 1000}])
    assert r["code"] == 200 and "retro-tmp/oldoldold123/1" not in r["paths"] and "retro-tmp/fresh1234567/1" in r["paths"]
