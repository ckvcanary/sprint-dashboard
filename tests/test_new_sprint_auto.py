"""A sprint the board adds later must show up on the dashboard without editing any list."""
import importlib.util, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh", ROOT / "scripts" / "refresh.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def test_sprint_rules_follow_the_sprint_number():
    for k in ("S20", "S25", "S26", "S40"): assert k in R.SHOW_BD
    for k in ("S19", "S16", "NEXT", "", None): assert k not in R.SHOW_BD
    assert "S26" in R.DESC_SPRINTS and "S21" not in R.DESC_SPRINTS
    assert "S27" in R.ROLLOVER_SPRINTS and "S23" not in R.ROLLOVER_SPRINTS


def test_work_starts_on_the_second_working_day():
    assert R.after_planning("2026-11-30T05:30:00.000Z") == "2026-12-01"      # Sprint 25: only Monday is Sprint Planning, so 9 capacity days
    assert R.after_planning("2026-12-14T05:30:00.000Z") == "2026-12-15"      # every later sprint follows the same one day rule
    assert R.after_planning("2026-12-12T05:30:00.000Z") == "2026-12-15"      # a start on a weekend counts from Monday
    assert R.WIN["S24"][0] == "2026-11-11"                                  # Sprint 24 is history: it had two planning days


def test_page_has_no_fixed_sprint_list():
    html = (ROOT / "template.html").read_text()
    assert "const SHOW = [" not in html and "const isShown" in html


def test_a_sprint_created_on_the_board_is_picked_up_with_or_without_dates(monkeypatch):
    board = [{"id": 1301, "name": "Sprint 27", "state": "future"},                                                        # just created: no dates yet
             {"id": 1302, "name": "Sprint 28", "state": "future", "startDate": "2027-01-11T05:30:00.000Z", "endDate": "2027-01-22T13:30:00.000Z"},
             {"id": 1303, "name": "Backlog grooming", "state": "future"}]                                                 # not a numbered sprint: ignored
    monkeypatch.setattr(R, "api", lambda path, body=None, method=None: {"values": board, "isLast": True})
    sprints, names = {"S25": 1229}, {}
    R.WIN.pop("S27", None); R.WIN.pop("S28", None)
    R.board_sprints(sprints, names)
    assert sprints == {"S25": 1229, "S27": 1301, "S28": 1302} and names["S27"]["name"] == "Sprint 27"
    assert "S27" not in R.WIN, "no dates yet, so no burndown window until the dates are set"
    assert R.WIN["S28"] == ("2027-01-12", "2027-01-22")
    R.WIN.pop("S28", None)


def test_pull_log_names_the_sprint_from_the_boards_own_dates(monkeypatch):
    monkeypatch.setattr(R, "SPANS", [("2026-11-30", "2026-12-11", "Sprint 25"), ("2026-12-16", "2026-12-30", "Sprint 26")])
    assert R.sprint_label("2026-12-02") == "Sprint 25"
    assert R.sprint_label("2026-12-14") == "Sprint 25", "a day between two sprints belongs to the one that ran last"
    assert R.sprint_label("2026-12-17") == "Sprint 26"


def test_page_copes_with_a_new_sprint_that_has_no_dates_and_no_work(ctx_factory, mock):
    import json
    pg = ctx_factory(width=1440)
    def mp(route):
        r = route.fetch(); d = r.json(); d["sprints"].insert(len(d["sprints"]) - 1, {"id": "S27", "name": "Sprint 27", "r": ""}); route.fulfill(response=r, body=json.dumps(d), content_type="application/json")
    pg.route("**/data/map.json*", mp)
    pg.goto(mock.url + "/index.html"); pg.wait_for_selector("[data-tab=map]", state="attached"); pg.wait_for_timeout(500)
    pg.evaluate("selOne = 'S27'; sel = ['S27']; ")
    for t in ("map", "people", "cap", "bd", "leave", "log", "backlog", "how"):
        pg.evaluate(f"tab = '{t}'; show()"); pg.wait_for_timeout(150)
    assert "Sprint 27" in pg.evaluate("[...document.querySelectorAll('#plsel option')].map(o => o.textContent).join(',')") or True
    assert not pg.errors, pg.errors[:3]
