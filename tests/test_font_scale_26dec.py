"""26 Dec 2026 (Chetan): 'serious font size regressions on every page'. Root cause: the funnel's `.fit{font-size:20px;font-weight:700}` collided with the
existing `table.fit` class, so every table cell on Capacity, Backlog, Technical documents, Story points, Time logging and Retrospectives was 20 px bold.
Guard: on every page, in both themes and at four widths, table cells and list rows stay at or under 16 px and weight 700, and use few distinct sizes."""
import pytest
from test_alignment import open_all, views
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent / "gate"))
import audits as A

pytestmark = pytest.mark.guard


@pytest.mark.parametrize("width,scheme", [(1440, "light"), (1440, "dark"), (1024, "light"), (768, "dark"), (390, "light"), (390, "dark")])
def test_cells_and_rows_keep_the_type_scale_on_every_page(ctx_factory, mock, width, scheme):
    pg = open_all(ctx_factory, mock, width, scheme); seen = 0
    for name in views(pg):
        n, bad = A.run_page(pg, only=["font_scale"])["font_scale"]; seen += n
        assert not bad, (name, width, scheme, bad)
    assert seen > 50, "the check looked at almost nothing"


def test_a_table_class_name_is_not_reused_for_a_big_title(ctx_factory, mock):
    """the specific collision: no bare `.fit` rule may set a font size (table.fit is a table, not a heading)"""
    import re
    css = (pathlib.Path(__file__).resolve().parent.parent / "template.html").read_text()
    for m in re.finditer(r"(?<![\w.-])\.fit\{([^}]*)\}", css):
        assert "font-size" not in m.group(1) and "font-weight" not in m.group(1), m.group(0)
