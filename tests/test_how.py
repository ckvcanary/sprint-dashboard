"""How it works page: pictures first (24 Dec 2026), short labels, the detail under each (i), facts true to the code"""
import pytest

pytestmark = pytest.mark.guard
import json, re


def open_how(page):
    page.click('[data-tab="how"]'); page.wait_for_selector(".hw")


INVENTED = re.compile(r"copy job|saved copy|access pass|website host|timetable|publishing pass|words you may see", re.I)


def test_the_page_never_uses_an_invented_name(page):
    open_how(page); page.click("summary:has-text('Accounts and renewal')"); page.click("summary:has-text('Refresh limits')"); page.click("summary:has-text('Links')")
    assert not INVENTED.search(page.locator(".hw").inner_text())
    for i in range(page.locator(".hw [data-tip]:visible").count()):
        page.locator(".hw [data-tip]:visible").nth(i).hover(); txt = page.locator("#gtip").inner_text(); assert not INVENTED.search(txt), (i, txt)


def test_accounts_and_renewal_use_real_terms_and_say_who_owns_what(page):
    open_how(page); page.click("summary:has-text('Accounts and renewal')"); t = page.locator(".hw").inner_text()
    for w in ["GitHub Actions schedule", "cron-job.org timer", "cron-job.org: dashboard owner", "Atlassian API token", "GitHub token, Refresh button", "GitHub token, publishing", "12 Nov 2027", "ckvcanary", "chetan-3565", "No expiry", "Lets the Vercel refresh relay start a GitHub Actions run", "Lets the pull read Jira tickets and time logs", "Lets the dashboard owner publish changes to the GitHub repository"]: assert w in t, w
    assert "Jira API token" not in t and "WHAT IT DOES" in t.upper()


