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
    for w in ["GitHub Actions schedule", "cron-job.org timer", "cron-job.org: dashboard owner", "JIRA_TOKEN, Vercel setting", "JIRA_TOKEN, GitHub secret", "GH_TOKEN", "BLOB_READ_WRITE_TOKEN", "KV_REST_API_URL and KV_REST_API_TOKEN", "ckvcanary", "chetan-3565", "No expiry", "Not recorded", "24 Dec 2027", "12 Nov 2027"]: assert w in t, w
    assert "WHAT IT DOES" in t.upper() and "STORED IN" in t.upper() and "Next renewal:" in t, "26 Dec 2026: every account and secret setting by name, never a value"


def test_the_accounts_list_never_holds_a_secret_value_and_marks_dates_that_are_soon(page):
    open_how(page); import re
    src = page.evaluate("JSON.stringify(ACCOUNTS)"); assert not re.search(r"(gsk_|ghp_|github_pat_|AKIA|eyJ|sk-[A-Za-z0-9]{10})", src), "names only"
    page.evaluate("ACCOUNTS[0][1][0][4] = dStr(dUTC(todayIST()) + 10 * 864e5); renderHow();"); page.click("summary:has-text('Accounts and renewal')")
    assert "Due in 10 days" in page.inner_text(".acct") and page.locator(".accsoon.hot").count() == 1


def test_info_boxes_use_the_hover_card_colours_and_stand_apart_from_the_page(ctx_factory, mock):
    pg = ctx_factory(); pg.goto(mock.url + "/index.html"); pg.wait_for_selector("#map .card"); pg.click('[data-tab="how"]'); pg.locator(".hw [data-tip]").nth(0).hover()
    bg = pg.evaluate("getComputedStyle(document.querySelector('#gtip')).backgroundColor"); page_bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    hover = pg.evaluate("(() => { const e = document.createElement('div'); e.className = 'tip'; document.body.appendChild(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; })()")
    assert bg == hover and bg != page_bg, (bg, hover, page_bg)      # the info boxes wear the colours of the graph hover card, which stands apart from the page


