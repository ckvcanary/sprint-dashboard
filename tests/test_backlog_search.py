"""The search box on the Backlog page: what it finds, how it shows it, and that it never gets in the way of typing (focus, caret, a phone keyboard, odd characters, a long list)."""
import pytest

pytestmark = pytest.mark.guard


def item(k, t, a, left, tasks=(), now=(), s="Backlog", ep=None, epT=None, eo=0, sp=None, cr="2026-12-10", lab=()):
    ts = [{"k": x[0], "t": x[1], "a": x[2], "s": x[3], "h": x[4], "l": 0, "r": x[5]} for x in tasks]
    return {"k": k, "t": t, "ty": "Story", "ep": ep, "epT": epT, "a": a, "sp": sp, "s": s, "cr": cr, "lab": list(lab), "left": left, "leftOn": "2026-12-01", "now": list(now), "tasks": ts, "nt": len(ts), "eo": eo, "lg": 0, "rem": sum(x["r"] for x in ts) if ts else eo}


ITEMS = [
    item("PROD-5001", "New Employers Complete Zippy ATS Registration", "Nikita", 26, [("PROD-5011", "Signup form", "Nikita", "In Progress", 8, 6), ("PROD-5012", "Email verification", "Nikita", "Backlog", 4, 4)], ep="PROD-5900", epT="Self-Serve Employer Registration", sp=3),
    item("PROD-5002", "Remote I-9 Fixes for Onboarding", "Sumit", 25, [("PROD-5021", "Fix login redirect", "Aditi", "Backlog", 6, 6)], now=[26], s="In Testing"),
    item("PROD-5003", "Care Advantage Employees Finish Onboarding", "Sumit", 25, [("PROD-5031", "Phone sign-in screen", "Sumit", "In Testing", 5, 1)]),
    item("PROD-5004", "Indeed Job Postings Reach Applicants", "Nikita", 24, eo=8),
    item("PROD-5005", "Retail Q Device Layout", "Abhishek", 24, [("PROD-5051", "Layout editor", "Rushikesh", "Backlog", 10, 10)]),
    item("PROD-5006", "An idea with no tasks and no estimate", "Aditi", 24),
    item("PROD-5007", "Shared Login Service", "Aditi", 23, [("PROD-5071", "Token service", "Aditi", "Research", 16, 16)]),
    item("PROD-5008", "Fix <img src=x onerror=window.__pwn=1> in the report & \"quotes\"", "Chetan", 23, eo=2),
]
NOTES = {"PROD-5007": {"S23": "The team focused on Care Advantage"}}


@pytest.fixture
def bk(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort())      # nothing may be loaded behind the made-up list's back
    show(pg, ITEMS); return pg


def show(pg, items, notes=NOTES):
    pg.evaluate("""([bk, bkn]) => { BK = bk; BKN = bkn; bkQ = ''; bkSprint = 'All'; bkWho = 'Everyone'; bkWhere = 'All'; bkOpen.clear(); bkShut.clear(); tab = 'backlog'; show(); }""",
                [{"asOf": "2026-12-20T10:00:00Z", "from": 20, "sprints": {}, "items": items}, notes]); pg.wait_for_selector("#bkq")


def keys(pg): return pg.locator("#v-backlog tr[data-bkr]").evaluate_all("els => els.map(e => e.dataset.bkr)")
def search(pg, text): pg.fill("#bkq", text); pg.wait_for_timeout(220)
def summary(pg): return pg.locator("#v-backlog .bksum").inner_text().replace("\n", " ") if pg.locator("#v-backlog .bksum").count() else ""


# ---------------------------------------------------------------- the box
def test_the_search_box_is_labelled_and_sits_with_the_filters(bk):
    q = bk.locator("#bkq")
    assert q.get_attribute("type") == "search" and q.get_attribute("aria-label") == "Search the backlog" and q.get_attribute("autocomplete") == "off"
    assert q.get_attribute("placeholder") == "Ticket, title, epic, person or task" and q.get_attribute("spellcheck") == "false"
    assert bk.locator(".bksearch .fl").inner_text().strip().lower() == "search" and bk.locator(".bkbar #bkq").count() == 1
    assert len(keys(bk)) == 8 and summary(bk) == "", "nothing is filtered, so no summary line"