def test_info_boxes_use_the_hover_card_colours_and_stand_apart_from_the_page(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click('[data-tab="how"]'); pg.locator(".hw [data-tip]").nth(0).hover()
    bg = pg.evaluate("getComputedStyle(document.querySelector('#gtip')).backgroundColor"); page_bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    hover = pg.evaluate("(() => { const e = document.createElement('div'); e.className = 'tip'; document.body.appendChild(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; })()")
    assert bg == hover and bg != page_bg, (bg, hover, page_bg)      # the info boxes wear the colours of the graph hover card, which stands apart from the page


def test_tooltip_also_opens_from_the_keyboard(page):
    open_how(page); page.locator(".hw [data-tip]").nth(0).focus(); assert page.locator("#gtip").is_visible()
    page.keyboard.press("Escape"); assert not page.locator("#gtip").is_visible()


def test_usage_limits_use_a_short_table_and_a_live_team_wide_meter(page):
    open_how(page); page.click("summary:has-text('Refresh limits')"); t = page.locator(".lim").inner_text()
    assert "3 of 100" in t and "Stops at 95 of 100 pulls a day" in t and "Ignored while your refresh is running" in t and "No limit (public repository)" in t and "5,000 requests an hour" in t
    assert [x.upper() for x in page.locator(".lim th").all_inner_texts()] == ["RULE", "VALUE"] and "Limit" not in page.locator(".lim th").all_inner_texts() and "Reason" not in t and len(t) < 760
    assert "2 per pull, 1 per leave save" in t and "800 × 2 = 1,600" in t and "Only code changes and generated retrospectives, 100 a day" in t and "share the 100 site updates" not in t


def test_the_refresh_count_is_the_same_for_everyone_not_per_browser(ctx_factory, mock):
    d = mock.site / "data" / "runs.json"; runs = json.loads(d.read_text())
    for who in ("ckvcanary", "ckvcanary", "Scheduler", "ckvcanary"): runs.append({"at": "2026-11-13T10:00:00Z", "trigger": "manual" if who != "Scheduler" else "schedule", "ok": True, "issues": 1066, "sprint": "Sprint 24", "by": who})
    d.write_text(json.dumps(runs)); seen = []
    for _ in range(2):                                   # two separate browsers, two separate people
        pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.hover(".rfcard .ibtn"); pg.locator("#gtip").wait_for(); seen.append(re.search(r"(\d+) of 100", pg.locator("#gtip").inner_text()).group(1))
    assert seen == ["7", "7"], "3 earlier runs plus 4 added, counted for every person and every browser"


def test_links_are_grouped_by_what_they_are_for(page):
    open_how(page); page.click("summary:has-text('Links')"); heads = page.locator(".lgrp h4").all_inner_texts(); assert [h.upper() for h in heads] == ["USE", "BEHIND THE SCENES", "BACKUP"]
    hrefs = page.locator(".lgrp a").evaluate_all("els => els.map(e => e.href)")
    assert "https://sprint-dashboard-umber.vercel.app/" in hrefs and "https://vercel.com/chetan-3565/sprint-dashboard" in hrefs and "https://github.com/ckvcanary/sprint-dashboard" in hrefs and any(h.endswith("/actions/workflows/refresh.yml") for h in hrefs)
    use = page.locator(".lgrp > div").nth(0).inner_text(); assert "Team dashboard" in use and "Jira board" in use and "Vercel project" not in use
    for a in page.locator(".lgrp a").all(): assert a.get_attribute("target") == "_blank" and "noopener" in a.get_attribute("rel")


def test_no_personal_machine_or_name_is_mentioned(page):
    open_how(page); t = page.locator(".hw").text_content().lower()
    assert "chetan's" not in t and "chetan kumar" not in t and "my mac" not in t and "laptop" not in t.replace("no laptop needs to be on", "")


def test_no_secret_values_are_shown(page):
    open_how(page); t = page.locator(".hw").text_content()
    assert not re.search(r"github_pat_|ghp_|ATATT", t)




TIP = lambda page, k: (page.locator(f'.hw [data-tip="@{k}"]').first.hover(), page.locator("#gtip").inner_text())[1]


def test_flow_is_the_real_path_of_a_pull_with_arrowheads(page):
    open_how(page); f = page.locator("#hwflow .hxmain"); t = f.inner_text()
    names = [x.strip() for x in f.locator(".stn b").all_inner_texts()]
    assert names == ["Jira", "Vercel pull", "Blob store", "api/data", "Dashboard"], names      # 25 Dec 2026: the button path is the Vercel pull; GitHub Actions is the schedule, backup and archive (in the box of that step)
    assert "a Vercel function reads Jira" in t and "Vercel function hands it over" in t and "Deploys the page" not in t
    arr = f.locator(".hxcn svg"); assert arr.count() == 4 and all(a.locator("path").count() == 2 for a in arr.all()), "each arrow needs a shaft and a head"
    fb = page.locator("#hwflow .hxbk").inner_text(); assert "if the store does not answer" in fb.lower() and "copy of the data inside the site" in fb      # 24 Dec 2026: the backup path is one sentence, shown once
    assert "No site build" in page.locator("#hwflow").inner_text() and "15 seconds" in page.locator("#hwflow").inner_text()
    assert "copy inside the site" in TIP(page, "n4") and "No site build is needed" in TIP(page, "n3")


def test_blob_store_facts_live_in_its_info_box(page):
    """24 Dec 2026: the separate Blob store picture repeated the (i); the facts stay in the (i) of the Blob store card"""
    open_how(page); assert page.locator("#hwblob").count() == 0
    assert "2 per pull" in TIP(page, "kblob")


def test_two_kinds_of_pull_match_refresh_py(page):
    """full_pull_wanted(): only the morning scheduled pull reads everything; the button and 6:50 PM keep closed sprints that did not change"""
    open_how(page); k = page.locator("#hwkinds")
    rows = k.locator(".kp"); assert rows.count() == 2
    assert "Refresh button, 6:50 PM" in rows.nth(0).inner_text() and rows.nth(0).locator(".hxch.kept").count() == 3
    assert "10:50 AM" in rows.nth(1).inner_text() and rows.nth(1).locator(".hxch.kept").count() == 0 and "Board check" in rows.nth(1).inner_text() and "Technical documents" in rows.nth(1).inner_text()
    assert "(1 s) + (6 s) + (1 s) = 8 s" in TIP(page, "dquick")      # the Vercel pull (25 Dec 2026) and "only the sprints that changed" in TIP(page, "dquick")


def test_what_starts_a_pull_routes_through_the_relay(page):
    open_how(page); s = page.locator("#hwstart"); cards = s.locator(".chipc"); assert cards.count() == 3
    t = [c.inner_text() for c in cards.all()]
    assert "GitHub Actions schedule" in t[0] and "cron-job.org timer" in t[1] and "Refresh button" in t[2]
    assert all("10:50 AM and 6:50 PM IST" in x for x in t[:2]) and "10:45" not in s.inner_text()
    routes = [[r.strip() for r in c.locator(".hxrp").all_inner_texts()] for c in cards.all()]
    assert routes == [["GitHub Actions"], ["Relay", "GitHub Actions"], ["Relay", "GitHub Actions"]], routes      # GitHub's own schedule needs no relay; the timer and the button go through api/refresh
    assert "Retries 30 and 60 minutes later" in TIP(page, "c1") and "If one timer pulled, the other is skipped" in TIP(page, "c3") and "Every click starts a new pull" in TIP(page, "c2")


def test_day_bar_puts_the_slots_at_the_real_times_and_plots_real_pulls(page):
    open_how(page); d = page.locator("#hwday .hxdbar")
    lefts = d.locator(".slm").evaluate_all("els => els.map(e => e.style.left)"); assert lefts == ["45.14%", "78.47%"], lefts      # 10:50 and 18:50 of 24 h
    assert d.locator(".slm span").all_inner_texts() == ["10:50 AM", "6:50 PM"]
    assert d.locator(".rt").evaluate_all("els => els.map(e => e.style.left)") == ["47.22%", "49.31%", "80.56%", "82.64%"]      # the GitHub retries at +30 and +60 minutes
    assert d.locator(".pd").count() == 3 and d.locator(".pd.pdt").count() == 1, "the fixture has 3 pulls in the last 24 hours, one of them a timer pull"
    assert "3 pulls in the last 24 hours" in page.locator("#hwday").inner_text()


def test_relay_card_states_the_limits_of_api_refresh(page):
    open_how(page); r = page.locator("#hwrelay").inner_text()
    for w in ["A run is waiting? Your click joins it", "A run is reading Jira? One more is queued", "3 of 100", "Button stops at 95", "5 kept for the timers"]: assert w in r, w
    assert page.locator("#hwrelay .m95").evaluate("e => e.style.left") == "95%"
    assert "(95) − (3) = 92" in TIP(page, "relay")


def test_proof_shows_the_live_stamp_and_run_id(ctx_factory, mock):
    d = mock.site / "data" / "runs.json"; runs = json.loads(d.read_text()); runs[-1]["run"] = "19349999999"; d.write_text(json.dumps(runs))
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); open_how(pg)
    p = pg.locator("#hwproof"); stamp = pg.evaluate("tfmt(Date.parse(META.refreshedAt)).replace(' IST', '')")
    assert p.locator(".pfc").count() == 4 and p.locator(".stp em").all_inner_texts()[:3] == [stamp] * 3
    assert "19349999999" in p.inner_text() and stamp in p.locator(".stp.lr").inner_text() and "Pulled from Jira" in p.inner_text()


