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
    # 28 Dec 2026 (wave 3): epic and story rows are the glass gradient (--gE, --gS) built from --epic and --story, so list rows are read as background-image, compared with a probe that uses the same token
    img = lambda sel: page.evaluate("s => getComputedStyle(document.querySelector(s)).backgroundImage", sel)
    tok = lambda t: page.evaluate("(t) => { const e = document.createElement('i'); e.style.background = 'var(' + t + ')'; document.body.appendChild(e); const v = getComputedStyle(e).backgroundImage; e.remove(); return v; }", t)
    gE, gS = tok("--gE"), tok("--gS")
    assert gE.startswith("linear-gradient") and gE != gS
    # the open sticky heading must be opaque (content scrolls under it), so the summary keeps the solid level colour; the list rows carry the gradient
    assert bg(".pe > summary") == epic and bg(".ps > summary") == story and bg(".kb.e") == epic and bg(".kb.s") == story
    assert page.evaluate("getComputedStyle(document.querySelector('.ptasks .ptr .k')).color") == taskInk
    page.click('[data-pv="epic"]'); assert img(".plist .ptr:not(.hd)") == gE
    page.click('[data-pv="story"]'); assert img(".plist .ptr:not(.hd)") == gS
    page.click('[data-pv="task"]'); assert page.evaluate("getComputedStyle(document.querySelector('.plist .ptr:not(.hd) .k')).color") == taskInk and img(".plist .ptr:not(.hd)") not in (gE, gS)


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


