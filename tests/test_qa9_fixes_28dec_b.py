"""28 Dec 2026, fixes for the QA 9 functional findings (state/qa9-functional-28dec.md), second batch.
 - P2-B  Time logging, Per person: the tiles are the person's own share (as Capacity and Burndown), the (i) says so, the Excel note repeats it
 - P3-A  Burndown Excel holds the Logging pace table as a second block; an empty Per person page says "No rows to download."
 - P3-B  Esc closes an open math panel however it was opened
 - P3-C  Esc on the Backlog reason editor returns focus to Add reason / Edit reason
 - P3-D  the sprint dropdown is a combobox with a listbox: arrows, Home, End, Enter, aria-expanded, aria-activedescendant
 - P3-F  Scrum says No estimate, never 0 h
 - P3-G  Leave after the sprint ends states its rule and window
 - P3-H  Burndown Everyone names the difference from Scrum
 - P3-I  the funnel says Committed so far while the sprint runs
 - P3-J  a failed Retrospectives list is a toast"""
import json, pathlib, sys, re
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_excel_download_28dec import rich, visit, download, read_xlsx
from test_ui_roles_25dec import go

pytestmark = pytest.mark.guard
ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "template.html").read_text()


# ------------------------------------------------------------------ P2-B
def test_time_logging_tiles_for_a_person_are_their_own_share_and_match_capacity(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "cap"); pg.wait_for_timeout(250)
    rows = pg.evaluate("() => MATH.cap.rows.filter(r => r.h > 0).map(r => [r.n, r.h, r.lg])"); assert rows
    for n, h, lg in rows[:3]:
        pg.evaluate("w => { covSt.who = w; }", n); go(pg, "tlog"); pg.wait_for_timeout(200)
        txt = pg.inner_text("#covtiles")
        t1 = txt.replace("\n", " "); fh, fl = pg.evaluate("([a, b]) => [f1(a), f1(b)]", [h, lg])
        assert f"ESTIMATEi {fh} h" in t1.upper().replace("ESTIMATEI", "ESTIMATEi") or f"{fh} h" in t1, (n, h, lg, txt)
        assert f"LOGGEDi {fl} h" in t1.replace("LOGGED I", "LOGGEDi") or f"{fl} h LOGGED" in t1.upper() or f"{fl} h" in t1, (n, h, lg, txt)
        share = pg.evaluate("w => tlOwnShare(selOne, w)", n); assert abs(share["h"] - h) < 1e-6 and abs(share["lg"] - lg) < 1e-6
        go(pg, "cap")
    pg.evaluate("covSt.who = 'Everyone'")


def test_person_tile_info_and_excel_note_name_the_basis(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "cap"); pg.wait_for_timeout(200)
    n = pg.evaluate("MATH.cap.rows.filter(r => r.h > 0)[0].n"); pg.evaluate("w => { covSt.who = w; }", n); visit(pg, "tlog")
    assert pg.evaluate("TT.cvtestp.p.includes('own sub-tasks') && TT.cvtlogp.p.includes('colleague')")
    m = pg.evaluate("xlModel('tlog')"); assert "own share" in m["note"] and n in m["note"]
    pg.evaluate("covSt.who = 'Everyone'"); assert "own share" not in pg.evaluate("xlModel('tlog')")["note"] if pg.evaluate("tab") == "tlog" else True


# ------------------------------------------------------------------ P3-A
def test_burndown_excel_has_the_logging_pace_table_as_a_second_block(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "bd"); pg.evaluate("bdView = 'person'; bdWho = 'Team'; renderBd();"); pg.wait_for_selector(".xlbtn", state="attached"); pg.wait_for_timeout(300)
    name, data = download(pg); rows, sh, z = read_xlsx(data)
    flat = {k: v for k, v in rows.items()}
    title = [k for k, v in flat.items() if v and v[0] == "Logging pace"]; assert len(title) == 1, flat
    hdr = flat[title[0] + 1]; assert hdr[0] == "Name" and any("Logged" in str(x) for x in hdr if x) and any("Flag" == x for x in hdr)
    block = []
    k = title[0] + 2
    while k in flat: block.append(flat[k]); k += 1
    assert block and any(r[0] == "Everyone" for r in block), block
    assert min(flat) == 1 and sh.find("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}autoFilter").get("ref").startswith("A5:")


def test_empty_burndown_download_reason_is_right_for_each_view(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "bd")
    pg.evaluate("bdView = 'overall'; renderBd();"); assert "Choose Per person" in pg.evaluate("XL_PAGES.bd.get().reason")
    pg.evaluate("bdView = 'person'; renderBd(); document.querySelector('#tplan')?.remove();"); assert pg.evaluate("XL_PAGES.bd.get().reason") == "No rows to download."


