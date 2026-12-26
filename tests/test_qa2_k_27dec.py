"""QA round 2, fixer K (27 Dec 2026): QA2-03 funnel basis, QA2-04 leave after the sprint, QA2-06 capacity days, QA2-07 not-checked documents,
QA2-08 pull log legend, QA2-10 sprints with no listed tickets, QA2-11 no 'Outside the India team' in the epics (i), and the two fuzz fixes
(the (i) examples use the multiplication sign; the Everyone row adds up the printed people)."""
import re
from pathlib import Path
import pytest

pytestmark = pytest.mark.guard
SRC = (Path(__file__).resolve().parent.parent / "template.html").read_text()


def test_qa2_03_the_funnel_says_when_started_is_read_from_the_tasks_in_the_sprint_now():
    assert "mixed: !!sc && tasks.length !== committed" in SRC
    assert "committed task cannot be checked'" in SRC and "committed tasks cannot be checked'" in SRC


def test_qa2_04_leave_after_the_sprint_uses_the_working_window_not_jiras_end_date():
    i = SRC.index("const extra = wEnd ?"); line = SRC[i:SRC.index("\n", i)]
    assert "BD[id].win[0] <= x.date" in line and "spOfDate" not in line


def test_qa2_06_older_sprints_show_eight_capacity_days_for_64_h():
    assert "Math.round(CAP / DH)" in SRC and "64 h fixed" in SRC
    assert "Sprints 20 to 23 count none" in SRC


def test_qa2_07_a_row_with_no_document_data_is_called_not_checked_and_counted():
    assert "['Not checked', 'nil']" in SRC and "rows are not checked" in SRC


def test_qa2_08_the_pull_log_legend_names_pulled_late():
    assert "a pull over 3 hours late shows as Pulled late, in the Pulled count" in SRC
    assert "No scheduled pull within 3 hours" not in SRC


def test_qa2_10_a_sprint_with_no_listed_tickets_says_so():
    assert "tickets no longer listed" in SRC


def test_qa2_11_the_scrum_epics_info_box_does_not_say_outside_the_india_team():
    i = SRC.index("TT.scEpic = "); assert "Outside the India team" not in SRC[i:SRC.index("\n", i)]


def test_the_cvtlog_example_uses_the_multiplication_sign():
    assert "(12) / (40) × 100 = 30%" in SRC and "(12) / (40) x 100" not in SRC


def test_the_funnel_and_not_checked_note_render(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    assert pg.evaluate("typeof funnelData") == "function"
    assert not pg.evaluate("(() => { const f = funnelData(Object.keys(BD).find(k => D.stories.some(s => s.sprint === k))); return !(f.c >= f.stt && f.stt >= f.cl); })()")
