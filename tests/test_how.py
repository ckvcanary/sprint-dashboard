"""How it works page: plain words for people who are not technical"""
import pytest

pytestmark = pytest.mark.guard
import json, re


def open_how(page):
    page.click('[data-tab="how"]'); page.wait_for_selector(".hw")


INVENTED = re.compile(r"copy job|saved copy|access pass|website host|timetable|publishing pass|words you may see", re.I)


def test_flow_uses_the_real_names_with_arrowheads(page):
    open_how(page); t = page.locator(".flow").first.inner_text()
    for w in ["Jira", "GitHub Actions", "Reads the Jira REST API", "Vercel Blob", "Private data store", "Vercel function", "api/data hands it to the page", "Dashboard"]: assert w in t, w      # 24 Dec 2026: no site build per pull
    assert "Deploys the page" not in t and "Commits JSON data" not in t
    arr = page.locator(".flow").first.locator(".arr svg"); assert arr.count() == 4
    for a in arr.all(): assert a.locator("path").count() == 2, "each arrow needs a shaft and a head"


def test_what_starts_github_actions_is_two_short_cards(page):
    open_how(page); s = page.locator("#hwstart"); t = s.inner_text().lower()
    assert "what starts github actions" in t and "github actions schedule" in t and "cron-job.org timer" in t and t.count("every day at 10:50 am and 6:50 pm ist") == 2 and "10:45" not in t and "refresh button" in t and "anyone on the team" in t and s.locator("p").count() == 0
    assert s.locator(".chipc").count() == 3 and s.locator(".or").count() == 2


def test_the_page_never_uses_an_invented_name(page):
    open_how(page); page.click("summary:has-text('Accounts and renewal')"); page.click("summary:has-text('Refresh limits')"); page.click("summary:has-text('Links')")
    assert not INVENTED.search(page.locator(".hw").inner_text())
    for i in range(page.locator(".hw [data-tip]:visible").count()):
        page.locator(".hw [data-tip]:visible").nth(i).hover(); txt = page.locator("#gtip").inner_text(); assert not INVENTED.search(txt), (i, txt)


def test_accounts_and_renewal_use_real_terms_and_say_who_owns_what(page):
    open_how(page); page.click("summary:has-text('Accounts and renewal')"); t = page.locator(".hw").inner_text()
    for w in ["GitHub Actions schedule", "cron-job.org timer", "cron-job.org: dashboard owner", "Atlassian API token", "GitHub token, Refresh button", "GitHub token, publishing", "12 Nov 2027", "ckvcanary", "chetan-3565", "No expiry", "Lets the Vercel refresh relay start a GitHub Actions run", "Lets the pull read Jira tickets and time logs", "Lets the dashboard owner publish changes to the GitHub repository"]: assert w in t, w
    assert "Jira API token" not in t and "WHAT IT DOES" in t.upper()


def test_info_buttons_show_a_tooltip_on_hover_and_never_expand_the_cards(page):
    open_how(page); btns = page.locator(".hw [data-tip]:visible"); assert btns.count() == 29
    h0 = [n.bounding_box()["height"] for n in page.locator(".node").all()]
    btns.nth(1).hover(); tip = page.locator("#gtip"); tip.wait_for(); assert "GitHub's servers" in tip.inner_text() and "Atlassian API token" in tip.inner_text() and page.locator("#gtip .ttr").count() == 1
    assert [n.bounding_box()["height"] for n in page.locator(".node").all()] == h0, "the cards must not grow"
    page.mouse.move(5, 5); tip.wait_for(state="hidden")
    btns.nth(7).hover(); assert "Starts a pull now" in tip.inner_text() and "Every click starts a new pull" in tip.inner_text() and "under 2 minutes" not in tip.inner_text()


