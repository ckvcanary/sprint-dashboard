"""Audit of Chetan's "latest bugs.pdf" (25 Dec 2026) against the build of 26 Dec 2026 night. See state/pdf-audit-latestbugs-26dec.md.
One test per item that is FIXED and checkable by code; items that PERSIST are xfail(strict=True) with the reason (they flip to a failure
the day they are fixed, so the marker must then be removed).  Reads the built index.html and the real data/ files; does not build."""
import json, pathlib, re, shutil, sys, tempfile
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
    c = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d');localStorage.setItem('sd_theme','dark')")
    p = c.new_page(); p.set_default_timeout(12000)
    p.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); p.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    p.goto(m.url + "/index.html"); p.wait_for_function("D.stories.length > 0")
    yield p
    c.close(); m.srv.shutdown()


def go(pg, t): pg.click(f'[data-tab="{t}"]'); pg.wait_for_timeout(350)
def text(pg): return pg.evaluate("document.body.innerText")


# ---- FIXED
def test_01_refresh_card_is_the_simple_one(pg):          # p1
    assert pg.evaluate("document.querySelector('.rfcard #rfval').innerText.length < 40 && !document.querySelector('.rfcard').innerText.match(/Verified pull|next/i)")

def test_02_no_no_subtasks_tag_on_scrum(pg):             # p1
    go(pg, "people"); pg.click("text=Expand all"); assert not re.search(r"no sub-?tasks", pg.evaluate("document.querySelector('#v-people').innerText"), re.I)

def test_08_09_10_board_check_strip_gone_and_capture_rule_is_defined(pg):   # p3
    go(pg, "backlog"); t = text(pg); assert "Board check" not in t and "not remembered" not in t
    assert "Never compared" in HTML and "What counts as backlog" in HTML and "Nothing is compared with an earlier pull" in HTML

def test_13_reason_tag_and_add_a_reason(pg):             # p4
    go(pg, "backlog"); pg.click("#v-backlog tbody tr >> nth=0"); t = pg.evaluate("document.querySelector('#v-backlog').innerText")
    assert "Reason not recorded" in t and "Add a reason" in t and (ROOT / "api" / "backlog-note.js").exists()

def test_14_capacity_working_prints_each_label_once(pg):  # p5
    go(pg, "cap"); pg.click("#v-cap tbody tr >> nth=0"); pg.evaluate("document.querySelectorAll('#v-cap details').forEach(d=>d.open=true)")
    dup = pg.evaluate("(()=>{const c={},w=document.createTreeWalker(document.querySelector('#v-cap .mp'),NodeFilter.SHOW_TEXT);while(w.nextNode()){const t=w.currentNode.textContent.replace(/\\s+/g,' ').trim();if(t.length>5&&w.currentNode.parentElement.offsetParent)c[t]=(c[t]||0)+1}return Object.entries(c).filter(e=>e[1]>1)})()")
    assert not dup, dup

def test_15_16_burndown_overall_success_card_is_one_line_without_earlier_sprints(pg):   # p6
    go(pg, "bd"); r = pg.evaluate("(()=>{const e=[...document.querySelectorAll('#v-bd *')].find(x=>x.children.length==0&&/closed \\/ \\d+ committed/.test(x.textContent)); return [e.textContent, e.getBoundingClientRect().height]})()")
    assert "Earlier" not in pg.evaluate("document.querySelector('#v-bd').innerText") and r[1] < 24

def test_17_no_12_hour_flag_in_time_logging(pg):         # p6
    go(pg, "tlog"); big = pg.evaluate("[...document.querySelectorAll('#v-tlog .dgc')].filter(c=>parseFloat(c.innerText)>12).map(c=>[c.innerText,c.className])")
    assert big and not any("chk" in c[1] for c in big), big      # Nikita 17 h and 22 h are shown without the flag

def test_18_hover_text_says_exactly_what_the_day_end_means():   # p7
    assert "after every log dated up to " in HTML and ", India time" in HTML

