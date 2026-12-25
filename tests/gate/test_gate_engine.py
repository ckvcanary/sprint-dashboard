"""Unit tests of the gate's own engine (no browser): pairwise generator, boundary classes, change-impact map, risk checks, catalogue lint,
baseline diff and ledger, obligations, bug-class registry. Each check also has a SEEDED DEFECT that must turn it red."""
import json, pathlib, sys
import pytest
import cover, boundary, impact, risk, catalogue_lint as cl, baseline as bl, obligations as ob, classes as cs, audits as A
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
