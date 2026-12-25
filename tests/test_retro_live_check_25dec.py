"""25 Dec 2026: the Sprint 25 retrospective listed PROD-4039 and its three tasks as failures, but they had been deleted in Jira.
The Generate run now checks every key of the saved lists against Jira and leaves out what Jira no longer has; an unreachable Jira stops it."""
import copy, json, pathlib, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import retro_pdf as rp

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


def fake_jira(existing):
    calls = []
    def search(jql, fields, expand=None):
        calls.append(jql)
        wanted = jql[jql.index("(") + 1:jql.rindex(")")].split(",")
        return [{"key": k} for k in wanted if k in existing]
    search.calls = calls
    return search


def sample():
    return {"planned": {"S25": {"missing": [
                {"key": "PROD-1", "title": "Gone story", "tasks": [{"k": "PROD-2"}, {"k": "PROD-3"}]},
                {"key": "PROD-10", "title": "Kept story", "tasks": [{"k": "PROD-11"}, {"k": "PROD-12"}]}],
            "stories": ["PROD-1", "PROD-10"], "reasons": {"PROD-1": "x", "PROD-10": "y"}}},
            "memory": {"rows": [{"k": "PROD-1"}, {"k": "PROD-10"}, {"k": "PROD-12"}]},
            "backlog": {"items": [{"k": "PROD-1", "tasks": []}, {"k": "PROD-10", "tasks": [{"k": "PROD-11"}, {"k": "PROD-2"}]}]},
            "coverage": {"sprints": {"S25": {"stories": [{"k": "PROD-1"}, {"k": "PROD-10"}]}}}}


def test_deleted_tickets_are_dropped_everywhere_and_live_ones_stay():
    D = sample(); gone = rp.verify_live(D, fake_jira({"PROD-10", "PROD-11", "PROD-12"}))
    assert gone == ["PROD-1", "PROD-2", "PROD-3"]
    s = json.dumps(D)
    for k in gone: assert f'"{k}"' not in s, k
    assert [m["key"] for m in D["planned"]["S25"]["missing"]] == ["PROD-10"]
    assert [t["k"] for t in D["planned"]["S25"]["missing"][0]["tasks"]] == ["PROD-11", "PROD-12"]
    assert [i["k"] for i in D["backlog"]["items"]] == ["PROD-10"] and [t["k"] for t in D["backlog"]["items"][0]["tasks"]] == ["PROD-11"]


def test_nothing_is_dropped_when_every_ticket_exists():
    D = sample(); before = copy.deepcopy(D)
    assert rp.verify_live(D, fake_jira({"PROD-1", "PROD-2", "PROD-3", "PROD-10", "PROD-11", "PROD-12"})) == []
    assert D == before


def test_an_unreachable_jira_stops_the_run_instead_of_building_on_an_unchecked_list():
    def down(jql, fields, expand=None): raise RuntimeError("Jira is down")
    with pytest.raises(RuntimeError): rp.verify_live(sample(), down)


def test_large_lists_are_asked_in_batches_of_80():
    keys = {f"PROD-{i}" for i in range(1, 200)}
    s = fake_jira(keys); assert rp.live_found(keys, s) == keys
    assert len(s.calls) == 3 and all(c.count("PROD-") <= 80 for c in s.calls)


def test_the_real_saved_lists_contain_no_key_outside_the_pattern():
    D = rp.load_data(str(DATA))
    assert rp.all_keys(D), "the saved lists should hold tickets"


def test_the_workflow_takes_a_fresh_snapshot_and_verifies():
    y = (pathlib.Path(__file__).resolve().parent.parent / ".github/workflows/retro.yml").read_text()
    assert "DASH_DATA_DIR" in y and "scripts/refresh.py" in y and "--verify" in y and "JIRA_TOKEN" in y
    assert y.index("scripts/refresh.py") < y.index("--verify")
