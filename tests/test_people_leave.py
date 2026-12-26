"""People tab (epic, user story, task for each person), the leave calendar, the leave relay and the script that writes leave.json"""
import datetime as dt, json, pathlib, re, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import apply_leave

pytestmark = pytest.mark.guard


def texts(pg, sel): return [" ".join(t.split()) for t in pg.locator(sel).all_inner_texts()]


def open_people(page, who=None):
    page.click('[data-tab="people"]'); page.wait_for_selector(".pplpick")
    if who: page.click(f'[data-pw="{who}"]')


# ---------------- People tab ----------------
def open_people(page, who=None, view=None):
    page.click('[data-tab="people"]'); page.wait_for_selector("#pplwho")
    if who: page.select_option("#pplwho", who)
    if view: page.click(f'[data-pv="{view}"]')


def test_person_is_a_drop_down_not_a_row_of_names(page):
    open_people(page)
    assert page.locator("#pplwho option").all_inner_texts() == ["Everyone", "Aditi", "Nikita", "Sumit"] and page.locator("#v-people button[data-pw]").count() == 0
    assert texts(page, ".pplbar2 .seg button") == ["Epics", "User stories", "Tasks", "All levels"] and page.locator("#v-people h2.pgtitle").inner_text() == "Scrum" and page.locator("#fsprint").is_visible()


def edgar_page(ctx_factory, mock):
    pg = ctx_factory()
    def mapj(route):
        r = route.fetch(); d = r.json()
        for st in d["stories"]:
            if st["key"] == "PROD-9102": st["tasks"][1]["a"] = "Edgar"           # Session tests, was Aditi's
        d["stories"].append({"key": "PROD-9190", "title": "Story owned by Edgar", "epic": None, "sprint": "S24", "a": "Edgar", "sp": 2, "own": 4, "s": "Backlog", "tasks": []})
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/map.json*", mapj); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); return pg


def test_edgar_is_never_named_or_a_person_but_his_work_on_india_stories_counts(ctx_factory, mock):
    pg = edgar_page(ctx_factory, mock); open_people(pg)
    assert pg.locator("#pplwho option").all_inner_texts() == ["Everyone", "Aditi", "Nikita", "Sumit"], "names only, no counts, no Edgar"
    for v in ("tree", "epic", "story", "task"):
        pg.click(f'[data-pv="{v}"]'); assert "PROD-9190" not in pg.locator("#v-people").inner_text() and "Outside the India team" not in pg.locator("#v-people").inner_text(), v      # 25 Dec 2026: his own story leaves; no label replaces a name
    # Story owner decides (Chetan, 24 Dec 2026; before: Edgar's work was left out everywhere): his sub-task PROD-9122 under Sumit's story counts and is listed,
    # shown as 'Outside the India team', never by name; his own story with no sub-tasks (PROD-9190) leaves, and he is never a person in the picker
    pg.click('[data-pv="tree"]'); assert texts(pg, ".ptr .k, .ps.solo > summary .kk") == ["PROD-9121", "PROD-9122", "PROD-9111", "PROD-9112", "PROD-9113", "PROD-9103"], "his sub-task of an India story counts; his own story is left out"
    assert "2 of 2 tasks" in pg.locator(".ps > summary .pm >> nth=0").inner_text(), "the story counts every sub-task, his too"
    assert "Edgar" in pg.locator("#v-people").inner_text() and "Outside the India team" not in pg.locator("#v-people").inner_text()      # 25 Dec 2026 (Chetan): the sub-task owner of an India story is shown by name
    assert texts(pg, ".pplstats .stat b")[:3] == ["1 of 2", "1 of 3", "3 of 6"]


def test_all_levels_shows_every_epic_story_and_task(page):
    open_people(page, view="tree")
    nokey = lambda xs: [re.sub(r"^PROD-\d+", "", x) for x in xs]
    assert nokey(texts(page, ".pe > summary .tt")) == ["Shared Microservices", "Zippy ATS Registration", "Stories without an epic"] and texts(page, ".pe > summary .tt")[0].startswith("PROD-")
    assert nokey(texts(page, ".ps > summary .tt")) == ["Login Microservice, Build and Deliver", "Free Plan, Usage Limits and Upgrade Flow", "Tracker story without points"] and all(x.startswith("PROD-") for x in texts(page, ".ps > summary .tt"))
    assert texts(page, ".ptr .k, .ps.solo > summary .kk") == ["PROD-9121", "PROD-9122", "PROD-9111", "PROD-9112", "PROD-9113", "PROD-9103"]      # D19: the story with no sub-tasks is its own single row
    assert texts(page, ".pplstats .stat b")[:3] == ["1 of 2", "1 of 3", "3 of 6"]


def test_epic_and_user_story_labels_have_one_size(page):
    open_people(page, view="tree")
    boxes = page.evaluate("[...document.querySelectorAll('.kb')].map(e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return [Math.round(r.width), Math.round(r.height), c.fontSize, c.fontWeight]; })")
    assert len(boxes) == 6 and len({tuple(b) for b in boxes}) == 1, boxes
    titles = page.evaluate("[...document.querySelectorAll('.pe > summary .tt')].map(e => Math.round(e.getBoundingClientRect().left))"); assert len(set(titles)) == 1, "epic titles line up"
    st = page.evaluate("[...document.querySelectorAll('.ps > summary .tt')].map(e => Math.round(e.getBoundingClientRect().left))"); assert len(set(st)) == 1, "story titles line up"


def test_all_levels_has_one_filter_only_and_every_level_open(page):
    open_people(page, view="tree")
    assert page.locator("[data-depth]").count() == 0 and "Epics only" not in page.locator("#v-people").inner_text() and "Everything" not in page.locator("#v-people").inner_text()
    assert texts(page, ".pplbar2 .seg button") == ["Epics", "User stories", "Tasks", "All levels"]
    assert page.evaluate("[...document.querySelectorAll('.pe, .ps')].every(d => d.open)") and page.locator(".ptr:visible").count() == 5      # D19 (25 Dec 2026): the story with no sub-tasks has no extra task row
    page.click(".ps > summary >> nth=0"); assert page.locator(".ptr:visible").count() == 5 - 2, "a story can still be folded by clicking it"


def test_open_all_and_close_all_work_on_every_epic_and_user_story(page):
    open_people(page, view="tree"); st = lambda sel: page.evaluate(f"[...document.querySelectorAll('{sel}')].map(d => d.open)")
    assert texts(page, ".pfold button") == ["Expand all", "Collapse all"] and all(st(".pe")) and all(st(".ps"))
    page.click('[data-fold="close"]'); assert not any(st(".pe")) and not any(st(".ps")) and page.locator(".pe > summary:visible").count() == 3 and page.locator(".ps:visible, .ptr:visible").count() == 0, "only the epics are left"
    page.click(".pe > summary >> nth=0"); assert page.locator(".ps > summary:visible").count() == 1 and page.locator(".ptr:visible").count() == 0, "an epic opened by hand shows its closed user stories"
    page.click('[data-fold="open"]'); assert all(st(".pe")) and all(st(".ps")) and page.locator(".ptr:visible").count() == 5
    page.click('[data-fold="close"]'); page.select_option("#pplwho", "Nikita"); assert not any(st(".pe")), "the choice is kept when the person changes"
    page.click('[data-fold="open"]'); assert page.locator(".ptr:visible").count() == 3


def test_open_all_and_close_all_only_exist_in_all_levels(page):
    open_people(page, view="epic"); assert page.locator(".pfold").count() == 0
    for v in ("story", "task"): page.click(f'[data-pv="{v}"]'); assert page.locator(".pfold").count() == 0
    page.click('[data-pv="tree"]'); assert page.locator(".pfold").is_visible() and page.locator("[data-depth]").count() == 0


