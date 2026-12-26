"""QA round 3, fixer N (27 Dec 2026): QA3-01 leave after the sprint lists no day twice, QA3-02 funnel Started sentence, QA3-03 Unassigned row,
QA3-04 capacity day for Sprints 20 to 23, QA3-07/08 guide targets, QA3-09 Escape in the retrospective viewer, pull log source label."""
from pathlib import Path
import pytest

pytestmark = pytest.mark.guard
SRC = (Path(__file__).resolve().parent.parent / "template.html").read_text()


def test_qa3_01_leave_rows_are_one_per_person_and_day():
    i = SRC.index("const seenLv = new Set()"); line = SRC[i:SRC.index("\n", i)]
    assert "x.name + '|' + x.date" in line and "seenLv.has(k)" in line


def test_qa3_02_funnel_only_counts_unchecked_tasks_when_committed_is_larger():
    assert "Math.abs(f.c - f.here)" not in SRC
    assert "f.c > f.here ?" in SRC and "added after the commitment" in SRC and "committed task cannot be checked" in SRC


def test_qa3_03_a_row_without_capacity_is_not_called_over_capacity():
    assert "not counted in team capacity</span>" in SRC and "capGap(r.h - r.cap, r.cap)" in SRC


def test_qa3_04_old_sprints_show_eight_capacity_days():
    assert "nm = wd.length * DH === CAP ? wd.length : Math.round(CAP / DH)" in SRC and "cdn = Math.min(nm," in SRC


def test_qa3_08_guide_selectors_skip_the_hidden_note():
    for k in ("#v-tlog", "#v-docs", "#v-pts"):
        assert f"{k} .empty:not(.dgnote)" in SRC


def test_qa3_09_escape_is_heard_on_window_and_inside_the_frame():
    assert "window.addEventListener('keydown', e => { if (e.key === 'Escape' && rtView)" in SRC
    assert "fr.contentWindow.addEventListener('keydown', esc2, true)" in SRC


def test_pull_log_labels_github_rows_by_when_they_ran(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    r = pg.evaluate("""() => [srcOf({src:'github-schedule', at:'2026-12-03T05:16:13Z'}), srcOf({src:'github-schedule', at:'2026-12-03T05:20:00Z'}),
      srcOf({src:'github-schedule', at:'2026-12-03T07:51:10Z'}), srcOf({src:'github-schedule', at:'2026-12-03T15:55:41Z'}), srcOf({src:'cron-job.org', at:'2026-12-03T05:16:13Z'}), srcOf({src:'nope'})]""")
    assert r == ["GitHub timer (earlier schedule)", "GitHub timer (earlier schedule)", "GitHub backup timer", "GitHub backup timer", "cron-job.org timer", ""], r


def test_qa3_04_and_cap_gap_render(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card")
    assert "not counted in team capacity" in pg.evaluate("capGap(8, 0)")
    assert "over capacity" in pg.evaluate("capGap(8, 64)") and "to spare" in pg.evaluate("capGap(-4, 0)")