# ---------------------------------------------------------------- what it finds
@pytest.mark.parametrize("query,want", [
    ("zippy", ["PROD-5001"]), ("ZIPPY ats", ["PROD-5001"]), ("registration zippy", ["PROD-5001"]), ("zippy login", []),                  # every word, any order, any case
    ("5004", ["PROD-5004"]), ("prod-5004", ["PROD-5004"]),                                                                           # ticket number
    ("indeed", ["PROD-5004"]), ("self-serve", ["PROD-5001"]),                                                                         # title, epic title
    ("sumit", ["PROD-5002", "PROD-5003"]),                                                                                           # owner
    ("nikita", ["PROD-5001", "PROD-5004"]),                                                                                          # owner and task person
    ("rushikesh", ["PROD-5005"]),                                                                                                    # a task person who is not the owner
    ("in testing", ["PROD-5002", "PROD-5003"]),                                                                                      # story status and task status
    ("sprint 26", ["PROD-5002", "PROD-5001"]), ("sprint 23", ["PROD-5007", "PROD-5008"]),                                            # where it is now / where it left
    ("26", ["PROD-5001", "PROD-5002"]), ("24", ["PROD-5004", "PROD-5005", "PROD-5006"]), ("sprint 2", []),                           # a number is a whole number: 26 is not 2026, and Sprint 2 is not Sprint 26
    ("2026", ["PROD-5001", "PROD-5002", "PROD-5003", "PROD-5004", "PROD-5005", "PROD-5006", "PROD-5007", "PROD-5008"]), ("dec 2026", None),     # the reported date can be searched too
    ("focused on care", ["PROD-5007"]),                                                                                              # the reason it left
    ("token service", ["PROD-5007"]), ("prod-5051", ["PROD-5005"]), ("signup", ["PROD-5001"]),                                       # a task's title and key
    ("zzzz", []), ("   ", None),
])
def test_what_each_kind_of_word_finds(bk, query, want):
    search(bk, query); got = keys(bk)
    if want is None: assert len(got) == 8, "only spaces: no search"
    else: assert sorted(got) == sorted(want), (query, got)


def test_a_word_found_only_in_a_task_opens_the_story_and_marks_the_task(bk):
    search(bk, "email verification"); assert keys(bk) == ["PROD-5001"]
    b = bk.locator('[data-bko="PROD-5001"]'); assert b.get_attribute("aria-expanded") == "true"
    hit = bk.locator("tr.bkx.hit"); assert hit.count() == 1 and "PROD-5012" in hit.inner_text() and hit.locator("mark.bkm").count() >= 2
    b.click(); assert bk.locator('[data-bko="PROD-5001"]').get_attribute("aria-expanded") == "false", "a story the person closed stays closed while the words stay the same"
    search(bk, "email verification x"); search(bk, "email verification"); assert bk.locator('[data-bko="PROD-5001"]').get_attribute("aria-expanded") == "true", "new words open it again"


def test_a_word_found_in_the_story_itself_does_not_open_it(bk):
    search(bk, "zippy"); assert bk.locator('[data-bko="PROD-5001"]').get_attribute("aria-expanded") == "false" and bk.locator("tr.bkx").count() == 0


def test_stories_that_matched_are_counted_and_the_tiles_follow(bk):
    search(bk, "sumit"); assert summary(bk) == "2 of 8 user stories match “sumit” · Clear search"
    tiles = bk.evaluate("[...document.querySelectorAll('#v-backlog .pplstats .stat b')].map(b => b.innerText)")
    assert tiles[0] == "2" and tiles[1] == "2", tiles        # two stories, one open task each
    search(bk, "zippy"); assert summary(bk) == "1 of 8 user stories match “zippy” · Clear search"


def test_the_headings_follow_the_matches(bk):
    assert [h.strip().split("\n")[0] for h in bk.locator("#v-backlog h3.bkh").all_inner_texts()] == ["Moved out of Sprint 26", "Moved out of Sprint 25", "Moved out of Sprint 24", "Moved out of Sprint 23"]
    search(bk, "indeed"); assert [h.strip().split("\n")[0] for h in bk.locator("#v-backlog h3.bkh").all_inner_texts()] == ["Moved out of Sprint 24"]


