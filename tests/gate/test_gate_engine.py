"""Unit tests of the gate's own engine (no browser): pairwise generator, boundary classes, change-impact map, risk checks, catalogue lint,
baseline diff and ledger, obligations, bug-class registry. Each check also has a SEEDED DEFECT that must turn it red."""
import json, pathlib, sys
import pytest
import cover, boundary, impact, risk, catalogue_lint as cl, baseline as bl, obligations as ob, classes as cs, audits as A, copyrules as cr
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import mathmodel as mm

pytestmark = pytest.mark.guard


# ---------------------------------------------------------------- pairwise
PARAMS = {"page": list("abcdefg"), "theme": ["light", "dark"], "width": [320, 390, 768, 1024, 1440], "state": ["default", "row", "filter"]}
def _ok(r): return r["state"] == "default" or (r["state"] == "row" and r["page"] in "abc") or (r["state"] == "filter" and r["page"] in "def")


def test_pairwise_covers_every_valid_pair_and_is_small_and_deterministic():
    rows = cover.pairwise(PARAMS, _ok); assert not cover.uncovered_pairs(rows, PARAMS, _ok)
    assert len(rows) < 7 * 2 * 5 * 3 / 2                          # far fewer than the full product (210)
    assert rows == cover.pairwise(PARAMS, _ok)                    # same seed, same rows: case ids stay stable
    assert all(_ok(r) for r in rows)


def test_pairwise_seeded_defect_a_dropped_row_leaves_a_pair_uncovered():
    rows = cover.pairwise(PARAMS, _ok); assert cover.uncovered_pairs(rows[:-1] if len(rows) > 3 else [], PARAMS, _ok)


def test_case_ids_are_stable_and_differ_by_tuple():
    a = {"page": "x", "theme": "light", "width": 390, "state": "default"}; b = dict(a, width=320)
    assert cover.case_id("role_height", a) == cover.case_id("role_height", dict(reversed(list(a.items())))) and cover.case_id("role_height", a) != cover.case_id("role_height", b)


# ---------------------------------------------------------------- boundaries drive the independent model
def test_boundary_values_include_each_class_and_its_neighbours():
    v = boundary.values("estimate_h"); assert {0, 0.5, 7.5, 8, 64, 72, 10000} <= set(v) and 63 in v and 65 in v and 71 in v


@pytest.mark.parametrize("est", [0, 0.5, 8, 64, 72, 10000])
@pytest.mark.parametrize("leave", [0, 4, 8, 9, -1, None])
@pytest.mark.parametrize("logged", ["zero", "equal", "over"])
@pytest.mark.parametrize("sid,start,end", [("S24", "2026-11-11", "2026-11-20"), ("S26", "2026-12-17", "2026-12-29")])
def test_model_invariants_hold_on_every_boundary(est, leave, logged, sid, start, end):
    wd = mm.weekdays(start, end); L = {"zero": 0, "equal": est, "over": est + 5}[logged]
    p = {"E": est, "logs": {wd[1]: L}, "burn": {wd[1]: min(L, est)}}
    m = mm.person(sid, wd, "Sumit", p, [{"name": "Sumit", "date": wd[2], "hours": leave}], f"{wd[3]}T15:00")
    cap = mm.cap_of(sid, wd)
    assert 0 <= m["remain"] <= est and m["left"] >= 0 and 0 <= m["capP"] <= cap + 1e-9 and m["over"] >= 0, m
    assert m["verdict"] in ("No work planned", "Completed", "Not completed", "Achievable", "Not achievable") and m["flag"] in ("Not started", "On pace", "Behind pace", "Well behind pace")
    if leave in (None, -1): assert m["leaveH"] == 0          # invalid leave is ignored
    if leave == 9: assert m["leaveH"] == 8                    # more than a day is capped at 8 h
    if est == 0: assert m["verdict"] == "No work planned"