def test_proof_without_a_run_id_never_invents_one(page):
    open_how(page); assert "not recorded for this pull" in page.locator("#hwproof").inner_text()      # D31: no placeholder wording


def test_where_things_are_kept(page):
    open_how(page); v = page.locator("#hwkeep .hxv"); assert v.count() == 3
    b, g, s = (v.nth(i).inner_text() for i in range(3))
    assert "Vercel Blob store" in b and "Mumbai" in b and "1 GB" in b and "The last 3 pulls" in b and "Leave" in b and "PDFs up to 5 MB" in b
    assert "GitHub repository" in g and "ckvcanary/sprint-dashboard" in g and "data/retrospectives" in g and "One commit per save" in g
    assert "Vercel settings" in s and "GitHub secrets" in s and "Atlassian API token" in s
    assert not re.search(r"github_pat_|ghp_|ATATT|vercel_blob_rw", page.locator(".hw").text_content())


def test_the_save_and_generate_paths_are_shown_once_in_where_things_are_kept(page):
    """24 Dec 2026: the three add, generate and leave rails repeated the 'Where things are kept' cards; each fact is now shown once"""
    open_how(page); assert page.locator("#hwfiles, #hwadd, #hwgen, #hwleave").count() == 0
    k = page.locator("#hwkeep").inner_text()
    for w in ["Leave", "Added retrospectives", "Generated retrospectives", "In data/retrospectives", "PDFs up to 5 MB"]: assert w in k, w


