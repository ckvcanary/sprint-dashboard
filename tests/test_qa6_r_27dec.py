"""27 Dec 2026 (Chetan's Backlog review): no statement strip (its facts head the Filter popover), a What moved filter, Notion-style neutral rows
(no accent bars, grey tags with only blue, green and amber), aligned columns, a designed Reason property with an inline editor, and the (i) Formula as a code block."""
import pathlib, shutil, sys, tempfile
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver
from conftest import ROOT

pytestmark = pytest.mark.guard
HTML = (ROOT / "index.html").read_text()


@pytest.fixture(scope="module")
def pg(browser):
    s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pr)
    (s / "index.html").write_text(HTML); m = mockserver.Mock(s, pr); m.reset()
    c = browser.new_context(viewport={"width": 1440, "height": 900})
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d')")
    p = c.new_page(); p.set_default_timeout(12000)
    p.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); p.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    p.goto(m.url + "/index.html"); p.wait_for_function("D.stories.length > 0")
    yield p
    c.close(); m.srv.shutdown()


FAKE = """BK = {asOf:'2026-12-26T14:35:00Z', from:20, sprints:{'25':'closed','26':'active'}, items:[
 {k:'PROD-9001',t:'Story moved out whole',ty:'Story',ep:null,epT:'',a:'Nikita',sp:3,s:'Backlog',cr:'2026-12-01',lab:[],left:26,leftOn:'2026-12-21',now:[],tasks:[{k:'PROD-9002',t:'Open task one',a:'Nikita',s:'In Testing',h:4,l:1,r:3}],nt:1,eo:4,lg:1,rem:3},
 {k:'PROD-9010',t:'Holder story with moved tasks',ty:'Story',ep:null,epT:'',a:'Sumit',sp:null,s:'Backlog',cr:'2026-12-02',lab:[],left:25,leftOn:'2026-12-12',now:[],tasks:[{k:'PROD-9011',t:'Moved in task',a:'Sumit',s:'On-Hold',h:0,l:0,r:0,mv:{from:'PROD-9000',on:'2026-12-12'}},{k:'PROD-9012',t:'Technical task',a:'Sumit',s:'Technical Review',h:2,l:0,r:2}],nt:2,eo:0,lg:0,rem:2},
 {k:'PROD-9020',t:'Story back in a sprint',ty:'Story',ep:null,epT:'',a:'Aditi',sp:5,s:'In Progress',cr:'2026-12-03',lab:[],left:25,leftOn:'2026-12-12',now:[27],tasks:[{k:'PROD-9021',t:'Task A',a:'Aditi',s:'Done',h:1,l:0,r:1}],nt:1,eo:1,lg:0,rem:1}],
 outTasks:[]}; renderBacklog();"""


def go(pg):
    pg.click('[data-tab="backlog"]'); pg.evaluate("bkClearAll(); bkPop = false; bkQ = ''; bkOpen.clear(); bkEdit = ''"); pg.evaluate(FAKE); pg.wait_for_timeout(250)


def keys(pg): return pg.evaluate("[...document.querySelectorAll('#bkres tr.bkrow')].map(r=>r.dataset.bkr)")


def test_no_statement_strip_and_facts_sit_in_the_filter(pg):
    go(pg)
    assert pg.locator("#v-backlog .bchk").count() == 0
    assert pg.locator("#bkpop #bchk").count() == 1 and pg.locator("#bkpop").is_hidden()
    pg.click("#bkfb"); assert pg.locator("#bkpop").is_visible()
    f = pg.inner_text("#bkpop .bkfacts")
    assert "Work that left a sprint unfinished" in f and "1 task was moved in from another story" in f and "Updated" in f