# ---------------------------------------------------------------- change impact
def _with_diff(monkeypatch, files, hunk_text=""):
    monkeypatch.setattr(impact, "changed_files", lambda: files); monkeypatch.setattr(impact, "hunks", lambda p: hunk_text)


def test_a_single_page_template_change_is_quick_and_names_the_page(monkeypatch):
    _with_diff(monkeypatch, ["template.html", "index.html"], '+<section id="v-leave"> renderLeave() changed'); r = impact.analyse(); assert r["tier"] == "quick" and r["pages"] == ["leave"], r


def test_shared_css_or_refresh_script_or_unlabelled_hunk_forces_full(monkeypatch):
    _with_diff(monkeypatch, ["template.html"], "+:root{--ink:#111}\n+#v-leave x"); assert impact.analyse()["tier"] == "full"
    _with_diff(monkeypatch, ["scripts/refresh.py"]); assert impact.analyse()["tier"] == "full"
    _with_diff(monkeypatch, ["template.html"], "+some unlabelled change"); assert impact.analyse()["tier"] == "full"


def test_unknown_change_base_means_full(monkeypatch):
    monkeypatch.setattr(impact, "changed_files", lambda: None); monkeypatch.setattr(impact, "changed_since_green", lambda: None); r = impact.analyse(); assert r["tier"] == "full" and r["pages"] == impact.ALL_PAGES


def test_no_changes_is_a_quick_empty_run(monkeypatch):
    _with_diff(monkeypatch, []); r = impact.analyse(); assert r["tier"] == "quick" and r["pages"] == []


# ---------------------------------------------------------------- risk checks (seeded breaches)
def test_risk_checks_are_green_on_this_build():
    assert [n for n, e in risk.run() if e] == []


def test_risk_seeded_secret_is_caught_without_printing_it(monkeypatch, tmp_path):
    (tmp_path / "data").mkdir(); (tmp_path / "api").mkdir(); (tmp_path / "index.html").write_text("var t='ghp_" + "a" * 36 + "'"); monkeypatch.setattr(risk, "ROOT", tmp_path)
    e = risk.check_no_secrets(); assert e and "GitHub token" in e and "ghp_" not in e


def test_risk_seeded_oversized_page_and_missing_headers_and_bad_data(monkeypatch, tmp_path):
    (tmp_path / "data").mkdir(); (tmp_path / "tests").mkdir(); (tmp_path / "tests" / "test_guards.py").write_text("assert x.stat().st_size < 1000"); (tmp_path / "index.html").write_text("x" * 5000)
    (tmp_path / "vercel.json").write_text("{}"); (tmp_path / "data" / "map.json").write_text("{not json"); monkeypatch.setattr(risk, "ROOT", tmp_path)
    assert risk.check_page_size() and risk.check_headers() and "map.json" in risk.check_data_files()


def test_risk_seeded_too_many_functions(monkeypatch, tmp_path):
    (tmp_path / "api").mkdir()
    for i in range(13): (tmp_path / "api" / f"f{i}.js").write_text("")
    monkeypatch.setattr(risk, "ROOT", tmp_path); assert risk.check_function_count()


# ---------------------------------------------------------------- catalogue lint
ROW = lambda i, t: {"Case ID": i, "Automated test": t}


def test_lint_passes_a_clean_catalogue_and_catches_duplicates_dead_refs_and_gaps():
    nodes = {"test_a.py::test_x", "test_a.py::test_p[1]", "test_b.py::test_y"}
    assert cl.lint([ROW("A-1", "test_a.py::test_x"), ROW("A-2", "test_a.py::test_p"), ROW("A-3", "test_b.py"), ROW("A-4", "manual: look")], nodes)[0] == []
    e = cl.lint([ROW("A-1", "test_a.py::test_x"), ROW("A-1", "test_b.py::test_y")], nodes)[0]; assert any("duplicate case id A-1" in x for x in e)
    e = cl.lint([ROW("A-1", "test_a.py::test_gone")], nodes)[0]; assert any("test not found" in x for x in e)
    e = cl.lint([ROW("A-1", "")], nodes)[0]; assert any("no automated test" in x for x in e)


