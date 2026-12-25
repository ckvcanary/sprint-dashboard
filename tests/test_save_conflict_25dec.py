"""25 Dec 2026: two pulls saved at nearly the same time; the second hit a conflict in data/runs.json and its retries failed because the
conflicted rebase was never undone. The workflow now checks out the newest main, undoes a failed rebase, rebuilds on the newest main and
merges the pull log with scripts/merge_runs.py."""
import json, pathlib, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import merge_runs as m


def test_merge_keeps_every_row_once_in_time_order_and_prefers_the_fuller_row():
    a = [{"at": "2026-12-24T19:33:00Z", "trigger": "manual", "run": 1}, {"at": "2026-12-24T13:20:00Z", "trigger": "scheduled", "run": 0}]
    b = [{"at": "2026-12-24T19:33:00Z", "trigger": "manual", "run": 1, "src": "button"}, {"at": "2026-12-24T19:33:20Z", "trigger": "scheduled", "run": 2}]
    r = m.merge(a, b)
    assert [x["at"] for x in r] == sorted(x["at"] for x in r) and len(r) == 3
    assert r[1]["src"] == "button"


def test_merge_script_rewrites_the_target_file(tmp_path):
    t, o = tmp_path / "t.json", tmp_path / "o.json"
    t.write_text(json.dumps([{"at": "2026-12-24T10:00:00Z", "trigger": "scheduled", "run": 5}]))
    o.write_text(json.dumps([{"at": "2026-12-24T11:00:00Z", "trigger": "manual", "run": 6}]))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_runs.py"), str(t), str(o)], check=True)
    assert len(json.loads(t.read_text())) == 2


def test_workflow_checks_out_main_and_undoes_a_failed_rebase():
    wf = (ROOT / ".github" / "workflows" / "refresh.yml").read_text()
    assert "ref: main" in wf.split("Restore the previous pull")[0]
    save = wf.split("Save data and the pull log")[1].split("pages:")[0]
    assert "git rebase --abort" in save and "reset -q --hard origin/main" in save and "merge_runs.py" in save
    for hand in ("leave.json", "backlog_notes.json"): assert hand in save, "hand-written files keep main's copy"
