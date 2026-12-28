"""Generated retrospective: the India team's work counts and the story owner decides (Chetan, 24 Dec 2026), and the layout and wording checks catch what a reviewer would see.

India team: Nikita, Nitin, Chetan, Sumit, Aditi, Rushikesh, Abhishek. A user story owned by the India team counts with ALL its sub-tasks, also those done by Edgar,
Robert or anyone else. Under a story owned by someone outside the team only the India team's sub-tasks stay (the owner shows as 'Outside the India team'); a story
owned by others with no India sub-tasks leaves; unassigned work stays. People rows on the hours page are India team only. The filter runs once, in load_data."""
import json, os, pathlib, re
import pytest
from test_retro_pdf import RP, ROOT, synthetic, text_of, prender, recount_end

OTHERS = ("Edgar", "Robert")


def india_world(tmp):
    """The synthetic sprint plus every kind of foreign work: a U.S. sub-task inside an India story, a story whose only tasks are U.S., a U.S. story with no sub-tasks,
    a U.S. epic with only U.S. stories, an unassigned task, and U.S. lines in burndown, lateLogs, backlog, coverage and board memory."""
    d = synthetic(tmp); m = json.loads((d / "map.json").read_text()); b = json.loads((d / "burndown.json").read_text()); bl = json.loads((d / "backlog.json").read_text())
    m["epics"].append({"key": "PROD-2", "title": "U.S. epic", "a": "Robert", "s": "Backlog"})
    m["stories"][0]["tasks"].append({"key": "PROD-13", "t": "Edgar fix", "a": "Edgar", "h": 5.0, "s": "Deployed to UAT", "ty": "Story sub-task"})
    m["stories"][0]["tasks"].append({"key": "PROD-14", "t": "Nobody yet", "a": None, "h": 1.0, "s": "Backlog", "ty": "Sub-task"})
    m["stories"].append({"key": "PROD-50", "title": "India owner, U.S. tasks", "epic": None, "sprint": "S30", "a": "Sumit", "sp": 2, "own": 0, "s": "Backlog",
                         "tasks": [{"key": "PROD-51", "t": "U.S. one", "a": "Edgar", "h": 2.0, "s": "Backlog", "ty": "Sub-task"}, {"key": "PROD-52", "t": "U.S. two", "a": "Robert", "h": 2.0, "s": "Done", "ty": "Sub-task"}]})
    m["stories"].append({"key": "PROD-60", "title": "Workhappy story", "epic": "PROD-2", "sprint": "S30", "a": "Robert", "sp": 1, "own": 3, "s": "Backlog", "tasks": []})
    B = b["S30"]
    B["tasks"] += [{"k": "PROD-13", "a": "Edgar", "e": 5, "d": "2026-06-04", "ty": "Story sub-task"}, {"k": "PROD-14", "a": None, "e": 1, "d": None, "ty": "Sub-task"},
                   {"k": "PROD-51", "a": "Edgar", "e": 2, "d": None, "ty": "Sub-task"}, {"k": "PROD-52", "a": "Robert", "e": 2, "d": "2026-06-05", "ty": "Sub-task"}, {"k": "PROD-60", "a": "Robert", "e": 3, "d": None, "ty": "Story", "y": 1}]
    B["stories"] += [{"k": "PROD-50", "a": "Sumit", "d": None}, {"k": "PROD-60", "a": "Robert", "d": None}]; B["epics"].append({"k": "PROD-2", "a": "Robert", "d": None})
    B["people"]["Edgar"] = {"E": 5.0, "logs": {"2026-06-04": 5.0}}; B["people"]["Robert"] = {"E": 5.0, "logs": {"2026-06-05": 2.0}}
    B["lateLogs"] = [{"k": "PROD-13", "a": "Edgar", "d": "2026-06-20", "h": 2.0, "c": True}, {"k": "PROD-11", "a": "Nikita", "d": "2026-06-20", "h": 1.0, "c": True}]
    bl["items"].append({"k": "PROD-70", "t": "U.S. backlog story", "ty": "Story", "ep": None, "epT": "", "a": "Robert", "sp": 1, "s": "Backlog", "cr": "2026-06-01", "lab": [], "left": 30, "leftOn": "2026-06-12", "now": [],
                        "tasks": [{"k": "PROD-71", "t": "U.S. task", "a": "Robert", "s": "Backlog", "h": 3.0, "l": 0, "r": 3.0}], "nt": 1, "eo": 3.0, "lg": 0, "rem": 3.0})
    bl["items"][0]["tasks"].append({"k": "PROD-43", "t": "Edgar left with it", "a": "Edgar", "s": "Backlog", "h": 4.0, "l": 0, "r": 4.0})
    (d / "story_coverage.json").write_text(json.dumps({"sprints": {"S30": {"stories": [{"k": "PROD-10", "a": "Nikita"}, {"k": "PROD-60", "a": "Robert"}, {"k": "PROD-50", "a": "Sumit"}]}}}))
    (d / "board_memory.json").write_text(json.dumps({"rows": [      # rows without change events: the report keeps its "as now" basis, the filter still runs
                                                              {"k": "PROD-13", "ty": "Story sub-task", "sub": 1, "t": "Edgar fix", "p": "PROD-10", "ep": None, "a": "Edgar", "s": "Deployed to UAT", "sn": [30], "ns": 0, "oe": 5},
                                                              {"k": "PROD-11", "ty": "Sub-task", "sub": 1, "t": "Alpha one", "p": "PROD-10", "ep": None, "a": "Nikita", "s": "Done", "sn": [30], "ns": 0, "oe": 2},
                                                              {"k": "PROD-2", "ty": "Epic", "sub": 0, "t": "U.S. epic", "p": None, "ep": None, "a": "Robert", "s": "Backlog", "sn": [], "ns": 0, "oe": 0}]}))
    for n, o in (("map.json", m), ("burndown.json", b), ("backlog.json", bl)): (d / n).write_text(json.dumps(o))
    return d