def test_the_search_works_together_with_the_filters(bk):
    bk.select_option("#bkwho", "Nikita"); search(bk, "zippy"); assert keys(bk) == ["PROD-5001"]
    search(bk, "sumit"); assert keys(bk) == [] and "with these choices" in bk.locator("#v-backlog .empty").inner_text()
    bk.select_option("#bkwho", "Everyone"); assert sorted(keys(bk)) == ["PROD-5002", "PROD-5003"] and bk.input_value("#bkq") == "sumit", "the search is kept when a filter changes"
    bk.select_option("#bkwh", "sprint"); assert keys(bk) == ["PROD-5002"]
    bk.select_option("#bksp", "25"); assert keys(bk) == ["PROD-5002"]


def test_the_search_is_kept_when_you_leave_and_come_back(bk):
    search(bk, "zippy"); bk.evaluate("() => { tab = 'cap'; show(); }"); bk.evaluate("() => { tab = 'backlog'; show(); }")
    assert bk.input_value("#bkq") == "zippy" and keys(bk) == ["PROD-5001"]


# ---------------------------------------------------------------- how it shows it
def test_matched_words_are_marked_and_the_rest_of_the_text_is_safe(bk):
    search(bk, "img"); assert keys(bk) == ["PROD-5008"]
    assert bk.evaluate("window.__pwn") is None and bk.locator("#v-backlog img").count() == 0
    t = bk.locator("#v-backlog tr[data-bkr] .bkopen"); assert t.inner_text().startswith('Fix <img src=x onerror=window.__pwn=1> in the report & "quotes"')
    assert [m.strip().lower() for m in t.locator("mark.bkm").all_inner_texts()] == ["img"]
    search(bk, "ZIPPY"); assert [m for m in bk.locator("#v-backlog mark.bkm").all_inner_texts()] == ["Zippy"], "the text keeps its own spelling"
    search(bk, "ats registration"); assert len(bk.locator("#v-backlog mark.bkm").all_inner_texts()) == 3, "ATS, Registration and the epic's Registration"


@pytest.mark.parametrize("q", [".*", "(", "[a-", "\\", "a|b", "$^", "+?", "{1,", "<script>", "'; drop", "é", "🙂", "x" * 600])
def test_characters_that_mean_something_to_a_program_are_just_characters(bk, q):
    bk.fill("#bkq", q); bk.wait_for_timeout(220)
    assert not bk.errors and keys(bk) == [], q       # none of the stories has these characters, and nothing breaks
    assert bk.locator("#v-backlog .empty").inner_text().startswith("No backlog stories match")
    bk.fill("#bkq", ""); bk.wait_for_timeout(220); assert len(keys(bk)) == 8


def test_a_search_for_characters_the_story_has_finds_it(bk):
    search(bk, "<img"); assert keys(bk) == ["PROD-5008"]
    search(bk, "& \"quotes\""); assert keys(bk) == ["PROD-5008"]
    search(bk, "$"); assert keys(bk) == []


def test_no_match_says_so_and_offers_a_way_back(bk):
    search(bk, "zzzz"); assert keys(bk) == []
    assert bk.locator("#v-backlog .empty").inner_text() == "No backlog stories match “zzzz”. Check the spelling or try fewer words."
    assert summary(bk) == "0 of 8 user stories match “zzzz” · Clear search"
    bk.locator("#v-backlog .bkclr").click(); assert len(keys(bk)) == 8 and bk.input_value("#bkq") == ""


def test_the_clear_button_in_the_box_and_the_escape_key_clear_it(bk):
    search(bk, "zippy"); x = bk.locator(".bkq .bkqx"); assert x.count() == 1 and x.get_attribute("aria-label") == "Clear the search"
    x.click(); assert bk.input_value("#bkq") == "" and len(keys(bk)) == 8 and bk.evaluate("document.activeElement.id") == "bkq" and bk.locator(".bkq .bkqx").count() == 0
    search(bk, "zippy"); bk.focus("#bkq"); bk.keyboard.press("Escape"); assert bk.input_value("#bkq") == "" and len(keys(bk)) == 8 and bk.locator(".bkq .bkqx").count() == 0


# ---------------------------------------------------------------- typing is never in the way
def test_the_box_keeps_focus_and_its_caret_while_the_list_changes(bk):
    bk.click("#bkq"); bk.keyboard.type("zippy ats", delay=25); bk.wait_for_timeout(250)
    assert bk.evaluate("document.activeElement.id") == "bkq" and keys(bk) == ["PROD-5001"]
    bk.keyboard.press("Home"); bk.keyboard.press("ArrowRight"); bk.keyboard.press("ArrowRight"); bk.keyboard.type("X"); bk.wait_for_timeout(250)
    assert bk.input_value("#bkq") == "ziXppy ats" and bk.evaluate("document.getElementById('bkq').selectionStart") == 3, "typing in the middle keeps the caret where it is"