def test_rules_reuse_the_page_info_boxes_and_carry_worked_examples(page):
    open_how(page); cards = page.locator("#hwrules .hxr"); assert cards.count() == 9
    keys = [c.locator(".hxbh .ibtn").get_attribute("data-tip") for c in cards.all()]
    assert keys == ["@closed", "@capcol", "@remaining", "@expected", "@team", "@late", "@bkpull", "@left", "@success"], keys      # the backlog card on How it works carries the pull steps; the Backlog page keeps the short box (D04)
    ex = {c.get_attribute("id"): c.locator(".rex").inner_text() if c.locator(".rex").count() else "" for c in cards.all()}
    assert "(9 days × 8 h) − (8 h leave) = 64 h" in ex["hrcap"]
    assert "(6 h) − (2 h) = 4 h" in ex["hrrem"] and "counted as 0 h" in ex["hrrem"] and "(4 h) + (0 h) = 4 h" in ex["hrrem"]
    assert "(54 h) / (9 days) = 6 h" in ex["hrpace"] and "(6 h) × (4) = 24 h" in ex["hrpace"]
    assert "(72 h) − (40 h) = 32 h" in ex["hrleft"] and "(17 / 20) × 100 = 85%" in ex["hrsucc"]
    assert "Sprint 25" in ex["hrlate"]
    for k in ("hrcap", "hrrem", "hrpace", "hrleft", "hrsucc"): assert "EXAMPLE" in ex[k].upper(), k      # every formula keeps a worked example
    # the pictures say what the numbers say: 1 planning day, 1 leave day and 8 working days of 8 h in 10 tiles; 4 of 9 pace days passed; 17 of 20 tasks closed
    assert page.locator("#hrcap .dt.hxpl").count() == 1 and page.locator("#hrcap .dt.hxleave").count() == 1 and page.locator("#hrcap .dt.hxwk").count() == 8
    assert page.locator("#hrpace .pc.hxon").count() == 4 and page.locator("#hrpace .pc").count() == 9 and page.locator("#hrsucc .sqs i.hxon").count() == 17


def test_closed_rule_uses_the_same_lists_as_every_page(page):
    open_how(page); lad = page.locator("#hrclosed .lad > div")
    got = {r.locator(".hxlvl").inner_text(): r.locator(".hxch").all_inner_texts() for r in lad.all()}
    want = page.evaluate("({ e: EPIC_CLOSED, s: STORY_CLOSED, t: TASK_CLOSED })")
    assert got["Epic"] == want["e"] and got["User story"] == want["s"] and got["Sub-task"] == want["t"] and got["Never"] == ["Technical Review", "In Documentation"]
    assert "Done" in TIP(page, "closed") and "documentation-task" in TIP(page, "closed")


def test_india_team_card_lists_the_seven(page):
    open_how(page); assert page.locator("#hrteam .tmin .tm").all_inner_texts() == page.evaluate("TEAM_IN")
    t = TIP(page, "team"); assert "Counts with all its sub-tasks" in t and "Outside the India team" in t


def test_watch_a_pull_replays_the_journey_once(page):
    open_how(page); f = page.locator("#hwflow .hxmain")
    assert "play" in f.get_attribute("class")
    it = page.evaluate("getComputedStyle(document.querySelector('#hwflow .hxmain .hxcn i')).animationIterationCount"); assert it == "1", "the dot travels once, never endlessly"
    page.click("[data-hwplay]"); assert "play" in f.get_attribute("class")
    assert page.evaluate("[...document.querySelectorAll('#v-how *')].every(e => getComputedStyle(e).animationIterationCount !== 'infinite')")