def recount_owner_rule(d, sp):
    """Tasks committed and closed for a sprint with no change history, worked out again from the raw files with flat loops (independent of retro_pdf):
    each user story in the sprint (map.json with that sprint, backlog.json items that left it) decides who counts by its owner; a story with no sub-tasks is one task."""
    J = lambda n: json.loads((pathlib.Path(d) / n).read_text()); m, bl = J("map.json"), J("backlog.json"); n = int(sp[1:])
    IND = {"Nikita", "Nitin", "Chetan", "Sumit", "Aditi", "Rushikesh", "Abhishek"}; ours = lambda a: not a or a in IND
    STORY_OK = {"Done", "Deployed to Test", "Deployed to UAT", "Deployed to Prod"}; TASK_OK = STORY_OK | {"Fixed", "Invalid", "Deferred"}
    units = [(s["key"], s["a"], s["s"], [(t["key"], t["a"], t["s"]) for t in s["tasks"]]) for s in m["stories"] if s.get("sprint") == sp]
    units += [(i["k"], i["a"], i["s"], [(t["k"], t["a"], t["s"]) for t in i["tasks"]]) for i in bl["items"] if i.get("left") == n]
    committed = closed = 0
    for k, owner, st, kids in units:
        if not kids:
            if ours(owner): committed += 1; closed += st in STORY_OK
            continue
        keep = kids if ours(owner) else [x for x in kids if ours(x[1])]
        committed += len(keep); closed += sum(x[2] in TASK_OK for x in keep)
    return committed, closed


def test_the_story_owner_decides_in_every_file(tmp_path):
    D = RP.load_data(india_world(tmp_path))
    assert D["gone"] == {"PROD-60", "PROD-2", "PROD-70", "PROD-71"}, "only work under stories owned by others with no India sub-task leaves"
    assert {"PROD-10", "PROD-13", "PROD-14", "PROD-20", "PROD-30", "PROD-40", "PROD-43", "PROD-50", "PROD-51", "PROD-52", "PROD-1"}.isdisjoint(D["gone"]), "India stories keep every sub-task; unassigned work stays"
    m = D["map"]; keys = {s["key"] for s in m["stories"]} | {t["key"] for s in m["stories"] for t in s["tasks"]} | {e["key"] for e in m["epics"]}
    assert {"PROD-13", "PROD-14", "PROD-50", "PROD-51", "PROD-52"} <= keys and not keys & D["gone"]
    B = D["bd"]["S30"]
    assert set(B["people"]) == {"Nikita", "Sumit"}, "people outside the team never get a row on the hours page"
    assert {"PROD-13", "PROD-51", "PROD-52"} <= {x["k"] for x in B["tasks"]} and not {x["k"] for x in B["tasks"] + B["stories"] + B["epics"]} & D["gone"]
    assert [x["k"] for x in B["lateLogs"]] == ["PROD-11"], "hours notes are per person, India team only"
    assert [i["k"] for i in D["backlog"]["items"]] == ["PROD-40"] and {t["k"] for t in D["backlog"]["items"][0]["tasks"]} == {"PROD-41", "PROD-42", "PROD-43"}
    assert [x["k"] for x in D["coverage"]["sprints"]["S30"]["stories"]] == ["PROD-10", "PROD-50"]
    assert [r["k"] for r in D["memory"]["rows"]] == ["PROD-13", "PROD-11"]