def test_open_all_and_close_all_on_a_phone(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="people"]'); pg.wait_for_selector(".pfold")
    b = pg.locator(".pfold button"); assert b.count() == 2 and all(x["height"] >= 36 and x["x"] + x["width"] <= 390 for x in (b.nth(0).bounding_box(), b.nth(1).bounding_box()))
    pg.click('[data-fold="close"]'); assert pg.locator(".ps > summary:visible").count() == 0 and pg.locator(".pe > summary:visible").count() == 3
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def test_epics_are_pink_user_stories_green_and_tasks_blue_in_every_view(page):
    col = lambda css, prop="backgroundColor": page.evaluate("(a) => { const e = document.createElement('i'); e.style[a[1]] = 'var(' + a[0] + ')'; document.body.appendChild(e); const v = getComputedStyle(e)[a[1]]; e.remove(); return v; }", [css, prop])
    epic, story, taskInk = col("--epic"), col("--story"), col("--taskInk", "color")
    open_people(page, view="tree")
    bg = lambda sel: page.evaluate("s => getComputedStyle(document.querySelector(s)).backgroundColor", sel)
    assert bg(".pe") == epic and bg(".ps") == story and bg(".kb.e") == epic and bg(".kb.s") == story
    assert page.evaluate("getComputedStyle(document.querySelector('.ptasks .ptr .k')).color") == taskInk
    page.click('[data-pv="epic"]'); assert bg(".plist .ptr:not(.hd)") == epic
    page.click('[data-pv="story"]'); assert bg(".plist .ptr:not(.hd)") == story
    page.click('[data-pv="task"]'); assert page.evaluate("getComputedStyle(document.querySelector('.plist .ptr:not(.hd) .k')).color") == taskInk and bg(".plist .ptr:not(.hd)") != epic and bg(".plist .ptr:not(.hd)") != story


def test_epic_and_user_story_text_has_the_same_font_size_and_weight(page):
    open_people(page, view="tree")
    f = lambda sel: page.evaluate("s => { const c = getComputedStyle(document.querySelector(s)); return [c.fontSize, c.fontWeight, c.fontFamily]; }", sel)
    assert f(".pe > summary .tt") == f(".ps > summary .tt") and f(".pe > summary .pm") == f(".ps > summary .pm") and f(".kb.e") == f(".kb.s")
    assert f(".pe > summary .tt")[0] == "14px"


def test_epics_view_lines_up_every_epic(page):
    open_people(page, view="epic")
    assert texts(page, ".plist .ptr:not(.hd) .t") == ["Shared Microservices 1 user story · 2 tasks · 1 pt", "Zippy ATS Registration 1 user story · 3 tasks · 8 pts", "Stories without an epic 1 user story · 1 task"]
    assert page.locator(".pe, .ps").count() == 0 and page.locator(".plist .ptr.hd").count() == 1
    assert texts(page, ".plist .ptr:not(.hd) .k") == ["PROD-9002", "PROD-9001", "–"]


def test_user_stories_view_lines_up_every_story_with_its_epic(page):
    open_people(page, view="story")
    assert texts(page, ".plist .ptr:not(.hd) .k") == ["PROD-9102", "PROD-9101", "PROD-9103"]
    assert texts(page, ".plist .ptr:not(.hd) .t")[1] == "Free Plan, Usage Limits and Upgrade Flow Zippy ATS Registration · 8 pts · 3 of 3 tasks"


def test_tasks_view_lines_up_every_task_with_its_story(page):
    open_people(page, view="task")
    assert texts(page, ".plist .ptr:not(.hd) .k") == ["PROD-9121", "PROD-9122", "PROD-9111", "PROD-9112", "PROD-9113", "PROD-9103"]
    assert texts(page, ".plist .ptr:not(.hd) .t")[0] == "Token service Sub-task · Login Microservice, Build and Deliver"
    open_people(page, who="Nikita"); assert texts(page, ".plist .ptr:not(.hd) .k") == ["PROD-9111", "PROD-9112", "PROD-9113"] and page.locator(".ptr .who").count() == 0


def test_one_person_sees_only_their_own_tasks_in_every_view(page):
    open_people(page, who="Sumit", view="tree")
    assert [re.sub(r"^PROD-\d+", "", x) for x in texts(page, ".ps > summary .tt")] == ["Login Microservice, Build and Deliver"] and texts(page, ".ptr .k") == ["PROD-9121"]
    assert "1 of 2 tasks" in page.locator(".ps > summary .pm").inner_text() and "16 h" in page.locator(".ps > summary .pm").inner_text()
    assert texts(page, ".pplstats .stat b")[:3] == ["1 of 1", "0 of 1", "0 of 1"]
    page.click('[data-pv="epic"]'); assert texts(page, ".plist .ptr:not(.hd) .k") == ["PROD-9002"]
    open_people(page, who="Nikita", view="tree"); assert texts(page, ".ptr .k") == ["PROD-9111", "PROD-9112", "PROD-9113"] and texts(page, ".pplstats .stat b")[2:] == ["1 of 3", "1 of 5", "18 h"]


def test_a_story_without_tasks_counts_as_one_task_of_its_owner(page):
    open_people(page, who="Aditi", view="tree")
    # D19 (25 Dec 2026): a story with no sub-tasks is one row, the story itself, no tag; it still counts as one task of its owner
    assert texts(page, ".ptr .k, .ps.solo > summary .kk") == ["PROD-9122", "PROD-9103"] and "Stories without an epic" in page.locator(".pe > summary .tt").all_inner_texts()
    solo = page.locator("details.ps.solo", has=page.locator("summary .kk", has_text="PROD-9103")); assert solo.locator("summary .pst.ok").count() == 1 and solo.locator(".nosub").count() == 0
    assert page.locator('.ptr[data-pkey="PROD-9122"] .pst.ok').count() == 1


def test_status_colours_follow_the_closed_rule(page):
    open_people(page, who="Nikita", view="tree")
    cls = lambda k: page.locator(f'.ptr[data-pkey="{k}"] .pst').get_attribute("class").split()[1]
    assert (cls("PROD-9111"), cls("PROD-9112"), cls("PROD-9113")) == ("wk", "ok", "pl")


def test_every_row_opens_its_ticket(page):
    open_people(page, who="Nikita", view="task"); page.click('.ptr[data-pkey="PROD-9111"]')
    page.wait_for_selector("[data-close]"); assert "Free plan limits and upgrade popup" in page.locator("body").inner_text()
    page.click("[data-close]"); page.click('[data-pv="story"]'); page.click('.ptr[data-pkey="PROD-9101"]'); page.wait_for_selector("[data-close]")
    assert "Free Plan, Usage Limits and Upgrade Flow" in page.locator("body").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.parametrize("view", ["tree", "epic", "story", "task"])
def test_people_views_fit_a_phone(ctx_factory, mock, view):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0")
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.click(f'[data-pv="{view}"]'); pg.wait_for_selector(".ptr:not(.hd), .pe")
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "no sideways scroll"
    assert pg.evaluate("[...document.querySelectorAll('.ptr:not(.hd), .pe > summary')].every(e => e.getBoundingClientRect().right <= innerWidth + 1)")
    assert not pg.errors


def test_capacity_in_the_estimate_card_drops_with_leave(ctx_factory, mock):
    pg = ctx_factory()
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": [{"name": "Nikita", "date": "2026-11-16", "hours": 8}]}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); open_people(pg, "Nikita")
    assert "of 56 h capacity after leave" in pg.locator("#v-people .pplstats .stat:last-child").inner_text()