def test_the_real_catalogue_has_no_duplicate_ids_and_no_dead_references():
    e, _ = cl.lint(); assert e == [], e[:5]


# ---------------------------------------------------------------- baseline and ledger
BASE = {"input": "abc", "facts": {"burndown:remain:Sumit:S26": 10.0, "burndown:remain:Aditi:S26": 4.0}}


def test_same_input_same_facts_is_identical_and_new_input_is_only_a_data_change(monkeypatch):
    monkeypatch.setattr(bl, "input_hash", lambda: "abc"); assert bl.diff(dict(BASE["facts"]), BASE, [])["status"] == "identical"
    monkeypatch.setattr(bl, "input_hash", lambda: "zzz"); d = bl.diff({"burndown:remain:Sumit:S26": 9.0, "burndown:remain:Aditi:S26": 4.0}, BASE, []); assert d["status"] == "data changed" and not d["unmatched"]


def test_seeded_number_change_on_the_same_input_is_a_regression_until_the_ledger_declares_it(monkeypatch):
    monkeypatch.setattr(bl, "input_hash", lambda: "abc"); cur = {"burndown:remain:Sumit:S26": 11.0, "burndown:remain:Aditi:S26": 4.0}
    d = bl.diff(cur, BASE, []); assert d["status"] == "regression" and d["unmatched"] == ["burndown:remain:Sumit:S26"]
    ledger = [{"id": "CHG-1", "declares": {"facts_changed": ["burndown:remain:Sumit:*"]}}]; d2 = bl.diff(cur, BASE, ledger); assert d2["status"] == "data changed" and not d2["unmatched"] and not d2["unused"]
    assert bl.diff(dict(BASE["facts"]), BASE, ledger)["unused"] == ["burndown:remain:Sumit:*"]          # declared but nothing changed: reported
    assert bl.diff(cur, BASE, [{"declares": {"facts_changed": ["*"]}}])["status"] == "regression"        # a bare * never counts


def test_a_vanished_fact_on_the_same_input_is_a_regression(monkeypatch):
    monkeypatch.setattr(bl, "input_hash", lambda: "abc"); assert bl.diff({"burndown:remain:Sumit:S26": 10.0}, BASE, [])["status"] == "regression"


def test_facts_from_the_real_data_are_complete_and_deterministic():
    a, b = bl.facts(), bl.facts(); assert a == b and len(a) > 100 and any(k.startswith("capacity:") for k in a) and any(k.startswith("success:") for k in a)


# ---------------------------------------------------------------- obligations and registry
def test_a_new_template_tab_without_a_model_page_fails_and_the_current_build_agrees():
    assert ob.model_check() == [], ob.model_check()
    errs = ob.model_check(tabs=ob.template_tabs() + ["newpage"]); assert any("newpage" in e for e in errs)


def test_a_deleted_test_needs_a_waiver():
    d = "-def test_old_rule():\n-    pass\n+def test_other():\n"; assert ob.deleted_tests(d, []) == ["test_old_rule"] and ob.deleted_tests(d, ["test_old_rule"]) == []
    assert ob.deleted_tests("-def test_renamed():\n+def test_renamed():\n", []) == []


def test_class_registry_points_at_real_audits_and_suggests_classes():
    assert cs.problems() == [] and {"role-size-mismatch", "repeated-label", "clipped-by-ancestor", "colour-per-level", "overflow-x"} <= {c["class"] for c in cs.registry()}
    assert cs.suggest("Refresh button 40 px, other header buttons 44 px: select height differs") == "role-size-mismatch"
    assert cs.suggest("label shown three times in the card") == "repeated-label" and cs.suggest("xyzzy") is None
    assert cs.problems([{"class": "x", "audit": "nope"}, {"class": "y"}]) != []


def test_every_audit_belongs_to_a_registered_class():
    cl = {c.get("audit") for c in cs.registry()}; assert {a["id"] for a in A.AUDITS} <= cl, {a["id"] for a in A.AUDITS} - cl


