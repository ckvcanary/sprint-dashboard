"""Story coverage (estimate, tasks, hours, points from hours) and technical documents, against a fake Jira."""
import datetime as dt, importlib.util, json, pathlib, sys
import pytest

pytestmark = pytest.mark.guard
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent)); sys.path.insert(0, str(ROOT / "scripts"))
from board_fakes import Jira, issue
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
import tech_docs as TD


@pytest.mark.parametrize("h,p", [(0, None), (None, None), (0.5, 1), (4, 1), (4.5, 2), (8, 2), (8.5, 3), (16, 3), (16.5, 5), (40, 5), (40.5, 8), (64, 8), (64.5, 13), (100, 13), (101, 13), (500, 13)])
def test_points_bands_at_every_boundary(h, p):
    assert R.points_from_hours(h) == p


def story(k, ep, own=0, tasks=(), pts=None, a="Nikita", s="In Progress"):
    return {"k": k, "t": "Title " + k, "ep": ep, "a": a, "s": s, "own": own, "pts": pts, "tasks": [{"k": f"{k}-{i}", "h": h} for i, h in enumerate(tasks, 1)]}


def cover(tmp, monkeypatch, cov, logged, epics=None, docs=None):
    monkeypatch.setattr(R, "DATA", tmp)
    n = R.build_story_coverage(cov, logged, epics or {"PROD-1": {"key": "PROD-1", "title": "An epic", "a": "Sumit", "s": "In Progress"}}, docs)
    return json.loads((tmp / "story_coverage.json").read_text()), n


def test_gap_values_and_task_counting(tmp_path, monkeypatch):
    cov = {"S25": [story("PROD-10", "PROD-1", tasks=(8, 8), pts=3),            # 16 h -> 3 points, right
                   story("PROD-11", "PROD-1", own=6, pts=2),                    # no sub-tasks, own 6 h: one task, 2 points, right
                   story("PROD-12", "PROD-1", own=6, pts=None),                 # no points
                   story("PROD-13", "PROD-1", tasks=(30,), pts=3),              # 30 h -> 5 points, differs
                   story("PROD-14", "PROD-1"),                                  # neither tasks nor estimate
                   story("PROD-15", None, tasks=(0, 0), pts=2)]}                # tasks with no estimate
    d, n = cover(tmp_path, monkeypatch, cov, {"S25": {"PROD-10-1": 8, "PROD-10-2": 2, "PROD-11": 0}})
    r = {x["k"]: x for x in d["sprints"]["S25"]["stories"]}
    assert n == 6
    assert (r["PROD-10"]["nt"], r["PROD-10"]["est"], r["PROD-10"]["logged"], r["PROD-10"]["points_from_hours"], r["PROD-10"]["gap"]) == (2, 16, 10, 3, "none")
    assert (r["PROD-11"]["nt"], r["PROD-11"]["est"], r["PROD-11"]["has_tasks"], r["PROD-11"]["points_from_hours"], r["PROD-11"]["gap"]) == (1, 6, True, 2, "none"), "own estimate, no sub-tasks: one task"
    assert r["PROD-12"]["gap"] == "no_points" and r["PROD-13"]["gap"] == "points_differ" and r["PROD-13"]["points_from_hours"] == 5
    assert (r["PROD-14"]["points_from_hours"], r["PROD-14"]["gap"], r["PROD-14"]["has_estimate"], r["PROD-14"]["has_tasks"], r["PROD-14"]["time_logged_zero"]) == (None, "no_estimate", False, False, False)
    assert r["PROD-15"]["gap"] == "no_estimate" and r["PROD-15"]["nt"] == 2
    assert r["PROD-11"]["time_logged_zero"] is True and r["PROD-10"]["time_logged_zero"] is False
    assert set(r["PROD-10"]) >= {"k", "t", "ty", "ep", "a", "s", "own", "nt", "est", "logged", "has_estimate", "has_tasks", "points", "points_from_hours", "gap", "time_logged_zero", "doc"}
    assert {x["gap"] for x in r.values()} <= {"none", "no_estimate", "no_points", "points_differ"}


