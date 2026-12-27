"""Package E (27 Dec 2026): every error is a toast; lists inside Filter popovers open inline; plain 'where the document is' words; search width."""
import pathlib, re
import pytest
from test_coverage_views import cov, go   # noqa: F401

SRC = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()


def test_source_has_no_inline_error_text_paths():
    assert "msgKind = 'err'" not in SRC.replace("RT.msgKind = 'err'; const m = RT.msg;", ""), "retrospective errors go to fault()"
    assert "kind: 'err'" not in SRC and ".rtmsg.err{" not in SRC and ".rtmsg.bad" not in SRC
    assert "err.textContent = 'Incorrect" not in SRC and "$('#gerr').textContent" not in SRC
    assert "const fault = (" in SRC and "TOAST_ERR_MS" in SRC


def test_an_error_toast_alerts_screen_readers_and_leaves_by_itself(cov):
    go(cov, "docs")
    cov.evaluate("fault('Reason not saved', 'Try again.')")
    t = cov.locator("#toasts .tst.error"); assert t.count() == 1 and t.get_attribute("role") == "alert"
    cov.wait_for_function("document.querySelectorAll('#toasts .tst.error').length === 0", timeout=12000)


def test_documents_filter_lists_open_inline_and_drive_the_page(cov):
    go(cov, "docs"); cov.click("#cvfb")
    assert cov.evaluate("!!document.querySelector('#cvform').closest('.field').querySelector('.lbx .lbb')"), "the select is replaced by the in-popover list"
    box = lambda s: cov.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; }", s)
    f = cov.locator("#cvform").locator("xpath=..").locator(".lbb"); f.click()
    ul = cov.locator("#cvform").locator("xpath=..").locator(".lbxl"); assert ul.is_visible()
    pop = box("#cvpop"); lb = cov.evaluate("(() => { const r = document.querySelector('#cvform').closest('.field').querySelector('.lbxl').getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; })()")
    assert lb[2] >= pop[2] - 1 and lb[3] <= pop[3] + 1 and lb[0] >= pop[0], "the list sits inside the popover"
    labels = [x.strip() for x in ul.locator("li").all_inner_texts()]
    assert labels == ["Anywhere", "Attached file", "In the description", "In a comment", "Linked in Jira", "Inside a sub-task"], labels
    ul.locator("li", has_text="In the description").click()
    assert not ul.is_visible() and cov.evaluate("covSt.form") == "description" and cov.evaluate("document.querySelector('#cvform').value") == "description"
    assert "Where it is: In the description" in cov.locator("#cvchips").inner_text().replace("\n", " ")
    assert cov.evaluate("!document.getElementById('cvpop').hidden"), "choosing a value keeps the popover open"


def test_listbox_keyboard_and_escape_order(cov):
    go(cov, "docs"); cov.click("#cvfb"); b = cov.locator("#cvlvl").locator("xpath=..").locator(".lbb"); b.focus()
    cov.keyboard.press("ArrowDown"); ul = cov.locator("#cvlvl").locator("xpath=..").locator(".lbxl"); assert ul.is_visible() and b.get_attribute("aria-expanded") == "true"
    cov.keyboard.press("ArrowDown"); cov.keyboard.press("Enter")
    assert not ul.is_visible() and cov.evaluate("covSt.lvl") == "e" and cov.evaluate("document.activeElement.classList.contains('lbb')")
    cov.keyboard.press("ArrowDown"); assert ul.is_visible()
    cov.keyboard.press("Escape"); assert not ul.is_visible() and cov.evaluate("!document.getElementById('cvpop').hidden"), "first Escape closes only the list"
    cov.keyboard.press("Escape"); assert cov.evaluate("document.getElementById('cvpop').hidden"), "second Escape closes the popover"


def test_clear_all_relabels_the_buttons(cov):
    go(cov, "docs"); cov.click("#cvfb"); cov.select_option("#cvform", "remote")
    assert cov.locator("#cvform").locator("xpath=..").locator(".lbb .lbt").inner_text() == "Linked in Jira"
    cov.click("[data-cvclear]"); assert cov.locator("#cvform").locator("xpath=..").locator(".lbb .lbt").inner_text() == "Anywhere"


def test_search_box_is_capped_on_wide_screens(cov):
    go(cov, "docs"); w = cov.evaluate("document.querySelector('#cvq').getBoundingClientRect().width"); assert w <= 421, w


def test_gate_has_the_inline_error_audit():
    import sys; sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate")); import audits as A
    assert any(a["id"] == "inline_error_text" for a in A.AUDITS) and "inline_error_text" in A.SYNTH