# ---------------------------------------------------------------- copy rules (pure Python): each has a good text, a seeded defect and a vacuity check
def _T(*a, kind="text", cell=False, sec="v-x"): return [{"t": x, "kind": kind, "cell": cell, "sec": sec} for x in a]


@pytest.mark.parametrize("rule,good,bad", [
    ("plural", ["1 task", "3 tasks", "1 of 3 tasks", "1 pt", "8 pts", "0 tasks", "1 person"], ["1 tasks", "1 of 1 tasks", "1 user stories", "0 task", "5 story", "1 people", "1 pts"]),
    ("leak_tokens", ["8 h logged", "No tasks"], ["undefined h", "NaN%", "[object Object]", "${x}", "null tasks"]),
    ("date_format", ["13 Nov, 4:34 PM IST", "9 – 20 Nov", "Thu 17 Dec"], ["2026-11-13", "9 Nov to 20 Nov", "6:49 pm IST", "13/11/2026", "13th Nov", "November 13"]),
    ("units", ["8 h", "12.5 hours", "40 h of 64 h"], ["8h", "5 hrs", "5 hr"]),
    ("em_dash", ["Sprint 24 – 10 days", "plain text here"], ["Sprint 24 \u2014 10 days", "a -- b"]),
])
def test_copy_rule_passes_correct_text_and_fails_its_seeded_defect(rule, good, bad):
    f = getattr(cr, rule); n, b = f(_T(*good)); assert n >= 1 and not b, (rule, b)
    for x in bad: n2, b2 = f(_T(x)); assert b2, (rule, "missed", x)


def test_copy_rule_empty_input_examines_nothing():
    for r in ("plural", "leak_tokens", "date_format", "units", "em_dash", "case", "dangling_key", "empty_label", "stops", "term_variants", "repeated_in_group"): assert getattr(cr, r)([])[0] == 0, r


def test_copy_repeated_in_group_catches_the_backlog_example():
    head = _T("Moved out of Sprint 22", kind="head")
    rows = _T(*["Not finished in Sprint 22; taken out on %d Nov." % i for i in range(1, 5)]); n, bad = cr.repeated_in_group(head + rows); assert n == 1 and bad and "Sprint 22" in bad[0]
    ok = _T(*["Moved out on %d Nov." % i for i in range(1, 5)]); assert cr.repeated_in_group(head + ok) == (1, [])
    few = _T("Not finished in Sprint 22; taken out on 1 Nov."); assert cr.repeated_in_group(head + few)[1] == []                  # below the threshold: a one-off mention is allowed
    cells = _T(*["Sprint 22 is where it left"] * 5, cell=True); assert cr.repeated_in_group(head + cells)[1] == []                # table cells are data, not copy


def test_copy_term_variants_use_the_vocabulary_file_and_phone_rule():
    assert cr.term_variants(_T("Moved out on 6 Nov"))[1] == [] and cr.term_variants(_T("Taken out on 6 Nov"))[1]
    assert cr.term_variants(_T("Click a row to see it"), phone=False)[1] == [] and cr.term_variants(_T("Click a row to see it"), phone=True)[1]
    assert cr.term_variants(_T("Click or tap a row"), phone=True)[1] == []
    assert cr.term_variants(_T("1,066 issues read from Jira"))[1] and cr.term_variants(_T("Outside the India team"))[1] and cr.term_variants(_T("Add another establishment"))[1]
    assert cr.term_variants(_T("x"), terms=[{"prefer": "a", "banned": ["x"]}])[1] and all(t.get("prefer") and t.get("banned") for t in cr.vocab())


def test_copy_case_flags_title_case_headings_only():
    assert cr.case(_T("Time logged each day", "Pull log", "Moved out of Sprint 22", kind="head"))[1] == []
    assert cr.case(_T("Time Logged Each Day", kind="head"))[1] and cr.case(_T("Save Your Leave Now", kind="ctl"))[1]
    assert cr.case(_T("Time Logged Each Day", kind="text"))[0] == 0                                                             # body text is not examined


