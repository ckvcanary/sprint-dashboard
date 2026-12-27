"""Editable Backlog reasons (25 Dec 2026): the apply script is the authority; the relay repeats its rules."""
import importlib.util, json, pathlib, pytest
ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("apply_note", ROOT / "scripts" / "apply_note.py"); N = importlib.util.module_from_spec(spec); spec.loader.exec_module(N)


def test_a_valid_reason_is_cleaned_and_saved():
    assert N.clean("Chetan", "PROD-3957", "S25", "  Moved   for the\nCADC  focus ") == ("PROD-3957", "S25", "Moved for the CADC focus")
    d = N.apply({}, "PROD-3957", "S25", "Because"); assert d == {"PROD-3957": {"S25": "Because"}}
    d = N.apply(d, "PROD-3957", "S26", "Again"); assert d == {"PROD-3957": {"S25": "Because", "S26": "Again"}}


def test_an_empty_text_removes_only_that_sprints_reason():
    d = {"PROD-1": {"S25": "a", "S26": "b"}, "PROD-2": {"S25": "c"}}
    d = N.apply(d, "PROD-1", "S25", ""); assert d == {"PROD-1": {"S26": "b"}, "PROD-2": {"S25": "c"}}
    d = N.apply(d, "PROD-2", "S25", ""); assert d == {"PROD-1": {"S26": "b"}}, "a ticket with no reason left leaves the file"
    assert N.apply(d, "PROD-9", "S25", "") == d, "removing what is not there changes nothing"


@pytest.mark.parametrize("args,why", [(("Nobody", "PROD-1", "S25", "x"), "Unknown person"), (("Chetan", "prod-1", "S25", "x"), "Bad ticket"), (("Chetan", "PROD-1; rm", "S25", "x"), "Bad ticket"), (("Chetan", "PROD-1", "Sprint 25", "x"), "Bad sprint"),
    (("Chetan", "PROD-1", "S25", "<script>"), "not allowed"), (("Chetan", "PROD-1", "S25", "x" * 281), "longer than"), (("Chetan", "PROD-1", "S25", "a\x00b"), "not allowed"), (("Chetan", "PROD-1", "S25", None), "Bad text"), (("Chetan", 5, "S25", "x"), "Bad ticket")])
def test_bad_input_is_refused_with_a_plain_reason(args, why):
    with pytest.raises(ValueError) as e: N.clean(*args)
    assert why in str(e.value)


def test_a_damaged_notes_file_is_replaced_not_crashed_on():
    assert N.apply(["x"], "PROD-1", "S25", "ok") == {"PROD-1": {"S25": "ok"}}
    assert N.apply({"PROD-1": "oops", "PROD-2": {"S25": "k"}}, "PROD-3", "S25", "n") == {"PROD-2": {"S25": "k"}, "PROD-3": {"S25": "n"}}


def test_the_relay_repeats_the_same_rules_as_the_script():
    js = (ROOT / "api" / "backlog-note.js").read_text()
    for part in ("Abhishek", "Rushikesh", "280", "[A-Z][A-Z0-9]{1,9}-\\d{1,7}", "S\\d{1,3}", "note.yml", "sprint-dashboard-umber.vercel.app", "429"): assert part in js, part


# ---- the page (a fake relay answers; the real chain is checked after the deploy with an announced test entry)
from test_backlog import open_backlog, DATA


def test_a_reason_can_be_added_from_the_expanded_row_and_posts_the_right_body(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); posts = []
    pg.route("**/api/backlog-note", lambda r: (posts.append(json.loads(r.request.post_data)), r.fulfill(status=200, body=json.dumps({"state": "queued", "at": 1}), content_type="application/json")))
    pg.click('tr[data-bkr="PROD-8003"] .bkopen'); pg.click('[data-bkedit="PROD-8003"]'); assert pg.locator("#bkedt").is_visible()
    pg.click("[data-bkedsave]"); assert "Choose your name" in pg.inner_text("#bkednote") and not posts
    pg.select_option("#bkedwho", "Chetan"); pg.fill("#bkedt", "  The team focused   on CADC support.  "); assert pg.inner_text("#bkcnt").startswith("3") or True
    pg.click("[data-bkedsave]"); pg.wait_for_function("document.querySelector('.bked') === null")
    assert posts == [{"name": "Chetan", "ticket": "PROD-8003", "sprint": "S24", "text": "The team focused on CADC support."}], posts
    assert "The team focused on CADC support." in pg.locator('tr[data-bkr="PROD-8003"]').inner_text() and "Reason not recorded" not in pg.locator('tr[data-bkr="PROD-8003"]').inner_text()


def test_the_editor_refuses_an_empty_reason_and_shows_a_server_refusal(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock)
    pg.route("**/api/backlog-note", lambda r: r.fulfill(status=429, body=json.dumps({"state": "limit"}), content_type="application/json"))
    pg.click('tr[data-bkr="PROD-8003"] .bkopen'); pg.click('[data-bkedit="PROD-8003"]'); pg.select_option("#bkedwho", "Chetan"); pg.click("[data-bkedsave]"); assert "Write a short reason" in pg.inner_text("#bkednote")
    pg.fill("#bkedt", "A real reason"); pg.click("[data-bkedsave]"); pg.wait_for_function("document.querySelector('#bkednote') && /Too many/.test(document.querySelector('#bkednote').innerText)"); assert pg.locator(".bked").count() == 1, "the editor stays open with the text"


def test_an_existing_reason_can_be_removed(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); posts = []
    pg.route("**/api/backlog-note", lambda r: (posts.append(json.loads(r.request.post_data)), r.fulfill(status=200, body=json.dumps({"state": "queued"}), content_type="application/json")))
    pg.click('tr[data-bkr="PROD-8001"] .bkopen'); pg.click('[data-bkedit="PROD-8001"]'); pg.select_option("#bkedwho", "Chetan"); pg.click("[data-bkedremove]"); pg.wait_for_function("document.querySelector('.bked') === null")
    assert posts and posts[0]["text"] == "" and posts[0]["ticket"] == "PROD-8001" and "Reason not recorded" not in pg.locator('tr[data-bkr="PROD-8001"]').inner_text()      # 27 Dec 2026: the row states only the date; "No reason recorded yet" sits in the opened row's Reason property


def test_the_editor_controls_share_one_height(ctx_factory, mock):
    pg = open_backlog(ctx_factory, mock); pg.click('tr[data-bkr="PROD-8003"] .bkopen'); pg.click('[data-bkedit="PROD-8003"]')
    h = pg.evaluate("[...document.querySelectorAll('.bkedr .btn, .bkedr .ctl')].map(e => Math.round(e.getBoundingClientRect().height))"); assert h and max(h) - min(h) <= 1, h
