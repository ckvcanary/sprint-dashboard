"""26 Dec 2026 night, fixer B: Technical documents STATUS and WHERE, card (i) instead of sub-labels, Type (i) from real values,
Time logging Overall / Per person, Capacity working at 13 px, funnel without an instruction sentence."""
import re
import pytest
from test_coverage_views import cov, go, rows, tiles   # noqa: F401  (fixtures and helpers)

pytestmark = pytest.mark.guard


def tip_rows(pg, key):
    return pg.evaluate("k => { const t = TT[k]; return [t.h, (t.rows || []).map(r => r[1])]; }", key)


def test_documents_has_a_status_column_and_two_new_info_buttons(cov):
    go(cov, "docs")
    heads = cov.evaluate("[...document.querySelectorAll('#v-docs thead th')].map(t => [t.textContent.replace(/i$/, '').trim(), !!t.querySelector('.ibtn')])")
    names = [h[0] for h in heads[:7]]; assert names == ["Ticket", "Title", "Owner", "Status", "Document", "Where", "Open"], names
    assert dict(heads)["Status"] and dict(heads)["Where"] and dict(heads)["Document"]
    r = {x[0]: x for x in rows(cov, "User stories")}; assert r["PROD-8101"][3] == "Backlog"
    assert cov.locator("#v-docs tbody tr >> nth=0 >> .bst").count() == 1
    h, vals = tip_rows(cov, "covwhere"); assert h == "Where" and {"Attached file", "In the description", "In a comment", "Linked in Jira", "Inside a sub-task"} <= set(vals)


@pytest.mark.parametrize("tab", ["docs", "pts", "tlog"])
def test_card_sub_labels_became_info_buttons(cov, tab):
    go(cov, tab)
    assert cov.locator("#covtiles .cvtile small").count() == 0
    n_i = cov.locator("#covtiles .cvtile .fl .ibtn").count(); n_t = cov.locator("#covtiles .cvtile").count()
    assert n_i == n_t      # every card has its (i)
    before = cov.evaluate("[...document.querySelectorAll('#covtiles .cvtile b')].map(b => b.textContent)")
    cov.locator("#covtiles .cvtile .fl .ibtn").first.click(); cov.wait_for_timeout(150)
    assert cov.evaluate("[...document.querySelectorAll('#covtiles .cvtile b')].map(b => b.textContent)") == before      # an (i) press does not filter the list
    assert cov.locator("#covtiles .cvtile.on").count() == 0
    for k in ("cvtattn", "cvtest", "cvtlog", "cvtnone", "cvtenone", "cvtus", "cvtpj", "cvtph", "cvdown", "cvdmiss"): assert k in cov.evaluate("Object.keys(TT)")


def test_type_info_lists_exactly_the_values_the_column_can_show(cov):
    cov.evaluate("() => { tab = 'map'; }")
    sc = cov.evaluate("typeRows('scrum').map(r => r[1])"); assert sc == ["Epic", "User story", "Task", "User story, no tasks"]
    cell_values = cov.evaluate("Object.values(SC_TYPES)"); assert set(cell_values) == set(sc)      # the cell text and the (i) come from one list
    day = cov.evaluate("(() => { const keep = BDV; BDV = { tasks: [{ ty: 'Bug sub-task' }, { ty: 'Story sub-task' }, {}] }; const v = typeRows('day').map(r => r[1]); BDV = keep; return v; })()")
    assert day == ["Epic", "User story", "Bug sub-task", "Story sub-task", "Sub-task"], day
    assert tip_rows(cov, "type")[0] == "Type" and tip_rows(cov, "sctype")[0] == "Type"


def test_time_logging_overall_and_per_person_follow_the_person_filter(cov):
    go(cov, "tlog")
    assert cov.locator("#tlsw [data-tlv=overall]").get_attribute("aria-selected") == "true" and cov.locator("#tlpick").count() == 0
    total_all = tiles(cov)[0][1]
    cov.click("#tlsw [data-tlv=person]"); cov.wait_for_selector("#tlpick")
    who = cov.input_value("#tlpick"); assert who != "Everyone" and cov.input_value("#cvwho") == who      # the Filter's Person follows the switch
    assert cov.locator("#tlsw [data-tlv=person]").get_attribute("aria-selected") == "true"
    names = cov.evaluate("[...document.querySelectorAll('#v-tlog .dgrid2 tbody tr, #tlg tbody tr')].map(r => r.firstElementChild.textContent.trim())")
    assert all(who in n for n in names), names      # the grid lists only this person (empty when the mock sprint has no logs)
    other = [o for o in cov.evaluate("[...document.querySelectorAll('#tlpick option')].map(o => o.value)") if o != who]
    if other:
        cov.select_option("#tlpick", other[0]); assert cov.input_value("#cvwho") == other[0]
    cov.click("#cvfb"); cov.select_option("#cvwho", "Everyone")      # the Filter drives the switch the other way round
    assert cov.locator("#tlsw [data-tlv=overall]").get_attribute("aria-selected") == "true" and cov.locator("#tlpick").count() == 0
    assert tiles(cov)[0][1] == total_all


def test_capacity_working_is_13_px_and_closed_by_default(cov):
    sizes = cov.evaluate("""() => { const d = document.createElement('div'); d.className = 'mwork'; d.innerHTML = '<div class="mdb"><div class="mdbody"><p class="mdr">x</p><span class="mdc"><i>u</i>a</span><span class="mdo"><i>u</i></span></div></div><p class="mwnote">n</p>'; document.body.appendChild(d);
      const f = s => parseFloat(getComputedStyle(d.querySelector(s)).fontSize); const o = [f('.mdr'), f('.mdc'), f('.mdc i'), f('.mdo i'), f('.mwnote')]; d.remove(); return o; }""")
    assert all(s >= 13 for s in sizes), sizes
    assert "open" not in re.findall(r'<details class="mwork"[^>]*>', cov.evaluate("mdWrap('k', '<div></div>', '', '')"))[0]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_funnel_has_no_instruction_sentence_and_discs_react_to_hover(ctx_factory, mock, scheme):
    from test_alignment import open_all
    pg = open_all(ctx_factory, mock, 1440, scheme); pg.evaluate("document.querySelector('.tab[data-tab=bd]').click()"); pg.wait_for_selector("#sfun", timeout=8000)
    assert "Hover or tap" not in pg.inner_text("#sfun") and pg.locator("#sfun .fnh").count() == 0
    a = pg.evaluate("getComputedStyle(document.querySelector('#sfun .fd0 .ft')).strokeWidth")
    pg.locator("#sfun .fd0").hover(); pg.wait_for_timeout(200)
    b = pg.evaluate("getComputedStyle(document.querySelector('#sfun .fd0 .ft')).strokeWidth"); assert a != b
