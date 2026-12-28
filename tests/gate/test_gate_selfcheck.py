"""The gate tests itself: every rule audit must go GREEN on a correct synthetic page and RED when its seeded defect is planted,
and an audit that examines zero elements counts as failed (vacuity guard). No application page is used here."""
import pytest
import audits as A

pytestmark = pytest.mark.guard
PHONE_ONLY = {a["id"] for a in A.AUDITS if a.get("phone_only")}


@pytest.mark.parametrize("aid", sorted(A.SYNTH))
def test_audit_is_green_on_a_correct_page_and_red_on_its_seeded_defect(browser, aid):
    n, bad = A.synth_run(browser, aid, "good"); assert n >= 1 and not bad, (aid, "should be green on a correct page", n, bad)
    n2, bad2 = A.synth_run(browser, aid, "bad"); assert n2 >= 1 and bad2, (aid, "stayed green on a planted defect: the audit cannot fail", n2)


def test_every_audit_has_a_seeded_defect_page():
    assert {a["id"] for a in A.AUDITS} == set(A.SYNTH), set(a["id"] for a in A.AUDITS) ^ set(A.SYNTH)


def test_an_audit_that_examined_nothing_fails_the_vacuity_guard():
    assert A.vacuous({}) and len(A.vacuous({})) == len([a for a in A.AUDITS if a["min_total"] > 0])   # 28 Dec: an audit with min_total 0 (copy_dangling_key: no page prose carries a ticket key now) opts out of the vacuity guard on purpose
    enough = {a["id"]: a["min_total"] for a in A.AUDITS}; assert A.vacuous(enough) == []
    short = dict(enough); short["role_height"] = 0; assert A.vacuous(short) == [f"role_height: examined 0 elements, needs at least {A.BY_ID['role_height']['min_total']}"]


def test_the_old_view_selector_mistake_is_caught(browser):
    """25 Dec: an audit used `.view`, which no element has, and passed on zero elements. A selector that matches nothing must give n == 0."""
    c = browser.new_context(); pg = c.new_page(); pg.set_content("<section id='v-x'><div class=mp>a</div></section>")
    n = pg.evaluate("() => document.querySelectorAll('.view .mp').length"); c.close(); assert n == 0 and A.vacuous({"role_height": n})
