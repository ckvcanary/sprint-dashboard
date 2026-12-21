"""The closing vocabulary is written in four places that must agree: CLAUDE.md, the Claude memory file, the retrospective scripts and the dashboard (data script, page lists and info boxes)."""
import importlib.util, pathlib, re
import pytest

pytestmark = pytest.mark.guard
ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
NOTES = [ROOT.parent / "CLAUDE.md", pathlib.Path.home() / ".claude/projects/-Users-chetankumarverma-Desktop-Jira-Agent/memory/status-vocabulary-done-deployed.md"]
KEYS = ("STORY_CLOSED", "TASK_CLOSED", "EPIC_CLOSED", "NEVER_CLOSED")


def rule(path):
    t = path.read_text(); out = {}
    for k in KEYS:
        m = re.search(r"^STATUS_RULE_" + k + r": (.+)$", t, re.M); assert m, (path.name, k); out[k] = {x.strip() for x in m.group(1).split(",")}
    return out


@pytest.mark.parametrize("path", NOTES, ids=["CLAUDE.md", "memory"])
def test_the_notes_say_the_same_as_the_data_script(path):
    if not path.exists(): pytest.skip(f"{path.name} is not on this machine")
    r = rule(path)
    assert r["STORY_CLOSED"] == set(R.STORY_DONE) and r["TASK_CLOSED"] == set(R.TASK_DONE) and r["EPIC_CLOSED"] == set(R.EPIC_DONE), (path.name, r)
    assert not r["NEVER_CLOSED"] & (set(R.STORY_DONE) | set(R.TASK_DONE) | set(R.EPIC_DONE)), "Technical Review and In Documentation close nothing"


def test_the_two_notes_agree_with_each_other():
    ok = [p for p in NOTES if p.exists()]
    if len(ok) < 2: pytest.skip("both notes are needed")
    assert rule(ok[0]) == rule(ok[1])


def test_the_retrospective_scripts_use_the_same_lists():
    f = ROOT.parent / "scripts" / "retro_build.py"
    if not f.exists(): pytest.skip("the retrospective scripts are not on this machine")
    t = f.read_text(); get = lambda name: {x.strip().strip('"') for x in re.search(name + r" = \{([^}]*)\}", t).group(1).split(",")}
    assert get("TASK_CLOSED") == set(R.TASK_DONE) and get("STORY_CLOSED") == set(R.STORY_DONE)
    d = ROOT.parent / "scripts" / "retro_data.py"; td = d.read_text(); assert {x.strip().strip('"') for x in re.search(r"TASK_CLOSED = \{([^}]*)\}", td).group(1).split(",")} == set(R.TASK_DONE)


def test_the_page_lists_and_info_boxes_match(page):
    L = page.evaluate("() => ({ task: TASK_CLOSED, story: STORY_CLOSED, epic: EPIC_CLOSED })")
    assert set(L["task"]) == set(R.TASK_DONE) and set(L["story"]) == set(R.STORY_DONE) and set(L["epic"]) == set(R.EPIC_DONE) and len(L["task"]) == len(set(L["task"]))
    tip = page.evaluate("() => { const t = TT.closed; return { note: t.note, groups: t.groups.map(g => [g[0], g[1]]) }; }")
    assert "Technical Review" not in str(tip) and "does not involve any deployment" in tip["note"] and "documentation-task" in tip["note"] and "documentation, reporting or audit work" in tip["note"]
    grp = dict(tip["groups"]); assert set(grp["User story"]) == set(R.STORY_DONE) and set(grp["Epic"]) == set(R.EPIC_DONE)
    assert [k for k in grp if k.startswith("Sub-task")] and set(grp[[k for k in grp if k.startswith("Sub-task")][0]]) == set(R.TASK_DONE)
    s = page.evaluate("() => TT.success.rows.map(r => r.join(' ')).join(' | ') + ' | ' + TT.success.note + ' | ' + JSON.stringify(TT.success.groups)"); assert "Technical Review" not in s and "does not involve any deployment" in s