def test_epic_rows_add_up_their_stories(tmp_path, monkeypatch):
    cov = {"S25": [story("PROD-10", "PROD-1", tasks=(8, 8), pts=3), story("PROD-11", "PROD-1", own=6, pts=2), story("PROD-13", "PROD-1", tasks=(30,), pts=5)]}
    d, _ = cover(tmp_path, monkeypatch, cov, {"S25": {"PROD-10-1": 8, "PROD-13-1": 1}})
    e = d["sprints"]["S25"]["epics"]; assert len(e) == 1
    e = e[0]
    assert (e["k"], e["ty"], e["stories"], e["nt"], e["est"], e["logged"], e["points"]) == ("PROD-1", "Epic", 3, 4, 52, 9, 10)
    assert e["stories_zero_logged"] == 1 and e["time_logged_zero"] is False and e["a"] == "Sumit"
    d2, _ = cover(tmp_path, monkeypatch, cov, {"S25": {}})
    assert d2["sprints"]["S25"]["epics"][0]["time_logged_zero"] is True and d2["sprints"]["S25"]["epics"][0]["stories_zero_logged"] == 3


def test_sprints_before_20_are_left_out(tmp_path, monkeypatch):
    d, _ = cover(tmp_path, monkeypatch, {"S19": [story("PROD-9", None, own=4)], "S20": [story("PROD-10", None, own=4)]}, {})
    assert list(d["sprints"]) == ["S20"]


