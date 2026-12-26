"""QA2 fix wave J (27 Dec 2026): the retrospective PDF never prints a placeholder, a raw Jira status or a cut title; one section number is one section."""
import pathlib, re, sys, json
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import retro_pdf as RP
import retro_check as RC

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_placeholder_reason_is_never_printed():
    out = RP.clean("Reason to be added by the Scrum Master.")
    assert "to be added" not in out and "Reason not recorded" in out


def test_raw_statuses_print_as_plain_words():
    assert RP.clean("Code_Review") == "Code review" and RP.clean("Spec_Completed") == "Spec completed"
    assert RP.clean("PROD-1 Code_Reviewer") == "PROD-1 Code_Reviewer"      # only the whole status word


def test_no_ellipsis_ever_comes_out_of_clean():
    assert "..." not in RP.clean("Care Advantage Employees Get Fast Fixes and Suppor...") and "…" not in RP.clean("Infrastru…")


def test_checker_flags_placeholder_cut_text_and_raw_status():
    assert RC.PLACEHOLDER.search("Reason to be added by the Scrum Master.")
    assert RC.CUT_TEXT.search("Suppor...") and RC.CUT_TEXT.search("Infrastru…")
    assert RC.RAW_STATUS.search("Status Code_Review") and not RC.RAW_STATUS.search("Code review")


def test_checker_passes_normal_prose():
    for t in ("Deployed to UAT", "PROD-4137 (Care Advantage Employees Get Fast Fixes)", "Done means no deployment."):
        assert not (RC.PLACEHOLDER.search(t) or RC.CUT_TEXT.search(t) or RC.RAW_STATUS.search(t))


def test_generated_report_has_unique_section_numbers_and_continuous_parts():
    D = RP.load_data(str(ROOT / "data")); M = RP.model(D, "S25"); pages = RP.build_pages(M)
    ep = [p for p in pages if p["sec"] == "epics"]
    assert [p["part"][0] for p in ep] == list(range(1, len(ep) + 1)) and {p["part"][1] for p in ep} == {len(ep)}
    html, _ = RP.build_html(M)
    heads = re.findall(r'<div class="num">(\d*)</div><div class="cap">([^<]*)</div>', html)
    by = {}
    for n, c in heads:
        if n: by.setdefault(n, set()).add(c)
    assert all(len(v) == 1 for v in by.values()), by      # one number, one section
    assert "Reason to be added" not in html and "Code_Review" not in html