def test_the_box_itself_is_not_replaced_while_typing(bk):
    bk.evaluate("() => { window.__box = document.getElementById('bkq'); }")
    bk.click("#bkq"); bk.keyboard.type("zippy", delay=30); bk.wait_for_timeout(250)
    assert bk.evaluate("document.getElementById('bkq') === window.__box"), "a phone keyboard's word suggestions break when the box is replaced"
    search(bk, ""); assert bk.evaluate("document.getElementById('bkq') === window.__box")


def test_fast_typing_draws_the_list_once(bk):
    bk.evaluate("() => { window.__n = 0; const f = renderBacklog; window.renderBacklog = function () { window.__n++; return f.apply(this, arguments); }; }")
    bk.click("#bkq"); bk.keyboard.type("zippy ats", delay=15); bk.wait_for_timeout(300)
    assert bk.evaluate("window.__n") <= 2, "one redraw after the typing pauses, not one for every key"


def test_a_story_can_be_opened_while_a_search_is_on_without_losing_the_box(bk):
    search(bk, "sumit"); bk.evaluate("() => { window.__box = document.getElementById('bkq'); }")
    bk.locator('[data-bko="PROD-5002"]').click(); assert bk.locator('[data-bko="PROD-5002"]').get_attribute("aria-expanded") == "true" and bk.locator("tr.bkx").count() >= 1
    assert bk.evaluate("document.getElementById('bkq') === window.__box") and bk.input_value("#bkq") == "sumit"
    assert bk.evaluate("document.activeElement.dataset.bko") == "PROD-5002", "focus stays on the story that was opened"


def test_a_long_list_is_searched_quickly(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.route("**/data/**", lambda r: r.abort())
    big = [item(f"PROD-{20000 + i}", f"Story number {i} about registration and login", ["Nikita", "Sumit", "Aditi"][i % 3], 20 + i % 7, [(f"PROD-{90000 + i * 5 + j}", f"Task {j} of story {i}", "Nikita", "Backlog", 4, 4) for j in range(5)]) for i in range(3000)]
    show(pg, big)
    ms = pg.evaluate("() => { bkQ = 'prod-22999'; const t0 = performance.now(); renderBacklog(true); return performance.now() - t0; }")
    assert ms < 1500 and keys(pg) == ["PROD-22999"], (ms, keys(pg))
    ms = pg.evaluate("() => { bkQ = 'registration login'; const t0 = performance.now(); renderBacklog(true); return performance.now() - t0; }"); assert ms < 3000, ms


# ---------------------------------------------------------------- a phone
@pytest.fixture
def bkphone(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.route("**/data/**", lambda r: r.abort()); pg.route("**/api/**", lambda r: r.abort()); show(pg, ITEMS); return pg


def test_on_a_phone_the_search_comes_first_and_is_easy_to_use(bkphone):
    q = bkphone.locator("#bkq"); box = q.bounding_box(); first_select = bkphone.locator("#v-backlog [data-bkf]").bounding_box()      # the filters sit behind one Filters button under the search (PH-06)
    assert box["height"] >= 44 and box["width"] >= 300, box        # nearly the full width, a 44 px target
    assert box["y"] < first_select["y"], "the search sits above the filters on a phone"
    assert q.evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 16, "16 px or more, so a phone does not zoom the page when the box is touched"
    q.tap(); bkphone.keyboard.type("zippy", delay=20); bkphone.wait_for_timeout(250); assert keys(bkphone) == ["PROD-5001"]
    x = bkphone.locator(".bkq .bkqx"); xb = x.bounding_box(); assert xb["width"] >= 44 and xb["height"] >= 44, xb
    x.tap(); assert bkphone.input_value("#bkq") == "" and len(keys(bkphone)) == 8
    assert bkphone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_on_a_phone_the_summary_line_and_empty_state_fit(bkphone):
    search(bkphone, "zzzz"); assert bkphone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    box = bkphone.locator("#v-backlog .bkclr").bounding_box(); assert box["height"] >= 44, box