# ---------------------------------------------------------------- technical documents
def tdoc(key, ty="Story", att=(), desc="", comments=(), updated="2026-12-20T10:00:00.000+0530"):
    x = issue(key, ty); f = x["fields"]
    f["attachment"] = [{"filename": n} for n in att]
    f["description"] = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": desc}]}]} if desc else None
    f["comment"] = {"comments": [{"body": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": c}]}]}} for c in comments]}
    f["updated"] = updated
    return x


def run_docs(tmp, monkeypatch, issues, cov, remote=None, now=None):
    monkeypatch.setattr(R, "DATA", tmp); j = Jira({}, {x["key"]: x for x in issues}); j.remote = remote or {}
    monkeypatch.setattr(R, "api", j.api); monkeypatch.setattr(R, "search", j.search)
    res = R.build_tech_docs(cov, {}, now or dt.datetime(2026, 12, 23, 5, 0, tzinfo=dt.timezone.utc))
    return res, j, json.loads((tmp / "tech_docs.json").read_text())


COV = {"S25": [story("PROD-10", "PROD-1", tasks=(4,)), story("PROD-11", "PROD-1", tasks=(4,)), story("PROD-12", "PROD-2", tasks=(4,)), story("PROD-13", None, tasks=(4,)), story("PROD-14", "PROD-1", tasks=(4,))]}


def test_every_status_and_where(tmp_path, monkeypatch):
    docs = [tdoc("PROD-1", "Epic", desc="Plan: https://www.notion.so/Epic-plan-123"),
            tdoc("PROD-2", "Epic"),
            tdoc("PROD-10", att=["Backend plan.pdf"]),
            tdoc("PROD-11"),                                                                    # nothing of its own, its epic has a link
            tdoc("PROD-12", desc="Technical documentation: not required for this story."),
            tdoc("PROD-13", comments=["See https://claude.ai/artifact/abc"]),
            tdoc("PROD-14", desc="Notes about the work.")]
    res, j, out = run_docs(tmp_path, monkeypatch, docs, COV, remote={"PROD-14": [{"object": {"url": "https://docs.google.com/document/d/1"}}]})
    assert {k: v["status"] for k, v in res.items()} == {"PROD-10": "exists", "PROD-11": "via_epic", "PROD-12": "not_required", "PROD-13": "exists", "PROD-14": "exists", "PROD-1": "exists", "PROD-2": "missing"}
    assert res["PROD-10"]["where"] == ["attachment"] and res["PROD-10"]["names"] == ["Backend plan.pdf"]
    assert res["PROD-13"]["where"] == ["comment link"] and res["PROD-14"]["where"] == ["remote link"] and res["PROD-1"]["where"] == ["description link"]
    assert res["PROD-11"]["where"] == ["description link"] and res["PROD-11"]["names"] == ["www.notion.so"]
    assert set(out) == {"asOf", "calls", "stories", "epics", "evidence"} and set(out["stories"]) == {"PROD-10", "PROD-11", "PROD-12", "PROD-13", "PROD-14"} and set(out["epics"]) == {"PROD-1", "PROD-2"}
    assert {"status", "where", "names"} == set(out["stories"]["PROD-10"])


def test_not_required_then_a_file_is_attached_later_counts_as_exists(tmp_path, monkeypatch):
    d = tdoc("PROD-12", desc="Technical documentation: not required.")
    cov = {"S25": [story("PROD-12", None, tasks=(4,))]}
    res, _, _ = run_docs(tmp_path, monkeypatch, [d], cov); assert res["PROD-12"]["status"] == "not_required"
    d["fields"]["attachment"] = [{"filename": "design.md"}]; d["fields"]["updated"] = "2026-12-23T09:00:00.000+0530"
    res, _, _ = run_docs(tmp_path, monkeypatch, [d], cov); assert res["PROD-12"]["status"] == "exists" and res["PROD-12"]["names"] == ["design.md"]


def test_unchanged_tickets_cost_no_remote_link_calls_but_a_changed_one_does(tmp_path, monkeypatch):
    docs = [tdoc("PROD-10"), tdoc("PROD-11")]; cov = {"S25": [story("PROD-10", None, tasks=(4,)), story("PROD-11", None, tasks=(4,))]}
    t0 = dt.datetime(2026, 12, 23, 5, 0, tzinfo=dt.timezone.utc)
    _, j1, _ = run_docs(tmp_path, monkeypatch, docs, cov, now=t0)
    assert sum("remotelink" in c for c in j1.calls) == 2
    _, j2, _ = run_docs(tmp_path, monkeypatch, docs, cov, now=t0 + dt.timedelta(hours=1))
    assert sum("remotelink" in c for c in j2.calls) == 0, "the cache is keyed by `updated`"
    docs[1]["fields"]["updated"] = "2026-12-23T11:00:00.000+0530"
    _, j3, _ = run_docs(tmp_path, monkeypatch, docs, cov, now=t0 + dt.timedelta(hours=2))
    assert [c for c in j3.calls if "remotelink" in c] == ["/rest/api/3/issue/PROD-11/remotelink"]
    _, j4, _ = run_docs(tmp_path, monkeypatch, docs, cov, now=t0 + dt.timedelta(hours=20))
    assert sum("remotelink" in c for c in j4.calls) == 2, "links are re-read after the time limit, because adding a link may not change `updated`"


def test_only_sprint_24_and_later_are_checked(tmp_path, monkeypatch):
    res, _, _ = run_docs(tmp_path, monkeypatch, [tdoc("PROD-10"), tdoc("PROD-9")], {"S23": [story("PROD-9", None, tasks=(1,))], "S24": [story("PROD-10", None, tasks=(1,))]})
    assert list(res) == ["PROD-10"]


def test_coverage_carries_the_document_status(tmp_path, monkeypatch):
    docs = {"PROD-10": {"status": "exists", "where": ["attachment"], "names": ["a.pdf"]}}
    d, _ = cover(tmp_path, monkeypatch, {"S25": [story("PROD-10", None, tasks=(4,))]}, {}, docs=docs)
    r = d["sprints"]["S25"]["stories"][0]; assert (r["doc"], r["doc_where"], r["doc_names"]) == ("exists", ["attachment"], ["a.pdf"])