def test_info_boxes_use_the_hover_card_colours_and_stand_apart_from_the_page(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click('[data-tab="how"]'); pg.locator(".hw [data-tip]").nth(0).hover()
    bg = pg.evaluate("getComputedStyle(document.querySelector('#gtip')).backgroundColor"); page_bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    hover = pg.evaluate("(() => { const e = document.createElement('div'); e.className = 'tip'; document.body.appendChild(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; })()")
    assert bg == hover and bg != page_bg, (bg, hover, page_bg)      # the info boxes wear the colours of the graph hover card, which stands apart from the page


def test_tooltip_also_opens_from_the_keyboard(page):
    open_how(page); page.locator(".hw [data-tip]").nth(0).focus(); assert page.locator("#gtip").is_visible()
    page.keyboard.press("Escape"); assert not page.locator("#gtip").is_visible()


def test_sections_are_collapsed_and_rows_have_room(page):
    open_how(page); assert page.locator(".acc details[open]").count() == 0
    flow = page.locator(".flow").first.bounding_box(); st = page.locator("#hwstart h3").bounding_box()
    assert st["y"] - (flow["y"] + flow["height"]) >= 32
    chips = page.locator("#hwstart .sc").bounding_box(); nxt = page.locator(".acc details").first.bounding_box(); assert nxt["y"] - (chips["y"] + chips["height"]) >= 24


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


def test_intro_is_three_short_cards_and_the_page_is_short(page):
    open_how(page); g = page.locator(".glance > div"); assert g.count() == 3 and "Two timers" in g.nth(0).inner_text() and "GitHub Actions and cron-job.org, every day at 10:50 AM and 6:50 PM IST" in g.nth(0).inner_text()
    assert "Refresh button" in g.nth(1).inner_text() and "Hosted on Vercel" in g.nth(2).inner_text()
    t = page.locator(".hw").inner_text(); assert "Jira to this dashboard, with no one needed." in t and len(t) < 2000, len(t)      # the rules section (18 Dec 2026) adds four short cards
    assert page.locator(".gk, .gloss").count() == 0, "no extra bullet list or glossary"


def test_cron_and_vercel_facts_sit_under_the_info_buttons(page):
    open_how(page); page.locator(".hw [data-tip]").nth(5).hover(); t = page.locator("#gtip").inner_text()
    assert "Retries 30 and 60 minutes later" in t and "10:50 AM and 6:50 PM IST" in t
    page.locator(".hw [data-tip]").nth(6).hover(); c3 = page.locator("#gtip").inner_text()
    assert "10:50 AM and 6:50 PM IST" in c3 and "A second timer outside GitHub" in c3 and "If one timer pulled, the other is skipped" in c3
    page.locator(".hw [data-tip]").nth(3).hover(); tip = page.locator("#gtip").inner_text()
    assert "Hosts this page." in tip and "Team link" in tip and page.locator("#gtip .ttr").count() == 1


def test_it_explains_where_retrospective_files_and_leave_are_kept(page):
    open_how(page)
    r = page.locator("#hwfiles"); t = r.inner_text(); assert "where retrospective files are kept" in t.lower()
    for w in ["Dashboard", "Vercel function", "Vercel Blob", "Private store in Mumbai", "Everyone sees the same list"]: assert w in t, w
    assert r.locator(".arr svg").count() == 6 and all(a.locator("path").count() == 2 for a in r.locator(".arr svg").all()), "arrows have shafts and heads"
    l = page.locator("#hwleave").inner_text(); assert "how leave is saved" in l.lower() and "GitHub Actions" in l and "Vercel function" in l
    page.click("summary:has-text('Accounts and renewal')"); acc = page.locator(".hw").inner_text(); assert "Vercel Blob store" in acc and "Blob token" in acc
    page.click("summary:has-text('Refresh limits')"); assert "5 MB each, 60 adds and deletes a day" in page.locator(".hw").inner_text()
    for tip in ("r1", "r2", "r3", "r4", "g1", "g2", "g3", "g4", "l1", "l2", "l3", "l4"):
        b = page.locator(f'.hw [data-tip="@{tip}"]'); assert b.count() == 1; b.hover(); page.wait_for_timeout(150); assert len(page.evaluate("document.querySelector('.tt.ttc').innerText")) > 25, tip
    assert not INVENTED.search(page.locator(".hw").inner_text())


def test_it_explains_where_the_data_lives_and_how_fast_a_pull_is(page):
    """24 Dec 2026: the data is in the private Vercel Blob store first, the GitHub repository keeps the history, the GitHub Pages copy is the backup; timings carry a worked example."""
    open_how(page); t = page.locator("#hwdata").inner_text()
    assert "where the data lives" in t.lower()
    for w in ["Vercel Blob", "Private store named retrospectives", "GitHub repository", "History and backup, one commit per pull", "GitHub Pages copy", "Refresh button pull", "20 to 30 s", "10:50 AM pull", "Reads every sprint again"]: assert w in t, w
    page.locator('.hw [data-tip="@dquick"]').hover(); tip = page.locator("#gtip").inner_text()
    assert "(15 s) + (7 s) + (2 s) = 24 s" in tip and "only the sprints that changed" in tip
    page.locator('.hw [data-tip="@n3"]').hover(); assert "No site build is needed" in page.locator("#gtip").inner_text()
    page.locator('.hw [data-tip="@l3"]').hover(); assert "Blob store" in page.locator("#gtip").inner_text()
    page.click("summary:has-text('Accounts and renewal')"); acc = page.locator(".hw").inner_text()
    assert "Keeps the dashboard data, the leave file and the retrospective PDFs" in acc and "GitHub secret" in acc and "Vercel setting" in acc
    assert "—" not in page.locator(".hw").inner_text(), "no em dashes"
