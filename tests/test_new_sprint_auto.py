"""A sprint the board adds later must show up on the dashboard without editing any list."""
import importlib.util, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def test_sprint_rules_follow_the_sprint_number():
    for k in ("S20", "S25", "S26", "S40"): assert k in R.SHOW_BD
    for k in ("S19", "S16", "NEXT", "", None): assert k not in R.SHOW_BD
    assert "S26" in R.DESC_SPRINTS and "S21" not in R.DESC_SPRINTS
    assert "S27" in R.ROLLOVER_SPRINTS and "S23" not in R.ROLLOVER_SPRINTS


def test_work_starts_on_the_third_working_day():
    assert R.after_planning("2026-11-30T05:30:00.000Z") == "2026-12-02"      # Sprint 25: Monday and Tuesday are Sprint Planning
    assert R.after_planning("2026-12-14T05:30:00.000Z") == "2026-12-16"      # the next sprint starts on a Monday the same way
    assert R.after_planning("2026-11-09T05:30:00.000Z") == "2026-11-11"      # Sprint 24 ran the same pattern


def test_page_has_no_fixed_sprint_list():
    html = (ROOT / "template.html").read_text()
    assert "const SHOW = [" not in html and "const isShown" in html