def test_copy_dangling_key_allows_bare_keys_in_cells_and_flags_running_text():
    assert cr.dangling_key(_T("Reason is in PROD-3981 (Care Advantage) today"))[1] == [] and cr.dangling_key(_T("Reason is in PROD-3981 today"))[1]
    assert cr.dangling_key(_T("PROD-3981 only"))[1] == [] and cr.dangling_key(_T("PROD-4112 · Sprint 26 · Nikita · 1 pt")) == (0, [])     # a key alone or at the start of a meta line is not a sentence


def test_copy_empty_label_and_stops():
    probe = lambda empty: [{"t": "", "kind": "ctl-probe", "empty": empty, "desc": "BUTTON.x"}]
    assert cr.empty_label(probe(False)) == (1, []) and cr.empty_label(probe(True))[1]
    assert cr.stops(_T("Work has not begun yet.", kind="tip")) == (1, []) and cr.stops(_T("Work has not begun yet", kind="tip"))[1] and cr.stops(_T("(a) − (b) = c", kind="tip"))[1] == []


def test_every_copy_audit_is_registered_with_a_class_and_a_seeded_defect():
    ids = {a["id"] for a in A.AUDITS if a["id"].startswith("copy_")}; assert len(ids) >= 11 and ids <= set(A.SYNTH) and ids <= {c.get("audit") for c in cs.registry()}


# ---- a test that fails in the parallel run and passes alone is reported as flaky, and a test that fails alone stays a failure (26 Dec 2026)
def test_rerun_failures_clears_flaky_and_keeps_real_failures(tmp_path, monkeypatch):
    import gate as G
    xml = tmp_path / "results.xml"
    xml.write_text('<testsuite><testcase classname="test_a" name="test_flaky"><failure message="x"/></testcase><testcase classname="gate.test_b" name="test_real[1]"><failure message="y"/></testcase><testcase classname="test_c" name="test_ok"/></testsuite>')
    def fake_sh(cmd, cwd=None, env=None):
        (tmp_path / "results_rerun.xml").write_text('<testsuite><testcase classname="test_a" name="test_flaky"/><testcase classname="gate.test_b" name="test_real[1]"><failure message="y"/></testcase></testsuite>'); assert "test_a.py::test_flaky" in cmd and "gate/test_b.py::test_real[1]" in cmd; return 1
    monkeypatch.setattr(G, "sh", fake_sh); monkeypatch.setattr(G, "HIST", tmp_path / "state" / "history.jsonl")
    flaky, still = G.rerun_failures(str(xml), {}, None)
    assert flaky == ["test_flaky"] and still == ["test_real[1]"]
    import xml.etree.ElementTree as ET
    left = [t.get("name") for t in ET.parse(xml).getroot().iter("testcase") if t.find("failure") is not None]
    assert left == ["test_real[1]"], "the flaky one is cleared, the real one stays red"
    assert (tmp_path / "state" / "flaky.jsonl").exists()
    xml.write_text('<testsuite><testcase classname="t" name="n"/></testsuite>'); assert G.rerun_failures(str(xml), {}, None) == ([], [])


# ---------------------------------------------------------------- overlay buttons audit (27 Dec 2026)
def test_overlay_buttons_audit_is_registered_in_the_registry_the_page_model_and_the_class_list_and_has_a_seeded_defect():
    here = pathlib.Path(__file__).resolve().parent
    assert "overlay_buttons" in A.BY_ID and "overlay_buttons" in A.SYNTH and A.BY_ID["overlay_buttons"]["min_total"] >= 40
    assert "overlay_buttons" in (here / "app.yml").read_text() and any(c.get("audit") == "overlay_buttons" for c in cs.registry())
    good, bad, _ = A.SYNTH["overlay_buttons"]; assert "height:30px" in bad and "height:30px" not in good      # the seeded page has unequal heights and a clipped button