def test_what_moved_filter_picks_the_right_rows_and_shows_chip_and_badge(pg):
    go(pg); assert keys(pg) == ["PROD-9020", "PROD-9010", "PROD-9001"] or set(keys(pg)) == {"PROD-9001", "PROD-9010", "PROD-9020"}
    pg.click("#bkfb"); pg.select_option("#bkwhat", "tasks"); pg.wait_for_timeout(150)
    assert keys(pg) == ["PROD-9010"]
    assert pg.locator("#bkpop").is_visible()                                   # the popover stays open while choosing
    assert pg.inner_text("#bkfb .cvfn") == "1" and "Show" in pg.inner_text("#bkchips") and "Sub-tasks moved" in pg.inner_text("#bkchips")
    pg.select_option("#bkwhat", "stories"); pg.wait_for_timeout(150)
    assert set(keys(pg)) == {"PROD-9001", "PROD-9020"}
    pg.select_option("#bksp", "26"); pg.wait_for_timeout(150)
    assert keys(pg) == ["PROD-9001"] and pg.inner_text("#bkfb .cvfn") == "2"
    pg.dispatch_event('[data-bkx="what"]', "click")      # the open popover covers the chips row, so the click is sent to the chip itself; pg.wait_for_timeout(150)
    assert keys(pg) == ["PROD-9001"] and pg.inner_text("#bkfb .cvfn") == "1"      # sprint 26 filter remains
    assert pg.locator("#bkpop").is_visible()                                    # removing a chip leaves the popover as it was
    pg.click("[data-bkclearall]"); pg.wait_for_timeout(150)
    assert len(keys(pg)) == 3 and pg.locator("#bkfb .cvfn").is_hidden()
    pg.click("#bkdone"); assert pg.locator("#bkpop").is_hidden()


def test_escape_and_outside_click_close_the_filter(pg):
    go(pg); pg.click("#bkfb"); pg.keyboard.press("Escape"); assert pg.locator("#bkpop").is_hidden()
    pg.click("#bkfb"); pg.click("#v-backlog h2.pgtitle"); assert pg.locator("#bkpop").is_hidden()


def test_rows_are_neutral_no_accent_bars_and_few_tag_colours(pg):
    go(pg)
    pg.evaluate("bkOpen.add('PROD-9010'); renderBacklog()"); pg.wait_for_timeout(200)
    bars = pg.evaluate("""[...document.querySelectorAll('#v-backlog tr.bkrow>td:first-child, #v-backlog tr.bktask>td:first-child')].map(td=>{const c=getComputedStyle(td),b=getComputedStyle(td,'::before');return [c.boxShadow,b.content,b.display]})""")
    assert bars and all(x[1] in ("none", "normal") for x in bars) and all(x[0] == "none" or "3px 0px 0px 0px inset" in x[0] for x in bars), bars      # 27 Dec: level colours (story green, task blue) are one 3 px edge, nothing else
    assert pg.evaluate("getComputedStyle(document.querySelector('#v-backlog .bkh')).borderLeftWidth") == "0px"
    tones = set(pg.evaluate("[...document.querySelectorAll('#v-backlog .bst')].map(e=>[...e.classList].find(c=>c.startsWith('tn-'))||'plain')"))
    assert tones <= {"tn-plan", "tn-prog", "tn-done", "tn-hold", "plain", "pl"}, tones
    for st, cls in [("Technical Review", "tn-plan"), ("In Documentation", "tn-plan"), ("In Testing", "tn-prog"), ("On-Hold", "tn-hold"), ("Done", "tn-done"), ("Backlog", "tn-plan")]:
        assert pg.evaluate("stTone(%r)" % st) == cls, st
    assert not pg.evaluate("[...document.querySelectorAll('#v-backlog .bst')].some(e=>getComputedStyle(e).borderStyle==='dashed')")
    assert pg.locator("#v-backlog .bkne").count() == 0


def test_no_estimate_is_plain_muted_text_and_columns_align(pg):
    go(pg); pg.evaluate("bkOpen.add('PROD-9010'); renderBacklog()"); pg.wait_for_timeout(200)
    assert pg.locator("#v-backlog .bknoe").count() >= 1
    s = pg.evaluate("(()=>{const e=document.querySelector('#v-backlog .bknoe');const c=getComputedStyle(e);return [c.borderStyle,c.backgroundColor]})()")
    assert s[0] == "none" and s[1] == "rgba(0, 0, 0, 0)"
    # every body cell of a row starts on the same top; numbers are right-aligned
    r = pg.evaluate("""[...document.querySelectorAll('#bkres tr.bkrow')].map(tr=>[...tr.children].map(td=>{const r=document.createRange();r.selectNodeContents(td);const b=r.getClientRects()[0];return Math.round(b?b.top-tr.getBoundingClientRect().top:0)}))""")
    assert all(max(x) - min(x) <= 2 for x in r), r
    al = pg.evaluate("[...document.querySelectorAll('#bkres tr.bkrow td.n')].map(td=>getComputedStyle(td).textAlign)")
    assert al and set(al) == {"right"}