# ---------------- leave form: name, From, To, hours per day, Save (27 Dec 2026 redesign) ----------------
def leave_page(ctx_factory, mock, saved=None, who="Sumit", width=1440):
    pg = ctx_factory(width=width)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps(saved if saved is not None else {"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom")
    if who: pg.select_option("#lvme", who)
    return pg


def pick(pg, frm, to=None):
    pg.fill("#lvfrom", frm); pg.fill("#lvto", to or "")


def on(pg, d): return pg.evaluate("d => LEAVE_FLAT.some(x => x.name === lvMe && x.date === d && +x.hours > 0)", d)
def cell(pg, d): return pg.locator(f'#lvteam .tmcell[data-d="{d}"]')
def toast(pg): return pg.locator(".tst.error").inner_text()


def test_the_form_has_name_from_to_hours_and_save_and_nothing_else(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, who=None)
    assert pg.locator("#lvedit h3").inner_text() == "Apply for leave" and pg.locator("#lvedit #lvcal, #lvedit .lvd, #lvedit .lvleg").count() == 0, "no calendar in the form"
    assert [x.strip().lower() for x in pg.locator("#lvedit .lvform .fl:visible").all_inner_texts()] == ["your name", "from", "to", "hours per day"]
    assert pg.locator("#lvfrom").get_attribute("type") == "date" and pg.locator("#lvto").get_attribute("type") == "date"
    assert pg.locator("#lvmode option").all_inner_texts() == ["Full day, 8 h", "Half day, 4 h", "Custom"] and pg.locator("#lvhf").is_hidden()
    assert pg.locator("#lvme option").all_inner_texts() == ["Choose", "Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]
    assert pg.locator("#lvsave").is_disabled() and pg.locator("#lvremove").is_disabled() and pg.locator("#lvedit").inner_text().count("approv") == 0 and pg.locator("#lvedit").inner_text().lower().count("reject") == 0
    assert pg.locator("#lvedit .lvwarn, #lvedit [role=alert]").count() == 0, "errors are toasts, never inline"


def test_a_name_and_a_first_day_enable_save_and_a_period_counts_working_days(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); assert pg.locator("#lvsave").is_disabled() and pg.locator("#lvsum").inner_text() == "Choose the first day"
    pick(pg, "2026-12-29"); assert pg.locator("#lvsave").is_enabled() and pg.locator("#lvsum").inner_text() == "1 working day, 8 h"
    pick(pg, "2026-12-28", "2026-12-31"); assert pg.locator("#lvsum").inner_text() == "4 working days, 32 h"
    pick(pg, "2026-12-25", "2026-12-29"); assert pg.locator("#lvsum").inner_text() == "3 working days, 24 h", "Sat and Sun are skipped"
    pg.select_option("#lvmode", "half"); assert pg.locator("#lvsum").inner_text() == "3 working days, 12 h"
    pg.select_option("#lvme", ""); assert pg.locator("#lvsave").is_disabled()


def test_moving_from_past_to_pulls_to_along_and_to_before_from_is_a_toast_on_save(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pick(pg, "2026-12-28", "2026-12-30"); pg.fill("#lvfrom", "2026-12-31")
    assert pg.locator("#lvto").input_value() == "2026-12-31", "From past To moves To along"
    pg.fill("#lvto", "2026-12-29"); assert "before" in pg.locator("#lvsum").inner_text() and pg.locator("#lvsave").is_disabled() and pg.locator("#lvremove").is_disabled()      # 28 Dec 2026: a backwards period cannot be saved; the reason is in the line and in the toast of a forced check
    pg.evaluate("lvCheck(false)"); pg.wait_for_selector(".tst.error"); assert "before" in toast(pg) and not pg.evaluate("lvBusy")


def test_a_weekend_only_period_and_a_too_long_period_are_refused_with_a_toast(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pick(pg, "2026-12-26", "2026-12-27"); assert "No working days" in pg.locator("#lvsum").inner_text()
    assert pg.locator("#lvsave").is_disabled() and pg.locator("#lvremove").is_disabled(); pg.evaluate("lvCheck(false)"); pg.wait_for_selector(".tst.error"); assert "weekend" in toast(pg).lower()
    pick(pg, "2026-12-28", "2027-04-30"); assert pg.locator("#lvsave").is_disabled() and "62" in pg.locator("#lvsum").inner_text()      # 28 Dec 2026 (QA7): Save is disabled and the line says why
    pg.evaluate("lvCheck(false)"); pg.wait_for_function("[...document.querySelectorAll('.tst.error')].some(e => e.innerText.includes('62'))")


def test_date_fields_are_limited_to_what_the_service_accepts_and_empty_values_are_ignored(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); today = dt.date.fromisoformat(pg.evaluate("todayIST()"))
    assert pg.locator("#lvfrom").get_attribute("min") == (today - dt.timedelta(days=60)).isoformat() and pg.locator("#lvfrom").get_attribute("max") == (today + dt.timedelta(days=400)).isoformat()
    pick(pg, "2026-12-29"); pg.fill("#lvfrom", ""); assert pg.locator("#lvsave").is_disabled() and pg.locator("#lvsum").inner_text() == "Choose the first day"
    pg.evaluate("lvFrom = 'abc'; lvTo = '2026-13-45'; lvDerive()"); assert pg.evaluate("lvSel.length") == 0


def test_an_existing_period_presets_the_hours_and_is_named_in_the_line(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pick(pg, "2026-11-13")
    assert pg.locator("#lvmode").input_value() == "custom" and pg.locator("#lvh").input_value() == "6" and pg.locator("#lvhf").is_visible() and pg.locator("#lvremove").is_enabled()
    assert pg.locator("#lvsum").inner_text() == "1 working day, 6 h, 1 already saved"


def test_hours_per_day_full_half_and_custom_with_the_input_aligned(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pick(pg, "2026-12-29")
    assert pg.locator("#lvmode").input_value() == "full" and pg.locator("#lvhf").is_hidden()
    pg.select_option("#lvmode", "half"); assert pg.locator("#lvsave").is_enabled()
    pg.select_option("#lvmode", "custom"); h = pg.locator("#lvh"); assert h.is_visible()
    for bad in ["9", "0", "0.3", "", "-1", "7.25"]:
        h.fill(bad); assert pg.locator("#lvsave").is_disabled() and "0.5 to 8" in pg.locator("#lvsum").inner_text(), bad      # 28 Dec: Save is off with the reason beside it (it was a toast after the click)
    for good in ["3", "0.5", "7.5", "8"]: h.fill(good); assert pg.locator("#lvsum").inner_text() == f"1 working day, {good if good != '8' else '8'} h", good
    boxes = pg.evaluate("[...document.querySelectorAll('#lvedit .lvform .ctl, #lvedit .lvfoot .btn')].filter(e => e.offsetParent).map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.height), Math.round(r.top)]; })")
    assert len({b[0] for b in boxes}) == 1 and boxes[0][0] == 40, boxes
    assert len({b[1] for b in boxes[:5]}) == 1, "name, From, To, Hours per day and Hours share one baseline: " + str(boxes)


def test_enter_in_a_field_saves(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pg.evaluate("window.__s = 0; const f = window.fetch; window.fetch = (u, o) => { if (String(u).includes('/api/leave')) window.__s++; return f(u, o); }")
    pick(pg, "2026-12-29"); pg.press("#lvto", "Enter"); pg.wait_for_function("window.__s === 1")


def test_picking_dates_keeps_the_field_open_and_focused(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock); pg.evaluate("document.querySelector('#lvfrom').dataset.keep = '1'"); pg.fill("#lvfrom", "2026-12-29")
    assert pg.evaluate("document.querySelector('#lvfrom').dataset.keep") == "1", "the field is not rebuilt when a date changes (an open date picker would close)"


def test_all_leave_is_one_orange_whoever_it_belongs_to_in_light_and_dark(ctx_factory, mock):
    for scheme in ("light", "dark"):
        pg = ctx_factory(); pg.emulate_media(color_scheme=scheme)
        pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": [{"name": "Sumit", "date": "2026-11-17", "hours": 8}, {"name": "Aditi", "date": "2026-11-17", "hours": 8}]}), content_type="application/json"))
        pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvteam .tmcell.has")
        tok = lambda name, prop="color": pg.evaluate("(a) => { const e = document.createElement('i'); e.style[a[1]] = 'var(' + a[0] + ')'; document.body.appendChild(e); const v = getComputedStyle(e)[a[1]]; e.remove(); return v; }", [name, prop])
        dots = pg.evaluate("[...document.querySelectorAll('#lvteam .tmdot:not(.part)')].map(e => getComputedStyle(e).backgroundColor)")
        assert dots and set(dots) == {tok("--amber", "backgroundColor")}, (scheme, "every dot is the one orange")


def test_month_buttons_of_the_team_calendar_move_and_stop_at_the_limits(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock)
    pg.click('#lvteam [data-lvm="1"]'); assert pg.locator("#lvteam .lvmonth b").inner_text() == "December 2026" and "December 2026" in pg.locator("#lvlist h3").inner_text()
    for _ in range(16): pg.click('#lvteam [data-lvm="1"]') if pg.locator('#lvteam [data-lvm="1"]').is_enabled() else None
    assert pg.locator('#lvteam [data-lvm="1"]').is_disabled() and pg.locator("#lvteam .lvmonth b").inner_text() == "December 2027"


def test_leave_written_by_the_form_is_read_even_outside_a_sprint(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, saved={"_all": [{"name": "Aditi", "date": "2026-11-17", "hours": 8}, {"name": "Aditi", "date": "2026-11-26", "hours": 3}]}, who="Aditi")
    assert on(pg, "2026-11-17") and on(pg, "2026-11-26") and "2" == pg.locator("#lvlist .stat b").first.inner_text()
    assert pg.evaluate("Object.keys(LEAVE)") == ["S24"], "17 Nov sits in Sprint 24; 26 Nov is between sprints and only shows in the calendar"
    pg.evaluate("selOne = 'S24'"); pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx")      # 27 Dec: the capacity after leave lives on Capacity, not in a copy on Burndown
    row = pg.evaluate("[...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim() === 'Aditi')"+".cells.length && [...[...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim() === 'Aditi').cells].map(c => c.innerText.trim())")
    assert row[2] == "8" and row[3] == "56", row


def test_old_sprint_lists_and_new_entries_for_the_same_day_are_one_leave(ctx_factory, mock):
    pg = leave_page(ctx_factory, mock, saved={"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}], "_all": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]})
    assert pg.evaluate("LEAVE_FLAT.length") == 1 and pg.evaluate("LEAVE.S24.length") == 1


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1440])
def test_the_form_fits_every_width_with_equal_controls(ctx_factory, mock, width):
    pg = leave_page(ctx_factory, mock, width=width); pg.select_option("#lvmode", "custom"); pick(pg, "2026-12-29")
    assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "no sideways scroll"
    assert pg.evaluate("[...document.querySelectorAll('#lvedit .ctl, #lvedit .btn')].filter(e => e.offsetParent).every(e => { const r = e.getBoundingClientRect(); return r.left >= -1 && r.right <= innerWidth + 1; })")
    hs = pg.evaluate("[...document.querySelectorAll('#lvedit .ctl, #lvedit .btn')].filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().height))")
    assert len(set(hs)) == 1 and hs[0] in (40, 44), hs
    assert not pg.errors if hasattr(pg, "errors") else True


# ---------------- Team calendar: names with dots, today always visible ----------------
def test_team_calendar_shows_first_names_with_a_dot_and_plus_n(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, [{"name": n, "date": "2026-12-28", "hours": 8} for n in ("Abhishek", "Aditi", "Nikita", "Rushikesh", "Sumit")] + [{"name": "Sumit", "date": "2026-12-29", "hours": 4}], who=None)
    pg.wait_for_function("document.querySelector('#lvteam .tmdot')")
    c = cell(pg, "2026-12-28"); txt = c.inner_text(); assert "Abhishek" not in txt and txt.strip() == "28", txt      # 28 Dec 2026: dots only, names live in the popover
    assert c.locator(".tmdot").count() == 5 and cell(pg, "2026-12-29").locator(".tmdot.part").count() == 1 and "4 h" in cell(pg, "2026-12-29").get_attribute("aria-label")
    assert pg.evaluate("[...document.querySelectorAll('#lvteam .tmcell')].every(c => c.scrollHeight <= c.clientHeight + 1 && c.scrollWidth <= c.clientWidth + 1)"), "nothing runs out of a cell"
    assert "Rushikesh" in c.get_attribute("aria-label")


def test_today_stays_visible_when_it_is_a_leave_day(ctx_factory, mock):
    for scheme in ("light", "dark"):
        pg = ctx_factory(); pg.goto(mock.url + "/index.html"); today = pg.evaluate("todayIST()"); m = today[:7]; pg.close()
        pg = leave_with(ctx_factory, mock, [{"name": "Chetan", "date": today, "hours": 8}], who=None, month=m); pg.emulate_media(color_scheme=scheme)
        c = cell(pg, today); n = c.locator(".n")
        assert c.evaluate("e => getComputedStyle(e).boxShadow") != "none", "a ring"
        assert n.evaluate("e => getComputedStyle(e).backgroundColor") != "rgba(0, 0, 0, 0)" and "Chetan" in c.get_attribute("aria-label") and c.locator(".tmdot").count() == 1, (scheme, "number badge, ring and the leave chip all show")


# ---------------- saving, end to end against the local stand-in for the relay and the GitHub job ----------------
from leave_server import Server


@pytest.fixture
def live(browser):
    sv = Server(delay=0.8, leave={"S24": [{"name": "Sumit", "date": "2026-11-13", "hours": 6}]}); made = []
    def open_(name="Sumit", width=1440):
        c = browser.new_context(viewport={"width": width, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth', 'fa9304349b9d');"); made.append(c)
        pg = c.new_page(); pg.errors = []; pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        pg.goto(sv.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom")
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
    pg = live.open(); d = far(5); pick_month(pg, d); pick(pg, d)
    pg.evaluate("(() => { const f = window.fetch; window.fetch = (...a) => new Promise(r => setTimeout(() => r(f(...a)), 700)); })()")      # a fast machine answers before the check looks: hold the request so the working state can be seen (26 Dec 2026, flaky under load)
    pg.click("#lvsave")
    assert pg.locator("#lvsave").inner_text() == "Saving" and pg.locator("#lvsave").is_disabled(), "the button says it is working"
    pg.wait_for_selector(".tst.success", timeout=20000); assert "Leave saved" in pg.locator(".tst.success").inner_text()
    assert saved(live) == {("Sumit", d): 8} and on(pg, d) and pg.locator("#lvfrom").input_value() == "" and pg.locator("#lvsave").is_disabled()
    assert pg.locator("#lvlist tbody tr", has_text="Sumit").count() >= 1
    pg.reload(); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom"); pick_month(pg, d)
    assert pg.locator("#lvme").input_value() == "Sumit" and on(pg, d), "after a reload the page reads the saved file"


def test_half_day_and_hours_of_your_own_are_saved_and_shown(live):
    pg = live.open(); d1, d2 = far(5), far(12); pick_month(pg, d1)
    pick(pg, d1); pg.select_option('#lvmode', 'half'); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live)[("Sumit", d1)] == 4 and on(pg, d1)
    pick_month(pg, d2); pick(pg, d2); pg.select_option('#lvmode', 'custom'); pg.fill("#lvh", "2.5"); pg.click("#lvsave"); wait_saved(live, ("Sumit", d2))
    pg.wait_for_function("(d) => LEAVE_FLAT.some(x => x.date === d && x.hours === 2.5)", arg=d2)
    assert saved(live)[("Sumit", d2)] == 2.5 and on(pg, d2)
    assert pg.locator("#lvlist tbody tr", has_text="2.5 h").count() >= 1


def test_several_days_can_be_saved_with_the_same_hours(live):
    pg = live.open(); a, b = far(5), far(6)
    if a[:7] != b[:7]: b = a
    pick_month(pg, a); pick(pg, a)
    if b != a: pick(pg, a, b)
    pg.select_option('#lvmode', 'custom'); pg.fill("#lvh", "3"); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert set(saved(live).values()) == {3} and {k[1] for k in saved(live)} >= {a, b}


def test_an_existing_day_can_be_changed_from_part_day_to_full_day(live):
    pg = live.open(); pick_month(pg, "2026-11-13"); pg.evaluate("lvMonth = '2026-11'; renderLeave()")
    pick(pg, "2026-11-13"); assert pg.locator("#lvh").input_value() == "6"; pg.select_option('#lvmode', 'full'); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live)[("Sumit", "2026-11-13")] == 8 and on(pg, "2026-11-13")


def test_removing_leave_writes_the_removal_and_keeps_the_rest(live):
    pg = live.open(); pg.evaluate("lvMonth = '2026-11'; renderLeave()")
    pick(pg, "2026-11-13"); pg.click("#lvremove"); pg.wait_for_selector(".tst.success", timeout=20000); assert "Leave removed" in pg.locator(".tst.success").inner_text()
    assert live.leave().get("S24", []) == [] and saved(live) == {} and not on(pg, "2026-11-13")


def test_one_person_cannot_overwrite_anothers_days(live):
    a = live.open("Aditi"); b = live.open("Sumit"); d = far(9); pick_month(a, d); pick_month(b, d)
    pick(a, d); a.click("#lvsave"); a.wait_for_selector(".tst.success", timeout=20000)
    pick(b, d); b.select_option('#lvmode', 'half'); b.click("#lvsave"); b.wait_for_selector(".tst.success", timeout=20000)
    assert saved(live) == {("Aditi", d): 8, ("Sumit", d): 4}


def test_two_saves_at_the_same_time_both_arrive(live):
    a = live.open("Aditi"); b = live.open("Nikita"); d = far(10); pick_month(a, d); pick_month(b, d)
    pick(a, d); pick(b, d); a.click("#lvsave"); b.click("#lvsave")
    a.wait_for_selector(".tst.success", timeout=25000); b.wait_for_selector(".tst.success", timeout=25000)
    assert {k[0] for k in saved(live) if k[1] == d} == {"Aditi", "Nikita"}


def test_the_server_refuses_bad_changes_and_the_page_says_so(live):
    pg = live.open(); d = far(4); pick_month(pg, d); pick(pg, d)
    pg.evaluate("window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/leave') ? window._f(u, Object.assign({}, o, {body: JSON.stringify({name: 'Sumit', changes: [{date: '2026-12-05', hours: 8}]})})) : window._f(u, o)")   # a Saturday
    pg.click("#lvsave"); pg.wait_for_selector(".tst.error"); assert "Weekends" in pg.locator(".tst.error").inner_text() and pg.locator("#lvfrom").input_value() == d and pg.locator("#lvsave").is_enabled(), "the dates stay so it can be sent again"
    assert all(k[1] != "2026-12-05" for k in saved(live))


@pytest.mark.parametrize("mode,text", [("down", "GitHub answered 500"), ("limit", "Too many updates"), ("missing", "not switched on")])
def test_service_problems_keep_the_selection_and_say_what_happened(live, mode, text):
    live.mode = mode; pg = live.open(); d = far(4); pick_month(pg, d); pick(pg, d); pg.click("#lvsave"); pg.wait_for_selector(".tst.error")
    assert text in pg.locator(".tst.error").inner_text() and pg.locator("#lvfrom").input_value() == d and pg.locator("#lvsave").is_enabled()
    live.mode = "ok"; pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000); assert ("Sumit", d) in saved(live), "sending again works"


def test_when_the_service_cannot_be_reached_the_page_says_so(live):
    pg = live.open(); d = far(4); pick_month(pg, d); pick(pg, d)
    pg.evaluate("window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/leave') ? Promise.reject(new TypeError('Failed to fetch')) : window._f(u, o)")
    pg.click("#lvsave"); pg.wait_for_selector(".tst.error"); assert "could not be reached" in pg.locator(".tst.error").inner_text() and pg.locator("#lvfrom").input_value() == d and pg.locator("#lvsave").is_enabled()


def test_a_save_that_never_reaches_the_file_is_reported_as_not_confirmed(live):
    live.mode = "lost"; pg = live.open(); d = far(4); pick_month(pg, d); pick(pg, d)
    pg.evaluate("window._st = window.setTimeout; window.setTimeout = (f, ms, ...a) => window._st(f, ms > 1000 ? 5 : ms, ...a)")      # do not wait the real 96 seconds
    pg.click("#lvsave"); pg.wait_for_selector(".tst.info", timeout=90000)      # 24 checks of up to three sources each: on a loaded machine 20 s was not enough (26 Dec 2026)
    assert "not confirmed" in pg.locator(".tst.info").inner_text() and ("Sumit", d) not in saved(live)


def test_buttons_are_locked_while_saving_so_a_double_click_sends_once(live):
    live.delay = 2.0; pg = live.open(); d = far(4); pick_month(pg, d); pick(pg, d); pg.click("#lvsave"); pg.locator("#lvsave").dispatch_event("click"); pg.locator("#lvsave").dispatch_event("click")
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
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom"); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    pick(pg, "2026-12-07", "2026-12-08"); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    pg.evaluate("lvMonth = '2026-11'; renderLeave()"); pick(pg, "2026-11-30"); pg.select_option('#lvmode', 'half'); pg.click("#lvsave"); wait_saved(live, ("Aditi", "2026-11-30")); pg.wait_for_function("!lvBusy", timeout=25000)
    assert sorted(saved(live).items()) == [(("Aditi", "2026-11-30"), 4), (("Aditi", "2026-12-07"), 8), (("Aditi", "2026-12-08"), 8)]
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); after = row()["Aditi"]
    assert after[1] == est and float(after[2]) == 16 and float(after[3]) == 56, ("capacity page: 16 h of leave on capacity days, the planning day does not count", before, after)
    assert float(row()["Team"][2]) >= 16
    pg.click('[data-tab="people"]'); pg.wait_for_selector("#pplwho"); card = " ".join(pg.locator("#v-people .pplstats .stat:last-child").inner_text().split()); assert "of 56 h capacity after leave" in card and card.split("h")[0] == " ".join(card0.split()).split("h")[0], (card0, card)
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="person"]'); pg.select_option("#bdwho", "Aditi"); pg.wait_for_selector("#tplan")
    plan1 = [c for c in pg.evaluate("[...document.querySelectorAll('#tplan tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))") if c[0] == "Aditi"][0]
    assert plan1[2] == plan0[2] and plan1[3] == plan0[3], "original and remaining estimate do not change with leave"
    pg.click('[data-tab="cap"]'); pg.wait_for_selector("#leavep")
    days = pg.evaluate("[...document.querySelectorAll('#leavep table:first-of-type tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim()))")
    assert [d[1] for d in days] == ["Mon 30 Nov", "Mon 7 Dec – Tue 8 Dec"] and days[0][4] == "No, Sprint Planning day" and days[1][4] == "Yes" and days[1][3] == "16" and days[1][2] == "2"      # the two full days are one period
    pg.click('[data-tab="bd"]'); pg.click('[data-bdview="overall"]'); assert pg.locator("#capov").inner_text()


def test_removing_the_leave_puts_capacity_back_everywhere(live):
    pg = live.open("Aditi"); pg.evaluate("selOne = 'S25'"); pg.click('[data-tab="leave"]'); pg.evaluate("lvMonth = '2026-12'; renderLeave()")
    pick(pg, "2026-12-09"); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=20000)
    pg.click('[data-tab="cap"]'); pg.wait_for_selector(".capx"); assert pg.evaluate("[...document.querySelectorAll('.capx tbody tr')].find(r => r.cells[0].innerText.trim() === 'Aditi').cells[3].innerText") == "64"      # 72 h less one full day of leave (8 h)
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom"); pg.evaluate("lvMonth = '2026-12'; renderLeave()"); pick(pg, "2026-12-09"); pg.click("#lvremove"); pg.wait_for_function("!lvBusy && !LEAVE_FLAT.some(x => x.date === '2026-12-09')", timeout=25000)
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
    pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom"); pg.select_option("#lvme", "Sumit")
    d = far(5); pick_month(pg, d); pick(pg, d); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=30000); c.close()
    assert seen and all(u.startswith("https://api.github.com/repos/ckvcanary/sprint-dashboard/contents/data/leave.json?ref=main&v=") for u, a in seen if u != "RAW"), seen
    assert all(a == "application/vnd.github.raw+json" for u, a in seen) and not any(u == "RAW" for u, a in seen)
    assert ("Sumit", d) in saved(live)


def test_when_the_github_api_is_limited_the_save_is_confirmed_from_the_sites_own_copy(live, browser):
    c = browser.new_context(viewport={"width": 1440, "height": 900}); c.add_init_script("localStorage.setItem('sd_auth', 'fa9304349b9d');")
    pg = c.new_page()
    pg.route("http://fake-dash.vercel.app/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("http://fake-dash.vercel.app", live.url))))
    pg.route("https://api.github.com/**", lambda r: r.fulfill(status=403, body=json.dumps({"message": "API rate limit exceeded"}), content_type="application/json", headers={"access-control-allow-origin": "*"}))
    pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto("http://fake-dash.vercel.app/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.click('[data-tab="leave"]'); pg.wait_for_selector("#lvfrom"); pg.select_option("#lvme", "Nikita")
    d = far(5); pick_month(pg, d); pick(pg, d); pg.click("#lvsave"); pg.wait_for_selector(".tst.success", timeout=30000); c.close()
    assert ("Nikita", d) in saved(live)


def leave_with(ctx_factory, mock, entries, who=None, width=1440, month="2026-12"):
    import json
    pg = ctx_factory(width=width)
    pg.route("**/data/leave.json*", lambda r: r.fulfill(body=json.dumps({"_all": entries}), content_type="application/json"))
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=leave]", state="attached"); pg.evaluate("document.querySelector('[data-tab=leave]').click()"); pg.wait_for_selector("#lvfrom")
    if who: pg.select_option("#lvme", who)
    pg.evaluate(f"lvMonth = '{month}'; renderLeave()"); pg.wait_for_selector("#lvfrom"); return pg


def hover_day(pg, d):
    c = cell(pg, d); c.scroll_into_view_if_needed(); pg.wait_for_timeout(150); c.hover(); pg.wait_for_timeout(120)


ENTRIES = [{"name": "Aditi", "date": "2026-12-22", "hours": 8}, {"name": "Sumit", "date": "2026-12-22", "hours": 4}, {"name": "Nikita", "date": "2026-12-31", "hours": 8}]


def test_pointing_at_a_day_shows_at_once_who_is_on_leave_and_for_how_many_hours(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan")
    hover_day(pg, "2026-12-22"); t = pg.locator("#lvtip"); t.wait_for(timeout=3000); assert t.is_visible(), "shown with no delay: nothing to wait for"
    txt = t.inner_text(); assert "Tue 22 Dec" in txt and "Aditi" in txt and "8 h" in txt and "Sumit" in txt and "4 h" in txt and "2 people on leave" in txt, txt
    hover_day(pg, "2026-12-23"); assert pg.locator("#lvtip").count() == 0, "a day with nobody away shows nothing"
    pg.mouse.move(5, 5); pg.wait_for_timeout(120); assert pg.locator("#lvtip").count() == 0, "it goes away when the pointer leaves"
    assert pg.locator("#lvteam .tmcell[title]").count() == 0, "no slow browser tooltips"


def test_the_count_chip_is_everyone_on_leave_that_day_on_a_narrow_calendar(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who=None, width=390)
    pg.wait_for_function("document.querySelector('#lvteam .tmchip.count')")
    cnt = lambda d: cell(pg, d).locator(".tmchip.count").inner_text() if cell(pg, d).locator(".tmchip.count").count() else ""
    assert cnt("2026-12-31") == "1" and cnt("2026-12-22") == "2" and cnt("2026-12-24") == ""


def test_the_team_calendar_cells_show_the_same_tip(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan")
    hover_day(pg, "2026-12-22"); txt = pg.locator("#lvtip").inner_text()
    assert "Aditi" in txt and "Sumit" in txt and "2 people on leave" in txt, txt
    hover_day(pg, "2026-12-31"); assert "Nikita" in pg.locator("#lvtip").inner_text() and "Aditi" not in pg.locator("#lvtip").inner_text()


def test_the_tip_stays_on_screen_on_a_phone(ctx_factory, mock):
    pg = leave_with(ctx_factory, mock, ENTRIES, who="Chetan", width=390)
    cell(pg, "2026-12-31").scroll_into_view_if_needed(); cell(pg, "2026-12-31").click(); pg.wait_for_selector("#lvtip"); b = pg.locator("#lvtip").bounding_box(); assert b["x"] >= 0 and b["x"] + b["width"] <= 390 and b["y"] >= 0, b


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