def test_the_report_counts_others_only_under_india_stories(tmp_path):
    d = india_world(tmp_path); D = RP.load_data(d); M = RP.model(D, "S30")
    assert (M["committed"], M["closed"]) == recount_owner_rule(d, "S30") == (11, 5), "6 plain tasks + PROD-13, 14, 43 (India stories) + PROD-51, 52 (Sumit's story); 13 and 52 are closed"
    assert {"PROD-13", "PROD-43", "PROD-51", "PROD-52"} <= set(M["tasks"]) and "PROD-50" in M["stories"] and not {"PROD-60", "PROD-70", "PROD-71"} & set(M["tasks"]) and "PROD-2" not in M["epics"]
    base = RP.model(RP.load_data(synthetic(tmp_path / "plain")), "S30")
    assert [p["name"] for p in M["people"]] == [p["name"] for p in base["people"]] and not {"Edgar", "Robert"} & {p["name"] for p in M["people"]}, "no person row for Edgar or Robert"
    t = text_of(RP.build_html(M)[0])
    for word in ("Workhappy", "U.S. backlog story", "PROD-60 (", "PROD-70 (", "PROD-2 ("): assert word not in t, word
    assert "Unassigned" in t and "PROD-14 (task)" in t and "PROD-51 (task)" in t and "PROD-43 (task)" in t


def test_an_epic_kept_for_india_work_never_names_its_us_owner(tmp_path):
    d = india_world(tmp_path); m = json.loads((d / "map.json").read_text())
    m["stories"].append({"key": "PROD-80", "title": "India work under the U.S. epic", "epic": "PROD-2", "sprint": "S30", "a": "Robert", "sp": 1, "own": 0, "s": "Backlog", "tasks": [{"key": "PROD-81", "t": "India task", "a": "Aditi", "h": 2.0, "s": "Backlog", "ty": "Sub-task"}]})
    (d / "map.json").write_text(json.dumps(m)); b = json.loads((d / "burndown.json").read_text()); b["S30"]["tasks"].append({"k": "PROD-81", "a": "Aditi", "e": 2, "d": None, "ty": "Sub-task"}); (d / "burndown.json").write_text(json.dumps(b))
    D = RP.load_data(d); M = RP.model(D, "S30")
    assert "PROD-2" in M["epics"] and "PROD-80" in M["stories"] and "PROD-81" in M["tasks"] and M["epics"]["PROD-2"]["a"] == RP.OUTSIDE == M["stories"]["PROD-80"]["a"]
    t = text_of(RP.build_html(M)[0]); assert "Robert" not in t and "Outside the India team" in t


def test_the_switch_keeps_everyone_for_comparisons(tmp_path):
    D = RP.load_data(india_world(tmp_path), india_team=False); assert D["gone"] == set() and "Edgar" in D["bd"]["S30"]["people"]


def test_real_data_the_story_owner_decides():
    D = RP.load_data(ROOT / "data")
    s25 = RP.model(D, "S25"); edgar = {"PROD-4013", "PROD-4015", "PROD-4016", "PROD-4019", "PROD-4020", "PROD-4021", "PROD-4022"}
    assert {k for k, t in s25["tasks"].items() if t["story"] == "PROD-4048"} == edgar | {"PROD-4014", "PROD-4017"}, "PROD-4048 (Sumit) keeps Edgar's seven sub-tasks"
    assert (s25["committed"], s25["closed"]) == (66, 66) == recount_end(D, "S25")[2:4]      # 25 Dec: PROD-4039 and its tasks were deleted in Jira, so the verified Sprint 25 is 66 of 66
    for sp in ("S24", "S25", "S26"):
        M = RP.model(D, sp); t = text_of(RP.build_html(M)[0])
        assert all(p["name"] in RP.INDIA for p in M["people"]), (sp, "people rows are the India team only")
        assert all(x["a"] in RP.INDIA + (RP.OUTSIDE, None) for x in list(M["stories"].values()) + list(M["epics"].values()))
        for x in M["tasks"].values():      # a task of someone else counts only under an India-owned story
            if x["a"] and x["a"] not in RP.INDIA: assert x["story"] in M["stories"] and M["stories"][x["story"]]["a"] in RP.INDIA, (sp, x["key"])