# ------------------------------------------------------------------ P3-B / P3-C
def test_escape_closes_a_math_panel_opened_with_the_mouse(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "cap"); pg.wait_for_timeout(250)
    pg.locator("#v-cap tr.mrow").first.click(); pg.wait_for_timeout(200); assert pg.locator("#v-cap tr.mathrow").count() == 1
    pg.evaluate("document.activeElement && document.activeElement.blur()"); pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    assert pg.locator("#v-cap tr.mathrow").count() == 0 and pg.evaluate("document.activeElement.classList.contains('mbtn')")


def test_escape_in_the_backlog_reason_editor_returns_to_the_edit_button():
    js = SRC[SRC.index("data-bkedcancel]')) {"):][:600]
    assert "back.focus" in js and "data-bkedit" in js


# ------------------------------------------------------------------ P3-D
def test_sprint_dropdown_is_a_combobox_with_a_listbox(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "cap"); pg.wait_for_timeout(200)
    assert pg.get_attribute("#ddbtn", "aria-expanded") == "false"
    pg.focus("#ddbtn"); pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(150)
    assert pg.get_attribute("#ddbtn", "aria-expanded") == "true" and pg.get_attribute("#ddsearch", "aria-expanded") == "true"
    assert pg.get_attribute("#ddsearch", "role") == "combobox" and pg.get_attribute("#ddlist", "role") == "listbox"
    assert pg.evaluate("[...document.querySelectorAll('.ddopt')].every(o => o.getAttribute('role') === 'option' && o.id)")
    cur = pg.evaluate("selOne"); ids = pg.evaluate("[...document.querySelectorAll('.ddopt')].map(o => o.id)")
    pg.keyboard.press("End"); assert pg.get_attribute("#ddsearch", "aria-activedescendant") == ids[-1]
    pg.keyboard.press("Home"); assert pg.get_attribute("#ddsearch", "aria-activedescendant") == ids[0]
    pg.keyboard.press("ArrowDown"); assert pg.get_attribute("#ddsearch", "aria-activedescendant") == ids[1]
    pg.keyboard.press("Enter"); pg.wait_for_timeout(250)
    assert pg.evaluate("selOne") == "S" + ids[1].split("S")[-1] or pg.evaluate("selOne") != cur
    assert pg.evaluate("document.getElementById('ddpop').hidden") and pg.get_attribute("#ddbtn", "aria-expanded") == "false"
    pg.focus("#ddbtn"); pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(100); pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
    assert pg.evaluate("document.getElementById('ddpop').hidden")


# ------------------------------------------------------------------ P3-F
def test_scrum_says_no_estimate_not_zero_hours(ctx_factory, mock):
    pg = rich(ctx_factory, mock, 1440, "light"); go(pg, "people"); pg.wait_for_timeout(250)
    assert pg.evaluate("hasH(0)") == "No estimate" and pg.evaluate("hasH(2.5)") == "2.5 h"
    pg.evaluate("pplAll = true; pplView = 'tree'; renderPeople();"); pg.wait_for_timeout(250)
    assert not re.search(r"(^|\s)0 h(\s|$)", pg.inner_text("#v-people"))


# ------------------------------------------------------------------ P3-G / P3-H / P3-I
def test_leave_after_the_sprint_ends_states_its_rule_and_window():
    i = SRC.index('id="lvafter"'); seg = SRC[i:i + 700]
    assert "no sprint counts yet" in seg and "30 days after the sprint ends" in seg and "dStr(dUTC(wEnd) + 30 * 864e5)" in SRC


def test_burndown_everyone_names_the_difference_from_scrum():
    assert "Everyone counts ${bdN} tasks here. Scrum lists ${scN}." in SRC and "scN > bdN" in SRC


def test_funnel_says_committed_so_far_while_running():
    assert "f.soFar ? 'Committed so far' : 'Committed'" in SRC and "At least this many committed tasks" in SRC


# ------------------------------------------------------------------ P3-J
def test_failed_retrospectives_list_is_a_toast_and_keeps_the_quiet_empty_state(ctx_factory, mock):
    pg = ctx_factory(width=1440, height=900, scheme="light", touch=False)
    pg.route("**/api/retro*", lambda r: r.fulfill(status=500, body="{}", content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#tabs"); pg.wait_for_function("D.stories.length > 0")
    go(pg, "retro"); pg.wait_for_timeout(700)
    assert "retrospectives list could not be loaded" in pg.inner_text("#toasts")
    assert "could not be loaded" in pg.inner_text("#v-retro")