def test_19_selected_day_stays_light_green_and_hover_is_blue(pg):   # p7
    go(pg, "bd"); pg.click("[data-bdview=person]"); pg.wait_for_selector("#cw svg"); pg.query_selector("#cw svg").scroll_into_view_if_needed()
    b = pg.query_selector("#cw svg").bounding_box(); y = b["y"] + b["height"] / 2
    pg.mouse.click(b["x"] + b["width"] * .4, y); pg.mouse.move(b["x"] + b["width"] * .75, y); pg.wait_for_timeout(250)
    f = pg.evaluate("[getComputedStyle(document.getElementById('guidepin')).fill, document.getElementById('guidepin').getAttribute('visibility'), getComputedStyle(document.getElementById('guide')).fill]")
    assert f[1] == "visible" and f[0] == "rgb(95, 209, 148)" and f[2] == "rgb(130, 177, 255)", f

def test_20_time_logging_has_one_filter_button(pg):      # p8
    go(pg, "tlog"); assert pg.locator("#cvfb").count() == 1 and pg.locator("#v-tlog select:visible").count() == 0

def test_22_no_outside_india_team_wording_and_no_epic_4110_row(pg):   # p8
    for t in ("people", "tlog", "docs", "pts", "backlog"):
        go(pg, t); assert "Outside the India" not in text(pg)
    for t in ("tlog", "docs", "pts"):
        go(pg, t); assert "PROD-4110" not in text(pg)

def test_24_leave_selects_range_on_calendar_no_from_to(pg):   # p9
    go(pg, "leave"); assert pg.locator("#v-leave input[type=date]").count() == 0 and "From" not in pg.evaluate("[...document.querySelectorAll('#v-leave label, #v-leave .lbl')].map(e=>e.innerText).join(' ')") and "Click the first day of the leave, then the last day" in HTML

def test_26_28_31_documents_and_points_use_one_filter_button(pg):   # p10, p12, p13
    for t in ("docs", "pts"):
        go(pg, t); assert pg.locator("#cvfb").count() == 1 and pg.locator(f"#v-{t} select:visible").count() == 0
    go(pg, "docs"); pg.click("#cvfb"); forms = pg.evaluate("[...document.querySelectorAll('#cvform option')].map(o=>o.text)")
    assert {"Attachment", "Description link", "Comment link", "Remote link", "On a sub-task"} <= set(forms)

def test_32_check_label_and_its_i_button_share_a_line(pg):    # p13
    go(pg, "pts"); dy = pg.evaluate("(()=>{const th=[...document.querySelectorAll('#v-pts th')].find(t=>/check/i.test(t.innerText)),i=th.querySelector('.ibtn'),r=document.createRange(),n=[...th.childNodes].find(x=>x.nodeType==3&&x.textContent.trim());r.selectNodeContents(n);const a=r.getBoundingClientRect(),c=i.getBoundingClientRect();return Math.abs((a.top+a.bottom)/2-(c.top+c.bottom)/2)})()")
    assert dy <= 3, dy

def test_34_generated_file_name_ends_with_date_and_time():   # p14
    assert 'strftime("%Y%m%d_%H%M")' in (ROOT / "scripts" / "retro_pdf.py").read_text()

def test_37_adding_progress_never_jumps_to_99(pg):       # p15
    v = pg.evaluate("""new Promise(res=>{const a=[];const sb=smoothBar({cap:100,rate:30,from:0,target:()=>7,paint:v=>a.push(v)}).start();setTimeout(()=>{sb.stop();res(Math.max(...a))},1800)})""")
    assert v <= 7.01

def test_38_same_file_name_is_blocked():                 # p16
    assert "is already in the list. Rename the file" in HTML

def test_39_pull_log_says_cron_job_started_it_and_github_ran_it(pg):   # p16
    go(pg, "log"); t = text(pg); assert "Started by cron-job.org timer" in t and "Ran on GitHub Actions" in t
    assert "Ran on Vercel" in HTML or "on Vercel" in HTML

