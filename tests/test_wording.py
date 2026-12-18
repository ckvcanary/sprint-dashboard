"""Words the dashboard does not use"""
import json
import pytest
from test_burndown_math import load

pytestmark = pytest.mark.guard


def test_jira_link_wording_never_says_blocks(ctx_factory, mock):
    pg, M, info = load(ctx_factory, mock, "baseline")
    def mp(route):
        r = route.fetch(); d = r.json(); d.setdefault("info", {}); d["info"]["PROD-9101"] = {"rp": "X", "lb": [], "du": None, "oe": 0, "lg": 0, "lk": [
            {"t": "is blocked by", "k": "PROD-9201", "s": "First linked item", "st": "Backlog"}, {"t": "blocks", "k": "PROD-9202", "s": "Second linked item", "st": "Backlog"}, {"t": "Blocks", "k": "PROD-9203", "s": "Third linked item", "st": "Backlog"}, {"t": "relates to", "k": "PROD-9204", "s": "Fourth linked item", "st": "Backlog"}]}
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/map.json*", mp); pg.reload(); pg.wait_for_selector("[data-tab=map]", state="attached"); pg.wait_for_timeout(400)
    pg.evaluate("openItem('s', 'PROD-9101')"); pg.wait_for_selector(".lkd")
    words = pg.locator(".lkd .h").all_inner_texts(); assert words == ["Linked", "Linked", "Linked", "relates to"], words
    assert "block" not in pg.locator("#drawer").inner_text().lower(), "the word blocks appears nowhere in the panel"
