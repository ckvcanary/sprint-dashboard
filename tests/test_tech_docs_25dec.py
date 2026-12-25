"""Technical documents, 25 Dec 2026 rule (researched on Sprints 22 to 26, attacked by a review agent). Every case here is a failure mode that agent named."""
import datetime as dt, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import tech_docs as TD

NOW = dt.datetime(2026, 12, 25, 12, 0, tzinfo=dt.timezone.utc)


def adf(*paras):
    return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in paras]}


def run(tickets, epic_of, subs=None, remote=None):
    """tickets: key -> fields. subs: parent -> [(key, filename, type, title)]."""
    def search(jql, fields):
        if jql.startswith("parent in"):
            out = []
            for par, L in (subs or {}).items():
                for k, fn, ty, title in L: out.append({"key": k, "fields": {"attachment": [{"filename": fn}], "issuetype": {"name": ty}, "summary": title, "parent": {"key": par}}})
            return out
        ks = jql[jql.index("(") + 1:-1].split(","); return [{"key": k, "fields": {"updated": "2026-12-20", **tickets[k]}} for k in ks if k in tickets]
    api = lambda path: [{"object": {"url": u}} for u in (remote or {}).get(path.split("/")[-2], [])]
    res, _, _ = TD.build(list(tickets), epic_of, search, api, {}, NOW); return res


def story(desc=(), att=(), comments=(), summary="Customers sign in with their phone"):
    return {"summary": summary, "attachment": [{"filename": a} for a in att], "description": adf(*desc) if desc else None,
            "comment": {"comments": [{"body": adf(c)} for c in comments]}}


def test_png_webp_mp4_zip_xlsx_never_count():
    r = run({"S": story(att=["shot.png", "a.webp", "v.mp4", "x.zip", "m.xlsx"])}, {"S": None}); assert r["S"]["status"] == "missing"


def test_real_document_files_count():
    for f in ("Plan.pdf", "Plan.PPTX", "plan.md", "Plan.docx"): assert run({"S": story(att=[f])}, {"S": None})["S"]["status"] == "exists", f


def test_forms_sheets_folders_pull_requests_jira_pages_short_links_rejected():
    for u in ("https://docs.google.com/forms/d/1/edit", "https://docs.google.com/spreadsheets/d/1/edit", "https://drive.google.com/drive/folders/1",
              "https://github.com/o/r/pull/3", "https://canaryai.atlassian.net/browse/PROD-1", "https://bit.ly/abc"):
        assert run({"S": story(desc=["Plan " + u])}, {"S": None})["S"]["status"] == "missing", u


def test_pdf_in_a_query_string_is_not_a_document():
    assert run({"S": story(desc=["see https://x.com/view?file=a.pdf"])}, {"S": None})["S"]["status"] == "missing"


def test_real_links_count_and_keep_their_form():
    r = run({"S": story(desc=["https://docs.google.com/document/d/1/edit"], comments=["https://www.notion.so/p-1"])}, {"S": None})["S"]
    assert r["status"] == "exists" and r["where"] == ["description link", "comment link"], r


def test_qa_bug_list_in_a_comment_is_not_a_technical_document():
    r = run({"S": story(summary="QA bugs: Dashboard", comments=["Bugs logged: https://docs.google.com/document/d/1/edit"])}, {"S": None}); assert r["S"]["status"] == "missing"


def test_not_required_is_read_from_its_own_section():
    d = ["Technical documentation", "Not required.", "Resources", "x"]
    assert run({"S": story(desc=d)}, {"S": None})["S"]["status"] == "not_required"


def test_dependency_not_required_below_the_heading_is_not_a_not_required_document():
    d = ["Technical documentation", "Backend plan in the epic", "Dependency", "Not required"]
    assert run({"S": story(desc=d)}, {"S": None})["S"]["status"] == "missing"


def test_not_required_for_one_part_only_is_not_not_required():
    assert TD.says_not_required("Technical documentation\nNot required for the UI part") is False and TD.says_not_required("Technical documentation: Not required for this story.") is True


def test_a_document_added_later_beats_not_required_in_every_form():
    d = ["Technical documentation", "Not required."]
    for kw in ({"att": ["Plan.pdf"]}, {"comments": ["https://docs.google.com/document/d/1/edit"]}):
        assert run({"S": story(desc=d, **kw)}, {"S": None})["S"]["status"] == "exists", kw
    assert run({"S": story(desc=d)}, {"S": None}, remote={"S": ["https://www.notion.so/p-1"]})["S"]["status"] == "exists"


def test_a_no_document_needed_comment_never_removes_a_document():
    r = run({"S": story(att=["Plan.pdf"], comments=["Technical documentation: not required"])}, {"S": None}); assert r["S"]["status"] == "exists"


def test_story_not_required_beats_the_epics_document():
    r = run({"S": story(desc=["Technical documentation", "Not required."]), "E": story(att=["Epic.pdf"])}, {"S": "E", "E": None}); assert r["S"]["status"] == "not_required" and r["E"]["status"] == "exists"


def test_story_with_no_text_uses_the_epics_document():
    r = run({"S": story(), "E": story(att=["Epic.pdf"])}, {"S": "E", "E": None}); assert r["S"]["status"] == "via_epic"


def test_an_epics_link_pasted_in_the_story_is_via_epic_not_its_own():
    link = "https://claude.ai/artifact/8ynKHHpzCBVd16seuW914Q"
    r = run({"S": story(desc=["Approved design " + link]), "E": story(desc=["Design " + link + "?sk=KEY"])}, {"S": "E", "E": None}); assert r["S"]["status"] == "via_epic", r


def test_a_pptx_on_a_sub_task_counts_and_shows_the_sub_task():
    r = run({"S": story()}, {"S": None}, subs={"S": [("PROD-3970", "Plan.pptx", "Story sub-task", "Readiness plan")]})["S"]
    assert r["status"] == "exists" and r["where"] == ["sub-task PROD-3970"] and r["names"] == ["Plan.pptx"], r


def test_sub_task_pdfs_xlsx_bug_and_qa_sub_tasks_are_ignored():
    for fn, ty, title in (("Checklist.pdf", "Story sub-task", "Lab test"), ("m.xlsx", "Story sub-task", "Plan"), ("Plan.pptx", "Bug sub-task", "Fix"), ("Plan.pptx", "Story sub-task", "QA round 1")):
        assert run({"S": story()}, {"S": None}, subs={"S": [("PROD-9", fn, ty, title)]})["S"]["status"] == "missing", (fn, ty, title)


def test_no_link_path_key_or_folder_is_stored():
    import json
    res = run({"S": story(desc=["https://claude.ai/artifact/ABC?sk=SECRET https://docs.google.com/document/d/SECRETID/edit"])}, {"S": None})
    t = json.dumps(res); assert "SECRET" not in t and "sk=" not in t, t


def test_sub_task_reads_cost_one_search_per_sixty_stories():
    n = {"c": 0}; tickets = {f"S{i}": story() for i in range(130)}
    def search(jql, fields):
        n["c"] += 1
        if jql.startswith("parent in"): return []
        ks = jql[jql.index("(") + 1:-1].split(","); return [{"key": k, "fields": {"updated": "2026-12-20", **tickets[k]}} for k in ks]
    TD.build(list(tickets), {k: None for k in tickets}, search, lambda p: [], {}, NOW); assert n["c"] == 3 + 3