def test_reduced_motion_shows_a_still_page(ctx_factory, mock):
    pg = ctx_factory(); pg.emulate_media(reduced_motion="reduce"); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); open_how(pg)
    assert not pg.locator("[data-hwplay]").is_visible(), "no replay button when motion is reduced"
    names = pg.evaluate("[...document.querySelectorAll('#v-how .stn, #v-how .hxcn i')].map(e => getComputedStyle(e).animationName)")
    assert all(n == "none" for n in names), names
    assert not pg.locator("#hwflow .hxcn i").first.is_visible()


@pytest.mark.parametrize("w", [1440, 1280, 390, 320])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_overflow_small_text_or_clipped_pictures(ctx_factory, mock, w, scheme):
    pg = ctx_factory(width=w, height=844 if w < 721 else 900, scheme=scheme, touch=w < 721); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card", state="attached"); pg.click('[data-tab="how"]'); pg.wait_for_selector(".hw")
    pg.evaluate("document.querySelectorAll('#v-how details').forEach(d => d.open = true)")
    r = pg.evaluate("""() => {
      const out = { page: document.documentElement.scrollWidth - innerWidth, wide: [], small: [], clip: [] };
      const root = document.querySelector('#v-how'), rb = root.getBoundingClientRect();
      for (const e of root.querySelectorAll('*')) {
        const b = e.getBoundingClientRect(); if (!b.width || e.closest('svg') || e.closest('.scroll')) continue;
        if (b.right > rb.right + 1 || b.left < rb.left - 1) out.wide.push(e.className || e.tagName);
        const t = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        if (t && !e.classList.contains('ibtn') && parseFloat(getComputedStyle(e).fontSize) < 11) out.small.push((e.className || e.tagName) + ':' + e.textContent.trim().slice(0, 20));
        if (t && e.scrollWidth > e.clientWidth + 1 && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX)) out.clip.push(e.className);
      }
      return out; }""")
    assert r["page"] <= 0 and not r["wide"] and not r["small"] and not r["clip"], r


def test_phone_flow_is_vertical_and_info_buttons_have_room(ctx_factory, mock):
    pg = ctx_factory(width=320, height=640, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card", state="attached"); pg.click('[data-tab="how"]'); pg.wait_for_selector(".hw")
    xs = pg.evaluate("[...document.querySelectorAll('#hwflow .hxmain .stn')].map(e => Math.round(e.getBoundingClientRect().left))"); assert len(set(xs)) == 1, "stacked on a phone"
    assert pg.evaluate("document.querySelector('[data-hwplay]').getBoundingClientRect().height") >= 36
    for b in pg.locator("#v-how .stn .ibtn").all()[:8]:
        b.evaluate("e => e.scrollIntoView({block: 'center'})")
        hit = b.evaluate("e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return [-20, 20].every(d => document.elementFromPoint(x + d, y) === e || document.elementFromPoint(x, y + d) === e) }")
        assert hit, "the (i) keeps a 44 px touch area"


def test_info_buttons_show_a_tooltip_on_hover_and_never_expand_the_cards(page):
    open_how(page); btns = page.locator(".hw [data-tip]:visible"); n = btns.count(); assert n >= 20, n      # fewer after the 24 Dec clean-up: each fact once
    h0 = [s.bounding_box()["height"] for s in page.locator(".stn").all()]
    page.locator('.hw [data-tip="@n2"]').scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator('.hw [data-tip="@n2"]').hover(); tip = page.locator("#gtip")      # the flow now sits below the rules: scroll first, as a scroll closes a tip; tip.wait_for(); assert "GitHub's servers" in tip.inner_text() and "Atlassian API token" in tip.inner_text()
    assert [s.bounding_box()["height"] for s in page.locator(".stn").all()] == h0, "the cards must not grow"
    page.mouse.move(5, 5); tip.wait_for(state="hidden")
    for i in range(n):      # every (i) on the page has a box with content
        b = btns.nth(i); b.scroll_into_view_if_needed(); b.hover(); page.wait_for_timeout(60); assert len(tip.inner_text()) > 10, b.get_attribute("data-tip")