# ------------------------------------------------------------------ the checks catch what a reviewer would see
def page(body):
    return '<html><style>' + RP.CSS + '</style><body><section class="page"><div class="hd"><div class="num">1</div><div class="cap">X</div><div class="ttl">t</div></div><div class="body">' + body + '</div><div class="foot"><span>a</span><span>b</span><span>3</span></div></section></body></html>'


@pytest.mark.parametrize("text,word", [("Sumit has 1 tasks open", "plural after 1"), ("3 open task left", "singular after 3"), ("Logged 12.25 h", "more than one decimal"),
                                       ("The team logged 1240 hours", "thousands without a comma"), ("The team logged 1,240.5 hours and 1 task", None)])
def test_the_text_check_catches_number_and_plural_slips(text, word):
    p = RP.text_problems(page(f"<p>{text}</p>"))
    assert (any(word in x for x in p) if word else p == []), (text, p)


def test_the_layout_check_catches_uneven_borders_misaligned_columns_a_lonely_group_row_and_a_broken_code():
    os.environ["RETRO_CHANNEL"] = "chrome"
    cols = RP.norm([("A", 300, "left"), ("B", 300, "left"), ("C", 411, "right")])
    good = RP.table_html(cols, [dict(cells=[RP.cell("one"), RP.cell("two"), RP.cell("3")]), dict(cells=[RP.cell("four"), RP.cell("five"), RP.cell("6")])])
    assert prender(page(good), None) == []
    uneven = good.replace('<td style="text-align:left" class="">four', '<td style="text-align:left;border-bottom-width:3px" class="">four')
    assert any("different weights" in x for x in prender(page(uneven), None))
    shifted = good.replace('<td style="text-align:right" class="">6', '<td style="text-align:left" class="">6')
    assert any("not aligned the same" in x for x in prender(page(shifted), None))
    lonely = RP.table_html(cols, [dict(cells=[RP.cell("one"), RP.cell("two"), RP.cell("3")]), dict(cls="grp", cells=[RP.cell("Epic"), RP.cell("x"), RP.cell("")])])
    assert any("group header row is the last row" in x for x in prender(page(lonely), None))
    broken = f'<div style="width:14px;font-size:14px">Remote {RP.E("I-9")} now</div>'.replace('class="nb"', 'class="nb" style="white-space:normal"')
    assert any("short code is broken" in x for x in prender(page(broken), None))


def test_a_continued_table_page_with_one_row_is_flagged():
    cols = RP.norm([("A", 500, "left"), ("B", 511, "left")])
    one = RP.table_html(cols, [dict(cells=[RP.cell("only"), RP.cell("row")])])
    h = page(one).replace('<div class="cap">X</div>', '<div class="cap">X</div><div class="part">PART 2 OF 2</div>')
    assert not any("single row" in x for x in RP.text_problems(h)), "a table alone on its page is not a continuation"      # 28 Dec: only a table whose title repeats on a neighbouring page can leave one row alone
    first = page(one).replace('<div class="cap">X</div>', '<div class="cap">X</div><div class="part">PART 1 OF 2</div>')
    sec = lambda x: re.search(r'<section class="page">.*?</section>', x, re.S).group(0)
    both = first.replace("</section>", "</section>" + sec(h), 1)
    assert any("single row" in x for x in RP.text_problems(both))


def test_codes_like_i9_never_break_and_keys_keep_their_label():
    assert RP.E("Remote I-9 and W-4") == 'Remote <span class="nb">I-9</span> and <span class="nb">W-4</span>' and RP.E("PROD-3981") == "PROD-3981"


def test_hours_print_with_one_decimal_and_thousands_commas():
    assert [RP.hrs(x) for x in (0, 7, 7.5, 1240, 1240.5, 12345.25)] == ["0", "7", "7.5", "1,240", "1,240.5", "12,345.2"]