def test_dropdown_focus_is_neutral_not_blue(pg):         # p11/p12 blue focus border on Person
    go(pg, "docs"); pg.click("#cvfb"); pg.focus("#cvwho"); pg.keyboard.press("Tab"); pg.keyboard.press("Shift+Tab")
    b = pg.evaluate("(()=>{const c=getComputedStyle(document.getElementById('cvwho'));return [c.borderColor,c.outlineColor]})()")
    assert all(not re.search(r"\((\d+), (\d+), (\d+)\)", x) or (lambda m: not (int(m[2]) > int(m[0]) + 60))(re.search(r"\((\d+), (\d+), (\d+)\)", x).groups()) for x in b), b


# ---- PERSISTS or PARTIAL (strict xfail: each one must fail today)
@pytest.mark.xfail(strict=True, reason="p2 items 4-7: a sub-task moved on its own while its story stays in a sprint (PROD-4207, PROD-4226, PROD-4199) is in neither backlog.json nor shown in Backlog")
def test_04_sub_task_only_moves_are_captured():
    s = (ROOT / "data" / "backlog.json").read_text()
    assert all(k in s for k in ("PROD-4207", "PROD-4226", "PROD-4199"))

@pytest.mark.xfail(strict=True, reason="p8 item 21: Time logging and Story points cards still carry sub-labels ('Have an estimate, no hours logged', 'no estimate, no points or different') and no (i) button; the owner asked for (i) buttons instead")
def test_21_cards_use_i_buttons_not_label_lines(pg):
    for t, sel in (("tlog", "#v-tlog .pplstats > *"), ("pts", "#v-pts .pplstats > *")):
        go(pg, t); assert pg.evaluate("s=>[...document.querySelectorAll(s)].every(e=>e.querySelector('.ibtn'))", sel)

@pytest.mark.xfail(strict=True, reason="p12 item 29: Technical documents has an (i) only on DOCUMENT; WHERE has none and there is no STATUS column/(i) although the owner asked for status, document and where")
def test_29_status_document_and_where_have_i_buttons(pg):
    go(pg, "docs"); heads = pg.evaluate("[...document.querySelectorAll('#v-docs thead')][0].querySelectorAll('th')"
                                       " && [...document.querySelectorAll('#v-docs thead')][0].innerText")
    ok = pg.evaluate("['STATUS','DOCUMENT','WHERE'].every(n=>[...document.querySelector('#v-docs thead').querySelectorAll('th')].some(t=>t.innerText.trim().toUpperCase().startsWith(n)&&t.querySelector('.ibtn')))")
    assert ok

@pytest.mark.xfail(strict=True, reason="p9 item 25: Leave mode buttons (Full day / Half day / Choose hours) are 30 px tall next to 40 px selects and buttons")
def test_25_leave_controls_share_one_height(pg):
    go(pg, "leave"); h = pg.evaluate("[...document.querySelectorAll('#v-leave button, #v-leave select')].filter(e=>e.offsetParent&&!e.closest('.cal')&&!e.closest('.tmwrap')&&!/^[‹›]$/.test(e.innerText.trim())&&!/Full screen/.test(e.innerText)).map(e=>Math.round(e.getBoundingClientRect().height))")
    assert max(h) - min(h) <= 2, h

@pytest.mark.xfail(strict=True, reason="p4 item 12: clicking a Backlog user story row only expands an inline panel; it does not open the ticket panel like other tables")
def test_12_backlog_row_click_opens_the_ticket_panel(pg):
    go(pg, "backlog"); pg.click("#v-backlog tbody tr >> nth=0"); pg.wait_for_timeout(300)
    assert pg.evaluate("!!document.querySelector('#tp.on, #tpanel.on, .tdrawer.on, #drawer.on, aside.on')")

@pytest.mark.xfail(strict=True, reason="p17 item 40: How it works is still the hero + seven-step motion page, not the simple earlier page; about 1,500 px of blank space follows step 1 at 1440 px")
def test_40_how_it_works_is_simple(pg):
    go(pg, "how"); assert pg.evaluate("document.querySelector('#v-how').scrollHeight") < 1800


@pytest.mark.xfail(strict=True, reason="p6 item 17 leftover: the legend line shown under the daily grid for a leave-day log still says 'more than 12 h logged in one day', wording of the removed flag")
def test_17b_legend_no_longer_mentions_12_hours():
    assert "more than 12 h logged in one day" not in HTML