# ---------------- leave calendar: click to select, then set the length and save ----------------
def leave_page(ctx_factory, mock, saved=None, who="Sumit", width=1440):
    pg = ctx_factory(width=width)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps(saved if saved is not None else {"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal")
    if who: pg.select_option("#lvme", who)
    return pg


def day(pg, d): return pg.locator(f'#lvcal [data-d="{d}"]')
def on(pg, d): return "on" in day(pg, d).get_attribute("class").split()
def sel(pg, d): return "sel" in day(pg, d).get_attribute("class").split()


def test_calendar_needs_a_name_and_blocks_weekends(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, who=None)
    assert pg.locator("#lvmt").inner_text() == "November 2026" and pg.locator("#lvcal .lvd[data-d]:not([disabled])").count() == 0
    assert "Choose your name" in pg.locator("#lvsum").inner_text() and pg.locator("#lvsave").is_disabled()
    pg.select_option("#lvme", "Aditi")
    assert day(pg, "2026-11-14").is_disabled() and day(pg, "2026-11-15").is_disabled() and day(pg, "2026-11-16").is_enabled()
    assert pg.locator("#lvme option").all_inner_texts() == ["Choose your name", "Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]


def test_clicking_a_day_only_selects_it_and_never_talks_about_unsaved_changes(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); d = day(pg, "2026-11-17")
    assert pg.locator("#lvsave").is_disabled() and "Click the first day" in pg.locator("#lvsum").inner_text()
    d.click(); assert sel(pg, "2026-11-17") and not on(pg, "2026-11-17") and "First day: Tue 17 Nov" in pg.locator("#lvsum").inner_text() and pg.locator("#lvsave").is_enabled()
    d.click(); assert not sel(pg, "2026-11-17") and pg.locator("#lvsave").is_disabled(), "clicking the first day again starts over"
    day(pg, "2026-11-18").click(); day(pg, "2026-11-19").click(); assert "2 days selected" in pg.locator("#lvsum").inner_text()
    pg.click("#lvclear"); assert pg.locator("#lvcal .lvd.sel").count() == 0 and "unsaved" not in pg.locator("#v-leave").inner_text().lower()
    assert [x.strip() for x in pg.locator("#lvedit .lvleg span").all_inner_texts()] == ["On leave", "Selected", "Weekend", "Today"]


def test_two_clicks_select_a_range_and_cmd_click_adds_single_days(ctx_factory, mock):
    """25 Dec 2026 (Chetan): click the first day, then the last day. No mode switch, no From and To fields."""
    pg = leave_page(ctx_factory, mock); day(pg, "2026-11-16").click(); assert "Click the last day" in pg.locator("#lvsum").inner_text(); day(pg, "2026-11-20").click()
    assert [d for d in ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"] if sel(pg, d)] == ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"] and pg.locator("#lvsum").inner_text().startswith("5 days selected")
    day(pg, "2026-11-23").click(modifiers=["Control"]); day(pg, "2026-11-30").click(modifiers=["Shift"]); assert pg.locator("#lvsum").inner_text().startswith("11 days selected"), "5 days of the first week plus the 6 working days from 23 to 30 Nov"
    day(pg, "2026-11-17").click(); assert pg.locator("#lvsum").inner_text().startswith("First day: Tue 17 Nov") and pg.locator("#lvcal .lvd.sel").count() == 1, "a plain click after a finished range starts a new selection"
    assert pg.locator("#lvpick, [data-lvpick], #lvfrom, #lvto, #lvaddr").count() == 0, "no mode switch and no From and To fields"


def test_selecting_a_saved_day_shows_its_length_and_allows_removal(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); d = day(pg, "2026-11-13")
    assert on(pg, "2026-11-13") and "6 h" in d.inner_text() and pg.locator("#lvremove").is_disabled()
    d.click(); assert on(pg, "2026-11-13") and sel(pg, "2026-11-13"), "still shown as leave while selected"
    assert pg.locator('[data-lvmode="custom"]').get_attribute("aria-selected") == "true" and pg.locator("#lvh").input_value() == "6" and pg.locator("#lvremove").is_enabled()
    d.click(); assert on(pg, "2026-11-13") and not sel(pg, "2026-11-13"), "unselecting does not change the saved leave"


def test_length_choices_full_half_and_your_own_hours(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); day(pg, "2026-11-17").click()
    assert pg.locator('[data-lvmode="full"]').get_attribute("aria-selected") == "true" and pg.locator("#lvh").count() == 0
    assert [x.strip().replace("\u00a0", " ") for x in pg.locator(".lvseg button").all_inner_texts()] == ["Full day · 8 h", "Half day · 4 h", "Choose hours"]
    pg.click('[data-lvmode="half"]'); assert pg.locator('[data-lvmode="half"]').get_attribute("aria-selected") == "true" and pg.locator("#lvsave").is_enabled()
    pg.click('[data-lvmode="custom"]'); h = pg.locator("#lvh"); assert h.is_visible()
    for bad in ["9", "0", "0.3", "", "-1"]:
        h.fill(bad); assert pg.locator("#lvsave").is_disabled() and "0.5 to 8" in pg.locator("#lvwarn").inner_text(), bad
    for good in ["3", "0.5", "7.5", "8"]:
        h.fill(good); assert pg.locator("#lvsave").is_enabled() and pg.locator("#lvwarn").inner_text() == "", good


def test_no_blue_anywhere_on_the_calendar_and_selection_is_a_dark_outline_over_amber(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); day(pg, "2026-11-13").click(); day(pg, "2026-11-17").click()
    blue = pg.evaluate("(() => { const e = document.createElement('i'); e.style.color = 'var(--blue)'; document.body.appendChild(e); const v = getComputedStyle(e).color; e.remove(); return v; })()")
    ink = pg.evaluate("(() => { const e = document.createElement('i'); e.style.color = 'var(--ink)'; document.body.appendChild(e); const v = getComputedStyle(e).color; e.remove(); return v; })()")
    amber = pg.evaluate("(() => { const e = document.createElement('i'); e.style.color = 'var(--amber)'; document.body.appendChild(e); const v = getComputedStyle(e).color; e.remove(); return v; })()")
    st = pg.evaluate("[...document.querySelectorAll('#lvcal .lvd[data-d]')].map(e => { const c = getComputedStyle(e); return [e.dataset.d, c.borderTopColor, c.outlineColor, c.outlineStyle, c.boxShadow, c.color, e.classList.contains('today')]; })")
    assert all(blue not in (x[1], x[2], x[4], x[5]) and "rgb(25, 103, 210)" not in x[4] for x in st), "no blue border, outline, shadow or text on any day: today is only a dot (26 Dec 2026)"
    saved_sel = next(x for x in st if x[0] == "2026-11-13"); plain_sel = next(x for x in st if x[0] == "2026-11-17")
    edge = lambda d: pg.evaluate("d => { const b = getComputedStyle(document.querySelector('#lvcal [data-d=\"' + d + '\"]'), '::before'); return [b.borderTopColor, b.borderTopStyle, b.borderTopWidth]; }", d)      # N4-01: the selection is a drawn edge, so no focus rule can remove it
    assert saved_sel[1] == amber and edge("2026-11-13") == [ink, "solid", "2px"], "saved and selected: amber border with a dark selection edge"
    assert edge("2026-11-17") == [ink, "solid", "2px"] and plain_sel[1] != amber
    today = pg.evaluate("[...document.querySelectorAll('#lvcal .lvd.today')].map(e => getComputedStyle(e).boxShadow)"); assert all(t == "none" for t in today), "today has no ring (26 Dec 2026): it is only a dot, so it never fights leave or the selection outline"


def test_today_is_only_a_dot_and_the_legend_says_so(ctx_factory, mock):
    """26 Dec 2026 (Chetan): today is never a fill. A dot marks it; the cell keeps whatever leave or plain fill it has."""
    for scheme in ("light", "dark"):
        pg = leave_page(ctx_factory, mock, saved={}, who="Sumit"); pg.emulate_media(color_scheme=scheme); t = day(pg, "2026-11-13"); plain = day(pg, "2026-11-12")
        css = lambda loc, prop: loc.evaluate(f"e => getComputedStyle(e).{prop}")
        assert css(t, "backgroundColor") == css(plain, "backgroundColor"), (scheme, "no fill of its own")
        assert css(t, "boxShadow") == "none" and t.evaluate("e => getComputedStyle(e.querySelector('.n'), '::after').content") not in ("none", "normal"), "a dot and no ring"
        assert int(css(t.locator(".n"), "fontWeight")) >= 700
        assert [x.strip() for x in pg.locator("#lvedit .lvleg span").all_inner_texts()] == ["On leave", "Selected", "Weekend", "Today"] and "Part days" not in pg.locator("#lvedit").inner_text()
        sw = pg.locator("#lvedit .lvleg i.td"); assert css(sw, "borderRadius") in ("50%", "4px") and css(sw, "backgroundColor") != "rgba(0, 0, 0, 0)", "the legend swatch is the dot"
    t.click(); assert sel(pg, "2026-11-13"), "a selected today gets the selection outline and keeps its dot"


def test_weekends_share_one_neutral_hatched_style_with_the_team_calendar(ctx_factory, mock):
    for scheme in ("light", "dark"):
        pg = leave_page(ctx_factory, mock, saved={}, who="Sumit"); pg.emulate_media(color_scheme=scheme)
        css = lambda loc, prop: loc.evaluate(f"e => getComputedStyle(e).{prop}")
        rgb = lambda c: [int(x) for x in re.findall(r"\d+", c)[:3]]
        wk, plain, today = rgb(css(day(pg, "2026-11-14"), "backgroundColor")), rgb(css(day(pg, "2026-11-12"), "backgroundColor")), rgb(css(day(pg, "2026-11-13"), "backgroundColor"))
        assert wk != plain and wk != today, (scheme, wk, plain, today)
        assert css(day(pg, "2026-11-14"), "backgroundImage").startswith("repeating-linear-gradient"), "QA2-17: one weekend style, the neutral hatched grey of the Team calendar"
        assert css(day(pg, "2026-11-14"), "backgroundColor") == css(day(pg, "2026-11-15"), "backgroundColor") and "we" in day(pg, "2026-11-14").get_attribute("class").split()
        t = pg.locator("#lvteam"); assert t.locator(".tmr:not(.tmh) .tmwk").count() >= 2 and t.locator(".tmr:not(.tmh) .tmwk").first.evaluate("e => getComputedStyle(e).backgroundImage").startswith("repeating-linear-gradient"), "the team calendar shows weekends as hatched bands, not boxes (26 Dec 2026)"
        assert [x.strip() for x in t.locator(".lvleg span").all_inner_texts()][:4] == ["Full day", "Part day", "Weekend", "Today"]
        assert t.locator(".lvleg i.we").evaluate("e => getComputedStyle(e).backgroundImage").startswith("repeating") and t.locator(".lvleg i.tdy").evaluate("e => getComputedStyle(e).backgroundColor") != "rgba(0, 0, 0, 0)", "the legend swatches match the cells: the weekend tint, and a dot for today (26 Dec 2026)"


def test_all_leave_is_one_orange_whoever_it_belongs_to_in_light_and_dark(ctx_factory, mock):
    import json as _j
    for scheme in ("light", "dark"):
        pg = ctx_factory(); pg.emulate_media(color_scheme=scheme)
        pg.route("**/data/leave.json*", lambda r: r.fulfill(body=_j.dumps({"_all": [{"name": "Sumit", "date": "2026-11-17", "hours": 8}, {"name": "Aditi", "date": "2026-11-17", "hours": 8}, {"name": "Aditi", "date": "2026-11-18", "hours": 8}]}), content_type="application/json"))
        pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pg.select_option("#lvme", "Sumit")
        tok = lambda name, prop="color": pg.evaluate("(a) => { const e = document.createElement('i'); e.style[a[1]] = 'var(' + a[0] + ')'; document.body.appendChild(e); const v = getComputedStyle(e)[a[1]]; e.remove(); return v; }", [name, prop])
        own, oth, plain = day(pg, "2026-11-17"), day(pg, "2026-11-18"), day(pg, "2026-11-19")
        assert "on" in own.get_attribute("class").split() and "oth" in oth.get_attribute("class").split() and "oth" not in plain.get_attribute("class").split()
        css = lambda loc, prop: loc.evaluate(f"e => getComputedStyle(e).{prop}")
        orange_bg = tok("--orBg", "backgroundColor"); amber = tok("--amber")
        assert css(own, "backgroundColor") == css(oth, "backgroundColor") == orange_bg and css(own, "borderTopColor") == css(oth, "borderTopColor") == amber, (scheme, "one orange for everyone's leave")
        assert css(plain, "backgroundColor") != orange_bg and css(own.locator(".o"), "backgroundColor") == amber and css(oth.locator(".o"), "backgroundColor") == amber
        assert [x.strip() for x in own.locator(".h").all_inner_texts()] == ["On leave"] and oth.locator(".h").inner_text() == "", "your own days say On leave, other people's days show a count"


def test_other_peoples_leave_shows_as_a_count_and_each_person_sees_their_own(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, who="Aditi")
    names13 = pg.evaluate("[...new Set(LEAVE_FLAT.filter(x => x.date === '2026-11-13').map(x => x.name))]"); assert "Sumit" in names13
    assert pg.locator('#lvcal [data-d="2026-11-13"] .o').inner_text() == str(len(names13)), "the count is everyone on leave that day"
    assert not on(pg, "2026-11-13"); pg.select_option("#lvme", "Sumit"); assert on(pg, "2026-11-13")
    day(pg, "2026-11-17").click(); pg.select_option("#lvme", "Aditi"); assert pg.locator("#lvcal .lvd.sel").count() == 0, "changing the name clears the selection"


def test_month_buttons_move_and_stop_at_the_limits(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock)
    pg.click('#lvedit [data-lvm="1"]'); assert pg.locator("#lvmt").inner_text() == "December 2026" and "December 2026" in pg.locator("#lvlist h3").inner_text()
    for _ in range(14): pg.click('#lvedit [data-lvm="1"]') if pg.locator('#lvedit [data-lvm="1"]').is_enabled() else None
    assert pg.locator('#lvedit [data-lvm="1"]').is_disabled() and pg.locator('#lvteam [data-lvm="1"]').is_disabled() and pg.locator("#lvmt").inner_text() == "December 2027"


def test_leave_written_by_the_calendar_is_read_even_outside_a_sprint(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, saved={"_all": [{"name": "Aditi", "date": "2026-11-17", "hours": 8}, {"name": "Aditi", "date": "2026-11-26", "hours": 3}]}, who="Aditi")
    assert on(pg, "2026-11-17") and on(pg, "2026-11-26") and "3 h" in day(pg, "2026-11-26").inner_text() and "On leave" in day(pg, "2026-11-17").inner_text() and "2" == pg.locator("#lvlist .stat b").first.inner_text()
    assert pg.evaluate("Object.keys(LEAVE)") == ["S24"], "17 Nov sits in Sprint 24; 26 Nov is between sprints and only shows in the calendar"
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Aditi"); pg.wait_for_selector("#leavecap")
    assert any(r.startswith("Aditi 64 1 8 56") for r in texts(pg, "#leavecap tbody tr"))


def test_old_sprint_lists_and_new_entries_for_the_same_day_are_one_leave(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, saved={"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}], "_all": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]})
    assert pg.evaluate("LEAVE_FLAT.length") == 1 and pg.evaluate("LEAVE.S24.length") == 1


def test_leave_calendar_on_a_phone_fits_the_screen(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, width=390); day(pg, "2026-11-17").click(); pg.click('[data-lvmode="custom"]')
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    b = day(pg, "2026-11-17").bounding_box(); assert b["width"] >= 40 and b["height"] >= 44 and not pg.errors
    assert pg.evaluate("[...document.querySelectorAll('#lvdet button, #lvdet input')].every(e => e.getBoundingClientRect().right <= innerWidth + 1)")


# ---------------- saving, end to end against the local stand-in for the relay and the GitHub job ----------------
from leave_server import Server


@pytest.fixture
def live(browser):
    sv = Server(delay=0.8, leave={"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}); made = []
    def open_(name="Sumit", width=1440):
        c = browser.new_context(viewport={"width": width, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth', 'fa9304349b9d');"); made.append(c)
        pg = c.new_page(); pg.errors = []; pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        pg.goto(sv.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal")
        if name: pg.select_option("#lvme", name)
        return pg
    sv.open = open_; yield sv
    for c in made: c.close()
    sv.stop()


def far(offset):     # a weekday a little ahead of today
    d = dt.date.today() + dt.timedelta(days=offset)
    while d.weekday() > 4: d += dt.timedelta(days=1)
    return d.isoformat()


def pick_month(pg, iso): pg.evaluate(f"lvMonth = '{iso[:7]}'; renderLeave()")
def saved(live): return {(x["name"], x["date"]): x["hours"] for x in live.leave().get("_all", [])}


def wait_saved(live, key, secs=10):
    import time
    for _ in range(secs * 10):
        if key in saved(live): return
        time.sleep(0.1)
    raise AssertionError(f"{key} never reached the saved file")


def test_full_day_save_writes_the_file_shows_it_and_survives_a_reload(live):
    pg = live.open(); d = far(5); pick_month(pg, d); day(pg, d).click()
    pg.evaluate("(() => { const f = window.fetch; window.fetch = (...a) => new Promise(r => setTimeout(() => r(f(...a)), 700)); })()")      # a fast machine answers before the check looks: hold the request so the working state can be seen (26 Dec 2026, flaky under load)
    pg.click("#lvsave")
    assert pg.locator("#lvsave").inner_text() == "Saving" and pg.locator("#lvsave").is_disabled(), "the button says it is working"
    pg.wait_for_selector(".tst.success", timeout=20000); assert "Leave saved" in pg.locator(".tst.success").inner_text()
    assert saved(live) == {("Sumit", d): 8} and on(pg, d) and not sel(pg, d) and "On leave" in day(pg, d).inner_text() and pg.locator("#lvsave").is_disabled()
    assert pg.locator("#lvlist tbody tr", has_text="Sumit").count() >= 1
    pg.reload(); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pick_month(pg, d)
    assert pg.locator("#lvme").input_value() == "Sumit" and on(pg, d), "after a reload the page reads the saved file"


def test_half_day_and_hours_of_your_own_are_saved_and_shown(live):
    pg = live.open(); d1, d2 = far(5), far(12); pick_month(pg, d1)
    day(pg, d1).click(); pg.click('[data-lvmode="half"]'); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live)[("Sumit", d1)] == 4 and "4 h" in day(pg, d1).inner_text()
    pick_month(pg, d2); day(pg, d2).click(); pg.click('[data-lvmode="custom"]'); pg.fill("#lvh", "2.5"); pg.click("#lvsave"); wait_saved(live, ("Sumit", d2))
    pg.wait_for_function("(d) => LEAVE_FLAT.some(x => x.date === d && x.hours === 2.5)", arg=d2)
    assert saved(live)[("Sumit", d2)] == 2.5 and "2.5 h" in day(pg, d2).inner_text()
    assert pg.locator("#lvlist tbody tr", has_text="2.5 h a day").count() >= 1


def test_several_days_can_be_saved_with_the_same_hours(live):
    pg = live.open(); a, b = far(5), far(6)
    if a[:7] != b[:7]: b = a
    pick_month(pg, a); day(pg, a).click()
    if b != a: day(pg, b).click(modifiers=["Shift"])
    pg.click('[data-lvmode="custom"]'); pg.fill("#lvh", "3"); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert set(saved(live).values()) == {3} and {k[1] for k in saved(live)} >= {a, b}


def test_an_existing_day_can_be_changed_from_part_day_to_full_day(live):
    pg = live.open(); pick_month(pg, "2026-11-13"); pg.evaluate("lvMonth = '2026-11'; renderLeave()")
    day(pg, "2026-11-13").click(); assert pg.locator("#lvh").input_value() == "6"; pg.click('[data-lvmode="full"]'); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live)[("Sumit", "2026-11-13")] == 8 and "On leave" in day(pg, "2026-11-13").inner_text()


def test_removing_leave_writes_the_removal_and_keeps_the_rest(live):
    pg = live.open(); pg.evaluate("lvMonth = '2026-11'; renderLeave()")
    day(pg, "2026-11-13").click(); pg.click("#lvremove"); pg.wait_for_selector(".tst.success", timeout=20000); assert "Leave removed" in pg.locator(".tst.success").inner_text()
    assert live.leave().get("S24", []) == [] and saved(live) == {} and not on(pg, "2026-11-13")


def test_one_person_cannot_overwrite_anothers_days(live):
    a = live.open("Aditi"); b = live.open("Sumit"); d = far(9); pick_month(a, d); pick_month(b, d)
    day(a, d).click(); a.click("#lvsave"); a.wait_for_selector(".tst.success", timeout=20000)
    day(b, d).click(); b.click('[data-lvmode="half"]'); b.click("#lvsave"); b.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live) == {("Aditi", d): 8, ("Sumit", d): 4}


def test_two_saves_at_the_same_time_both_arrive(live):
    a = live.open("Aditi"); b = live.open("Nikita"); d = far(10); pick_month(a, d); pick_month(b, d)
    day(a, d).click(); day(b, d).click(); a.click("#lvsave"); b.click("#lvsave")
    a.wait_for_selector(".tst.success", timeout=25000); b.wait_for_selector(".tst.success", timeout=25000)
    assert {k[0] for k in saved(live) if k[1] == d} == {"Aditi", "Nikita"}


def test_the_server_refuses_bad_changes_and_the_page_says_so(live):
    pg = live.open(); d = far(4); pick_month(pg, d); day(pg, d).click()
    pg.evaluate("window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/leave') ? window._f(u, Object.assign({}, o, {body: JSON.stringify({name: 'Sumit', changes: [{date: '2026-12-05', hours: 8}]})})) : window._f(u, o)")   # a Saturday
    pg.click("#lvsave"); pg.wait_for_selector(".tst.error"); assert "Weekends" in pg.locator(".tst.error").inner_text() and sel(pg, d) and pg.locator("#lvsave").is_enabled(), "the selection stays so it can be sent again"
    assert all(k[1] != "2026-12-05" for k in saved(live))


@pytest.mark.parametrize("mode,text", [("down", "GitHub answered 500"), ("limit", "Too many updates"), ("missing", "not switched on")])
def test_service_problems_keep_the_selection_and_say_what_happened(live, mode, text):
    live.mode = mode; pg = live.open(); d = far(4); pick_month(pg, d); day(pg, d).click(); pg.click("#lvsave"); pg.wait_for_selector(".tst.error")
    assert text in pg.locator(".tst.error").inner_text() and sel(pg, d) and pg.locator("#lvsave").is_enabled()
    live.mode = "ok"; pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000); assert ("Sumit", d) in saved(live), "sending again works"


def test_when_the_service_cannot_be_reached_the_page_says_so(live):
    pg = live.open(); d = far(4); pick_month(pg, d); day(pg, d).click()
    pg.evaluate("window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/leave') ? Promise.reject(new TypeError('Failed to fetch')) : window._f(u, o)")
    pg.click("#lvsave"); pg.wait_for_selector(".tst.error"); assert "could not be reached" in pg.locator(".tst.error").inner_text() and sel(pg, d) and pg.locator("#lvsave").is_enabled()


def test_a_save_that_never_reaches_the_file_is_reported_as_not_confirmed(live):
    live.mode = "lost"; pg = live.open(); d = far(4); pick_month(pg, d); day(pg, d).click()
    pg.evaluate("window._st = window.setTimeout; window.setTimeout = (f, ms, ...a) => window._st(f, ms > 1000 ? 5 : ms, ...a)")      # do not wait the real 96 seconds
    pg.click("#lvsave"); pg.wait_for_selector(".tst.info", timeout=90000)      # 24 checks of up to three sources each: on a loaded machine 20 s was not enough (26 Dec 2026)
    assert "not confirmed" in pg.locator(".tst.info").inner_text() and ("Sumit", d) not in saved(live)


def test_buttons_are_locked_while_saving_so_a_double_click_sends_once(live):
    live.delay = 2.0; pg = live.open(); d = far(4); pick_month(pg, d); day(pg, d).click(); pg.click("#lvsave"); pg.locator("#lvsave").dispatch_event("click"); pg.locator("#lvsave").dispatch_event("click")
    pg.wait_for_selector(".tst.success", timeout=25000); assert len(live.posts) == 1


# ---------------- the relay ----------------
SRC = (ROOT / "api" / "leave.js").read_text()
HARNESS = """async ({src, origin, method, body, total, dispatchStatus}) => {
  const calls = []; const process = {env: {GH_TOKEN: 'test-token'}};
  const fetch = async (url, opt) => { calls.push({url, method: (opt||{}).method || 'GET', body: (opt||{}).body, auth: ((opt||{}).headers||{}).Authorization});
    if (url.includes('/runs')) return {ok: true, status: 200, json: async () => ({total_count: url.includes('retro.yml') ? 0 : total})};
    return {ok: dispatchStatus === 204, status: dispatchStatus}; };
  const module = {exports: {}}; new Function('module', 'process', 'fetch', 'Date', src)(module, process, fetch, Date);
  const out = {headers: {}}; const res = {setHeader: (k, v) => out.headers[k] = v, status: c => (out.code = c, res), json: o => (out.body = o, res), end: () => res};
  await module.exports({method, headers: {origin}, body}, res); return {out, calls};
}"""
ORIGIN = "https://sprint-dashboard-umber.vercel.app"


def relay(page, body, **k):
    base = dict(src=SRC, origin=ORIGIN, method="POST", body=body, total=0, dispatchStatus=204); base.update(k); return page.evaluate(HARNESS, base)


def soon(n=3): return (dt.date.today() + dt.timedelta(days=n)).isoformat()


def weekday(offset=3):
    d = dt.date.today() + dt.timedelta(days=offset)
    while d.weekday() > 4: d += dt.timedelta(days=1)
    return d.isoformat()


def test_relay_starts_the_leave_job_with_only_the_checked_values(page):
    r = relay(page, {"name": "Sumit", "changes": [{"date": weekday(), "hours": 8}], "extra": "ignored"})
    assert r["out"]["code"] == 200 and r["out"]["body"]["state"] == "queued"
    post = [c for c in r["calls"] if c["method"] == "POST"][0]; assert post["url"].endswith("/actions/workflows/leave.yml/dispatches") and post["auth"] == "Bearer test-token"
    b = json.loads(post["body"]); assert b["ref"] == "main" and set(b["inputs"]) == {"name", "changes"} and json.loads(b["inputs"]["changes"]) == [{"date": weekday(), "hours": 8}]


@pytest.mark.parametrize("body", [
    {"name": "Mallory", "changes": [{"date": "2026-12-02", "hours": 8}]}, {"name": "Sumit", "changes": []}, {"name": "Sumit"},
    {"name": "Sumit", "changes": [{"date": "2026-12-05", "hours": 8}]}, {"name": "Sumit", "changes": [{"date": "2026-02-30", "hours": 8}]},
    {"name": "Sumit", "changes": [{"date": "2019-01-02", "hours": 8}]}, {"name": "Sumit", "changes": [{"date": "2030-01-02", "hours": 8}]},
    {"name": "Sumit", "changes": [{"date": "2026-12-02", "hours": 9}]}, {"name": "Sumit", "changes": [{"date": "2026-12-02", "hours": 2.3}]},
    {"name": "Sumit", "changes": [{"date": "2026-12-02", "hours": "8"}]}, {"name": "Sumit", "changes": [{"date": "2026-12-02", "hours": -1}]},
    {"name": "Sumit", "changes": [{"date": "2026-12-02; rm", "hours": 8}]}, {"name": ["Sumit"], "changes": [{"date": "2026-12-02", "hours": 8}]},
    {"name": "Sumit", "changes": [{"date": weekday(), "hours": 8}] * 63}, None, "not json"])
def test_relay_refuses_bad_requests_and_never_calls_github(page, body):
    r = relay(page, body); assert r["out"]["code"] == 400 and r["out"]["body"]["state"] == "refused" and r["calls"] == []


def test_relay_checks_origin_method_and_the_daily_limit(page):
    ok = {"name": "Sumit", "changes": [{"date": weekday(), "hours": 8}]}
    assert relay(page, ok, origin="https://evil.example")["out"]["code"] == 403 and relay(page, ok, method="GET")["out"]["code"] == 403
    assert relay(page, ok, method="OPTIONS")["out"]["code"] == 204
    assert relay(page, ok, total=40)["out"]["code"] == 429 and relay(page, ok, total=39)["out"]["code"] == 200
    assert relay(page, ok, dispatchStatus=403)["out"]["code"] == 502
    assert relay(page, ok, origin="https://evil.example")["out"]["headers"]["Access-Control-Allow-Origin"] == "https://ckvcanary.github.io"


def test_relay_and_workflow_never_hold_or_print_a_secret():
    wf = (ROOT / ".github" / "workflows" / "leave.yml").read_text()
    # 24 Dec 2026: the only secret is the Blob store token, given as an environment variable to the step that puts leave.json in the store (never echoed)
    assert [l.strip() for l in wf.splitlines() if "secrets." in l] == ["BLOB_READ_WRITE_TOKEN: ${{ secrets.BLOB_READ_WRITE_TOKEN }}"] and "echo $BLOB" not in wf and SRC.count("GH_TOKEN") == 2 and "console.log" not in SRC
    run_lines = [l for l in wf.splitlines() if "${{" in l and "inputs." in l]; assert run_lines and all(("env" in wf) and ("LEAVE_" in l or "WHO" in l) for l in run_lines), "inputs reach the shell only as environment variables"
    assert all("inputs." in l or "secrets.BLOB_READ_WRITE_TOKEN" in l or "hashFiles('package.json')" in l or "steps.nodecache" in l for l in wf.splitlines() if "${{" in l)


# ---------------- the script that writes leave.json ----------------
D0 = dt.date(2026, 12, 1)


def test_script_adds_changes_and_removes_days():
    n, ch = apply_leave.clean("Sumit", [{"date": "2026-12-02", "hours": 8}, {"date": "2026-12-03", "hours": 4}], D0)
    data = apply_leave.apply({"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}, n, ch, "t")
    assert [(x["date"], x["hours"]) for x in data["_all"]] == [("2026-12-02", 8), ("2026-12-03", 4)] and data["S24"][0]["hours"] == 6
    n, ch = apply_leave.clean("Sumit", [{"date": "2026-11-13", "hours": 0}, {"date": "2026-12-02", "hours": 4}], D0)
    data = apply_leave.apply(data, n, ch, "t2")
    assert data["S24"] == [] and [(x["date"], x["hours"]) for x in data["_all"]] == [("2026-12-02", 4), ("2026-12-03", 4)]


def test_script_keeps_other_peoples_days_and_sorts():
    data = apply_leave.apply({"_all": [{"name": "Aditi", "date": "2026-12-02", "hours": 8}]}, "Sumit", [("2026-12-01", 8), ("2026-12-02", 8)], "t")
    assert [(x["name"], x["date"]) for x in data["_all"]] == [("Sumit", "2026-12-01"), ("Aditi", "2026-12-02"), ("Sumit", "2026-12-02")]


@pytest.mark.parametrize("name,ch", [("Eve", [{"date": "2026-12-02", "hours": 8}]), ("Sumit", []), ("Sumit", [{"date": "2026-12-06", "hours": 8}]), ("Sumit", [{"date": "2026-12-02", "hours": 8.25}]),
    ("Sumit", [{"date": "2025-01-01", "hours": 8}]), ("Sumit", [{"date": "bad", "hours": 8}]), ("Sumit", ["x"]), ("Sumit", [{"date": "2026-12-02", "hours": True}]), ("Sumit", [{"date": "2026-12-02", "hours": 8}] * 63)])
def test_script_refuses_bad_input(name, ch):
    with pytest.raises(ValueError): apply_leave.clean(name, ch, D0)


def test_script_end_to_end_on_a_copy(tmp_path, monkeypatch):
    f = tmp_path / "leave.json"; f.write_text(json.dumps({"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]})); monkeypatch.setattr(apply_leave, "FILE", f)
    d = dt.date.today() + dt.timedelta(days=3)
    while d.weekday() > 4: d += dt.timedelta(days=1)
    monkeypatch.setenv("LEAVE_NAME", "Nikita"); monkeypatch.setenv("LEAVE_CHANGES", json.dumps([{"date": d.isoformat(), "hours": 8}])); apply_leave.main()
    out = json.loads(f.read_text()); assert out["S24"][0]["name"] == "Sumit" and out["_all"][0]["name"] == "Nikita" and out["_all"][0]["date"] == d.isoformat()


# ---------------- leave saved on the Leave page reaches Capacity, People and Burndown (real data, local save server) ----------------
def test_saved_leave_reaches_capacity_people_and_burndown_for_its_sprint(live):
    pg = live.open("Aditi")
    pg.evaluate("tab = 'cap'; show()"); pg.evaluate("selOne = 'S25'; show()"); sp = pg.evaluate("selOne"); assert sp == "S25"
    win = pg.evaluate("BD[selOne].win"); start = pg.evaluate("BD[selOne].start"); assert win[0] == "2026-12-01" and start == "2026-11-30"
    row = lambda: {r[0]: r for r in pg.evaluate("[...document.querySelectorAll('.capx tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")}
    before = row()["Aditi"]; est = before[1]
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", "Aditi"); card0 = pg.locator("#v-people .pplstats .stat:last-child").inner_text()
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Aditi"); pg.wait_for_selector("#tplan")
    plan0 = [c for c in pg.evaluate("[...document.querySelectorAll('#tplan tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))") if c[0] == "Aditi"][0]
    # Mon 7 and Tue 8 Dec (capacity days, full) and Mon 30 Nov is a Sprint Planning day (no capacity)
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    day(pg, "2026-12-07").click(); day(pg, "2026-12-08").click(modifiers=["Shift"]); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    pg.evaluate("lvMonth = '2026-11'; renderLeave()"); day(pg, "2026-11-30").click(); pg.click('[data-lvmode="half"]'); pg.click("#lvsave"); wait_saved(live, ("Aditi", "2026-11-30")); pg.wait_for_function("!lvBusy", timeout=25000)
    assert sorted(saved(live).items()) == [(("Aditi", "2026-11-30"), 4), (("Aditi", "2026-12-07"), 8), (("Aditi", "2026-12-08"), 8)]
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); after = row()["Aditi"]
    assert after[1] == est and float(after[2]) == 16 and float(after[3]) == 56, ("capacity page: 16 h of leave on capacity days, the planning day does not count", before, after)
    assert float(row()["Team"][2]) >= 16
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); card = " ".join(pg.locator("#v-people .pplstats .stat:last-child").inner_text().split()); assert "of 56 h capacity after leave" in card and card.split("h")[0] == " ".join(card0.split()).split("h")[0], (card0, card)
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Aditi"); pg.wait_for_selector("#leavecap")
    plan1 = [c for c in pg.evaluate("[...document.querySelectorAll('#tplan tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))") if c[0] == "Aditi"][0]
    assert plan1[2] == plan0[2] and plan1[3] == plan0[3], "original and remaining estimate do not change with leave"
    cap_row = pg.evaluate("[...document.querySelectorAll('#leavecap tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim()))")
    assert cap_row == [["Aditi", "72", "2", "16", "56"]], cap_row
    days = pg.evaluate("[...document.querySelectorAll('#leavep table:first-of-type tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim()))")
    assert [d[1] for d in days] == ["Mon 30 Nov", "Mon 7 Dec – Tue 8 Dec"] and days[0][4] == "No, Sprint Planning day" and days[1][4] == "Yes" and days[1][3] == "16" and days[1][2] == "2"      # the two full days are one period
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="overall"]'); assert pg.locator("#capov").inner_text()


def test_removing_the_leave_puts_capacity_back_everywhere(live):
    pg = live.open("Aditi"); pg.evaluate("selOne = 'S25'"); pg.click('[data-tab="leave"]'); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    day(pg, "2026-12-09").click(); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); assert pg.evaluate("[...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim() === 'Aditi').cells[3].innerText") == "64"      # 72 h less one full day of leave (8 h)
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pg.evaluate("lvMonth = '2026-12'; renderLeave()"); day(pg, "2026-12-09").click(); pg.click("#lvremove"); pg.wait_for_function("!lvBusy && !LEAVE_FLAT.some(x => x.date === '2026-12-09')", timeout=25000)
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); assert pg.evaluate("[...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim() === 'Aditi').cells[3].innerText.trim()") == "72"
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); pg.select_option("#pplwho", "Aditi"); assert "of 72 h capacity" in pg.locator("#v-people .pplstats .stat:last-child").inner_text() and "after leave" not in pg.locator("#v-people .pplstats .stat:last-child").inner_text()


def test_on_a_vercel_address_the_save_is_confirmed_from_the_github_api_not_the_cached_raw_file(live, browser):
    """Same code path as the live site: a *.vercel.app host reads the saved file from api.github.com (raw.githubusercontent.com caches for minutes)."""
    seen = []; c = browser.new_context(viewport={"width": 1440, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth', 'fa9304349b9d');")
    pg = c.new_page(); pg.errors = []
    def same_site(route):       # the pretend vercel address is served by the local stand-in, request for request
        u = route.request.url.replace("http://fake-dash.vercel.app", live.url); route.fulfill(response=route.fetch(url=u))
    def api(route):
        seen.append((route.request.url, route.request.headers.get("accept"))); route.fulfill(status=200, body=json.dumps(live.leave()), content_type="application/json", headers={"access-control-allow-origin": "*"})
    pg.route("http://fake-dash.vercel.app/**", same_site); pg.route("https://api.github.com/**", api); pg.route("https://raw.githubusercontent.com/**", lambda r: (seen.append(("RAW", None)), r.abort())[1])
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto("http://fake-dash.vercel.app/index.html"); pg.wait_for_function("D.stories.length > 0"); assert pg.evaluate("LEAVE_REMOTE") is True
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pg.select_option("#lvme", "Sumit")
    d = far(5); pick_month(pg, d); day(pg, d).click(); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=30000); c.close()
    assert seen and all(u.startswith("https://api.github.com/repos/ckvcanary/sprint-dashboard/contents/data/leave.json?ref=main&v=") for u, a in seen if u != "RAW"), seen
    assert all(a == "application/vnd.github.raw+json" for u, a in seen) and not any(u == "RAW" for u, a in seen)
    assert ("Sumit", d) in saved(live)


def test_when_the_github_api_is_limited_the_save_is_confirmed_from_the_sites_own_copy(live, browser):
    c = browser.new_context(viewport={"width": 1440, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth', 'fa9304349b9d');")
    pg = c.new_page()
    pg.route("http://fake-dash.vercel.app/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("http://fake-dash.vercel.app", live.url))))
    pg.route("https://api.github.com/**", lambda r: r.fulfill(status=403, body=json.dumps({"message": "API rate limit exceeded"}), content_type="application/json", headers={"access-control-allow-origin": "*"}))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto("http://fake-dash.vercel.app/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvcal"); pg.select_option("#lvme", "Nikita")
    d = far(5); pick_month(pg, d); day(pg, d).click(); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=30000); c.close()
    assert ("Nikita", d) in saved(live)


def leave_with(ctx_factory, mock, entries, who=None, width=1440, month="2026-12"):
    import json
    pg = ctx_factory(width=width)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": entries}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=leave]", state="attached"); pg.evaluate("document.querySelector('[data-tab=leave]').click()"); pg.wait_for_selector("#lvcal")
    if who: pg.select_option("#lvme", who)
    pg.evaluate(f"lvMonth = '{month}'; renderLeave()"); pg.wait_for_selector("#lvcal"); return pg


def hover_day(pg, d):
    b = pg.locator(f'#lvcal .lvd[data-d="{d}"]').bounding_box(); pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)


ENTRIES = [{"name": "Aditi", "date": "2026-12-22", "hours": 8}, {"name": "Sumit", "date": "2026-12-22", "hours": 4}, {"name": "Nikita", "date": "2026-12-31", "hours": 8}]


def test_pointing_at_a_day_shows_at_once_who_is_on_leave_and_for_how_many_hours(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan")
    hover_day(pg, "2026-12-22"); t = pg.locator("#lvtip"); assert t.is_visible(), "shown with no delay: nothing to wait for"
    txt = t.inner_text(); assert "Tue 22 Dec" in txt and "Aditi" in txt and "8 h" in txt and "Sumit" in txt and "4 h" in txt and "2 people on leave" in txt, txt
    hover_day(pg, "2026-12-23"); assert pg.locator("#lvtip").count() == 0, "a day with nobody away shows nothing"
    pg.mouse.move(5, 5); assert pg.locator("#lvtip").count() == 0, "it goes away when the pointer leaves"
    assert pg.locator("#lvcal .lvd[title], #lvcal .o[title], #lvteam .tmc[title]").count() == 0, "no slow browser tooltips"


def test_the_count_is_everyone_on_leave_that_day_even_for_one_person_and_for_yourself(ctx_factory, mock):
    for who in ("Chetan", "Nikita", None):
        pg = leave_with(ctx_factory, mock, ENTRIES, who=who)
        cnt = lambda d: pg.locator(f'#lvcal .lvd[data-d="{d}"] .o').inner_text() if pg.locator(f'#lvcal .lvd[data-d="{d}"] .o').count() else ""
        assert cnt("2026-12-31") == "1" and cnt("2026-12-22") == "2" and cnt("2026-12-24") == "", (who, cnt("2026-12-31"), cnt("2026-12-22"))
        hover_day(pg, "2026-12-31"); txt = pg.locator("#lvtip").inner_text(); assert "Nikita" in txt and "8 h" in txt and "1 person on leave" in txt, (who, txt)


def test_the_tip_works_on_days_that_cannot_be_clicked(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who=None)       # no name chosen: every day button is disabled
    assert pg.locator('#lvcal .lvd[data-d="2026-12-22"]').is_disabled()
    hover_day(pg, "2026-12-22"); assert "Aditi" in pg.locator("#lvtip").inner_text()


def test_the_team_calendar_cells_show_the_same_tip(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan")
    c = pg.locator('#lvteam .tmc[data-d="2026-12-22"]').first; c.scroll_into_view_if_needed(); pg.wait_for_timeout(150); c.hover(); txt = pg.locator("#lvtip").inner_text()
    assert "Aditi" in txt and "Sumit" in txt and "2 people on leave" in txt, txt
    pg.locator('#lvteam .tmc[data-d="2026-12-31"]').first.hover(); pg.wait_for_timeout(150); assert "Nikita" in pg.locator("#lvtip").inner_text() and "Aditi" not in pg.locator("#lvtip").inner_text()


def test_the_tip_stays_on_screen_and_clicking_still_selects(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan", width=390)
    hover_day(pg, "2026-12-31"); b = pg.locator("#lvtip").bounding_box(); assert b["x"] >= 0 and b["x"] + b["width"] <= 390 and b["y"] >= 0, b
    pg.locator('#lvcal .lvd[data-d="2026-12-31"]').click(); assert pg.locator('#lvcal .lvd[data-d="2026-12-31"]').get_attribute("aria-pressed") == "true"


def test_scrum_shows_the_ticket_number_of_every_epic_and_user_story_and_the_type_of_every_task(ctx_factory, mock):
    import json
    pg = ctx_factory(width=1440)
    def mp(route):
        r = route.fetch(); d = r.json(); kinds = ["Story sub-task", "Bug sub-task", "Sub-task", "New Feature sub-task"]; n = 0
        for st in d["stories"]:
            for t in st["tasks"]: t["ty"] = kinds[n % 4]; n += 1
        route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/map.json*", mp)
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=people]", state="attached"); pg.evaluate("document.querySelector('[data-tab=people]').click()"); pg.wait_for_selector("#pplwho")
    pg.click('[data-pv="tree"]'); pg.click('[data-fold="open"]')
    ep = pg.locator("details.pe > summary .tt").all_inner_texts(); assert ep and all(("PROD-" in t) for t in ep if "without an epic" not in t), ep
    st = pg.locator("details.ps > summary .tt").all_inner_texts(); assert st and all(t.startswith("PROD-") for t in st), st
    types = {t.strip() for t in pg.locator("details.ps .ptr .t small").all_inner_texts()}; assert types <= {"Story sub-task", "Bug sub-task", "Sub-task", "New Feature sub-task", "User story"} and {"Story sub-task", "Bug sub-task"} <= types, types
    pg.click('[data-pv="task"]'); sm = [t.strip() for t in pg.locator(".ptr .t small").all_inner_texts()]; assert sm and all(x.split(" · ")[0] in ("Story sub-task", "Bug sub-task", "Sub-task", "New Feature sub-task", "User story", "User story with no sub-tasks") for x in sm), sm[:4]
    pg.click('[data-pv="story"]'); keys = pg.locator('.ptr[data-pk="s"] .k').all_inner_texts(); assert keys and all(k.startswith("PROD-") for k in keys)
    pg.click('[data-pv="epic"]'); keys = pg.locator('.ptr[data-pk="e"] .k').all_inner_texts(); assert keys and all(k.startswith("PROD-") or k == "–" for k in keys)