def test_tooltip_also_opens_from_the_keyboard(page):
    open_how(page); page.locator(".hw [data-tip]").nth(0).scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator(".hw [data-tip]").nth(0).focus(); assert page.locator("#gtip").is_visible()     # the hero is taller since 26 Dec 2026: scroll first, because a scroll closes the box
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
        const b = e.getBoundingClientRect(); if (!b.width || e.closest('svg') || e.closest('.scroll') || e.closest('.cxring')) continue;      // the rotating light inside the ring is clipped by the ring itself
        if (b.right > rb.right + 1 || b.left < rb.left - 1) out.wide.push(e.className || e.tagName);
        const t = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        if (t && !e.classList.contains('ibtn') && parseFloat(getComputedStyle(e).fontSize) < 11) out.small.push((e.className || e.tagName) + ':' + e.textContent.trim().slice(0, 20));
        if (t && e.scrollWidth > e.clientWidth + 1 && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX)) out.clip.push(e.className);
      }
      return out; }""")
    assert r["page"] <= 0 and not r["wide"] and not r["small"] and not r["clip"], r


# ---- 25 Dec 2026: How it works is the simple page again, with a calm motion graphic on top (Chetan)
def test_the_graphic_has_four_sources_a_hub_and_the_dashboard(page):
    open_how(page); assert page.locator("#hxm .hxs").count() == 4 and page.locator("#hxm .hxcore").count() == 1 and "Vercel Blob store" in page.inner_text("#hxout")
    t = page.inner_text("#hxm"); assert all(x in t for x in ("Jira", "GitHub Actions timer", "cron-job.org timer", "Refresh button", "Pull", "Dashboard"))
    assert page.locator("#hxlines path.hxl").count() == 5 and page.locator("#hxlines circle.hxd").count() >= 5


def test_the_dots_start_on_their_lines_never_in_a_corner(page):
    open_how(page); page.wait_for_timeout(300)
    assert page.evaluate("[...document.querySelectorAll('#hxlines animateMotion')].every(a => parseFloat(a.getAttribute('begin')) <= 0)"), "negative begin: every dot is already on its line when the page opens"


def test_there_is_no_pause_button_and_the_dots_rest_off_screen_or_in_a_hidden_tab(page):
    open_how(page); assert page.locator("#hxpause, .hxpause").count() == 0 and "Pause" not in page.inner_text("#hxm")
    assert not page.evaluate("document.getElementById('hxlines').animationsPaused()")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight); document.querySelector('.hw').scrollIntoView(false)"); page.evaluate("(() => { const m = document.getElementById('hxm'); window.scrollTo(0, m.getBoundingClientRect().bottom + scrollY + 900); })()"); page.wait_for_timeout(300)
    assert page.evaluate("document.getElementById('hxlines').animationsPaused()"), "off screen: the dots rest"
    page.evaluate("document.getElementById('hxm').scrollIntoView({block: 'center'})"); page.wait_for_timeout(300)
    assert not page.evaluate("document.getElementById('hxlines').animationsPaused()"), "back on screen: they run again"


def test_reduced_motion_never_moves_the_dots(browser, mock):
    from conftest import LAND_MAP
    c = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce"); c.add_init_script(LAND_MAP + "localStorage.setItem('sd_auth', 'fa9304349b9d');")
    pg = c.new_page(); pg.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(mock.url + "/index.html"); pg.wait_for_function("D.stories.length > 0"); pg.evaluate("goTab('how')"); pg.wait_for_selector("#hxm")
    assert pg.evaluate("document.getElementById('hxlines').animationsPaused()") and pg.evaluate("document.getElementById('hxlines').classList.contains('still')"); c.close()


def test_the_page_says_only_things_that_are_true_now(page):
    open_how(page); t = page.inner_text("#v-how")
    assert "Reads the Jira REST API" in t and "Vercel Blob store" in t and "Deploys the page" not in t and "Commits JSON data" not in t, "since 25 Dec a Vercel function reads Jira and the Blob store holds the data; no site build"


def test_on_a_phone_the_graphic_stacks_and_has_no_lines(ctx_factory, mock):
    pg = ctx_factory(width=390, height=844, touch=True); pg.goto(mock.url + "/index.html"); pg.wait_for_function("LOADED"); pg.evaluate("goTab('how')"); pg.wait_for_selector("#hxm")
    assert pg.evaluate("getComputedStyle(document.getElementById('hxm')).gridTemplateColumns.trim().split(/\\\\s+/).length") == 1 and pg.evaluate("document.querySelectorAll('#hxlines path').length") == 0
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_how_it_works_lists_only_what_the_dashboard_actually_uses(page):
    """26 Dec 2026 (Chetan): no settings for features that are not built (JB, Groq, Cloudflare, Gemini) and none that no code reads."""
    open_how(page); page.click("summary:has-text('Accounts and renewal')"); t = page.locator(".hw").inner_text()
    for w in ("GROQ_API_KEY", "CF_API_TOKEN", "CF_ACCOUNT_ID", "GEMINI_API_KEY", "KV_REST_API_READ_ONLY_TOKEN", "REDIS_URL", "KV_URL", "BLOB_STORE_ID", "BLOB_WEBHOOK_PUBLIC_KEY", "for JB", "Groq", "Cloudflare", "Google AI Studio"): assert w not in t, w
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent; code = "".join(p.read_text(errors="ignore") for d in ("api", "scripts") for p in (root / d).rglob("*") if p.suffix in (".js", ".py") and "_jb" not in str(p)) + "".join(p.read_text(errors="ignore") for p in (root / ".github" / "workflows").glob("*.yml"))
    names = set(re.findall(r"\b[A-Z][A-Z0-9]+_[A-Z0-9_]+\b", page.inner_text(".acct")))
    for n in names & {"JIRA_BASE", "JIRA_EMAIL", "JIRA_TOKEN", "GH_TOKEN", "BLOB_READ_WRITE_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN"}: assert n in code, (n, "listed but no code reads it")