def test_opened_row_is_a_property_list_with_a_designed_reason_area(pg):
    go(pg); pg.evaluate("bkOpen.add('PROD-9001'); renderBacklog()"); pg.wait_for_timeout(200)
    d = pg.locator("tr.bkmeta .bkdl")
    labels = d.locator("dt").all_inner_texts(); assert labels[:4] == ["Ticket", "User story", "Status", "Story points"] and "Reason" in labels
    assert "No reason recorded yet" in pg.inner_text("tr.bkmeta") and "Reason not recorded" not in pg.inner_text("#v-backlog")
    bg = pg.evaluate("getComputedStyle(document.querySelector('tr.bkmeta>td')).backgroundColor")
    assert bg.startswith("rgb") and abs(int(bg[4:].split(",")[0]) - int(bg[4:].split(",")[2].strip(") "))) <= 14, bg      # neutral, not a navy or blue tint
    pg.click('tr.bkmeta [data-bkedit="PROD-9001"]'); pg.wait_for_selector("#bkedt")
    for sel in ("#bkedt", "#bkedwho", "[data-bkedsave]", "[data-bkedcancel]"): assert pg.locator(sel).is_visible()
    assert "Saved as" in pg.inner_text("#bkas") or "No name" in pg.inner_text("#bkas")
    assert pg.evaluate("document.querySelector('#bkedt').getBoundingClientRect().top") > pg.evaluate("document.querySelector('.bked label').getBoundingClientRect().bottom") - 2      # label above the box, not beside it
    pg.fill("#bkedt", "Ab"); pg.click("[data-bkedsave]"); assert "name" in pg.locator("#toasts").inner_text().lower()
    pg.click("[data-bkedcancel]"); assert pg.locator("#bkedt").count() == 0 and "No reason recorded yet" in pg.inner_text("tr.bkmeta")


def test_recorded_reason_shows_as_text_with_a_muted_source(pg):
    go(pg); pg.evaluate("BKN['PROD-9001']={S26:'The team focused on CADC support.'}; bkOpen.add('PROD-9001'); renderBacklog()"); pg.wait_for_timeout(200)
    t = pg.inner_text("tr.bkmeta"); assert "The team focused on CADC support." in t and "Why it left" not in t and "Edit reason" in t and "No reason recorded yet" not in t
    pg.evaluate("delete BKN['PROD-9001']; renderBacklog()")


def test_formula_is_a_code_block_on_every_page_with_the_same_text(pg):
    out = pg.evaluate("""(()=>{const r=[];for(const k of Object.keys(TT)){const d=TT[k];if(!(d.rows||[]).some(x=>x[1]==='Formula'))continue;const h=document.createElement('div');h.innerHTML=ttHtml(d,null);const f=[...h.querySelectorAll('.tpf')].map(e=>e.textContent);const raw=d.rows.filter(x=>x[1]==='Formula').map(x=>x[2]);r.push([k,JSON.stringify(f)===JSON.stringify(raw)])}return r})()""")
    assert len(out) > 20 and all(x[1] for x in out), [x for x in out if not x[1]]
    pg.click('[data-tab="backlog"]'); pg.evaluate("document.querySelector('#v-backlog [data-tip=\"@bkin\"]').focus()"); pg.wait_for_timeout(300)
    box = pg.locator("#gtip .tpf")
    assert box.count() == 1 and box.locator(".ftk").count() == 0 and "(stories listed)" in box.inner_text()
    st = box.evaluate("e=>{const c=getComputedStyle(e);return [c.fontFamily,c.borderRadius,c.backgroundColor]}")
    assert "monospace" in st[0] and st[1] == "6px"
    assert pg.locator("#gtip table.ttmt").count() == 1 and pg.locator("#gtip table.ttmt tr").first.locator("td").count() == 2
