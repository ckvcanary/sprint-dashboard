"""27 Dec 2026: the Backlog ticket number and Details open the ticket panel (also for a story that is not on the Scrum map), the panel tiles form an even grid, and tasks that left a sprint while their story stayed get their own list."""
import pathlib, shutil, sys, tempfile
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mockserver
from conftest import ROOT

pytestmark = pytest.mark.guard
HTML = (ROOT / "index.html").read_text()


@pytest.fixture(scope="module")
def pg(browser):
    s = pathlib.Path(tempfile.mkdtemp()); pr = pathlib.Path(tempfile.mkdtemp()) / "data"; shutil.copytree(ROOT / "data", pr)
    (s / "index.html").write_text(HTML); m = mockserver.Mock(s, pr); m.reset()
    c = browser.new_context(viewport={"width": 1440, "height": 900})
    c.add_init_script("localStorage.setItem('sd_auth','fa9304349b9d')")
    p = c.new_page(); p.set_default_timeout(12000)
    p.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, body="", content_type="text/css")); p.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    p.goto(m.url + "/index.html"); p.wait_for_function("D.stories.length > 0")
    yield p
    c.close(); m.srv.shutdown()


FAKE = """BK = {asOf:'x', from:20, sprints:{'26':'active'}, items:[{k:'PROD-9001',t:'Backlog only story',ty:'Story',ep:null,epT:'',a:'Nikita Shah',sp:3,s:'Backlog',cr:'2026-12-01',lab:[],left:26,leftOn:'2026-12-21',now:[],
 tasks:[{k:'PROD-9002',t:'Open task one',a:'Nikita Shah',s:'Backlog',h:4,l:1,r:3}],nt:1,eo:4,lg:1,rem:3}],
 outTasks:[{k:'PROD-9003',t:'Loose task',a:'Sumit Patil',s:'Backlog',parent:'PROD-1',parentT:'Some story',left:26,leftOn:'2026-12-22',h:2,l:0,r:2}]}; renderBacklog();"""


def test_number_and_details_open_the_panel_for_a_story_outside_the_scrum_map(pg):
    pg.click('[data-tab="backlog"]'); pg.evaluate(FAKE); pg.wait_for_timeout(300)
    pg.locator('button.bkid[data-bki="PROD-9001"]').click(); pg.wait_for_selector(".drawer.on")
    t = pg.inner_text(".drawer.on"); assert "Backlog only story" in t and "PROD-9002" in t
    pg.click(".drawer.on [data-close]"); pg.wait_for_timeout(300)
    pg.locator('tr[data-bkr="PROD-9001"] button.bkopen').click(); pg.wait_for_timeout(300)      # 27 Dec: the story opens with its title and the Open details button sits in its property list
    pg.locator('tr.bkmeta [data-bki="PROD-9001"]').click(); pg.wait_for_selector(".drawer.on"); assert "PROD-9001" in pg.inner_text(".drawer.on")
    pg.click(".drawer.on [data-close]")


def test_loose_sub_task_has_its_own_quiet_list_and_panel(pg):
    pg.click('[data-tab="backlog"]'); pg.evaluate(FAKE); pg.wait_for_timeout(300)
    assert "Tasks moved out of a sprint while their user story stayed" in pg.inner_text("#v-backlog") and "Loose task" in pg.inner_text("#v-backlog table.bkout")
    pg.locator('button.bkid[data-bki="PROD-9003"]').click(); pg.wait_for_selector(".drawer.on"); assert "Loose task" in pg.inner_text(".drawer.on"); pg.click(".drawer.on [data-close]")


def test_panel_tiles_are_an_even_grid_without_an_orphan(pg):
    pg.click('[data-tab="backlog"]'); pg.evaluate(FAKE); pg.wait_for_timeout(300)
    pg.locator('button.bkid[data-bki="PROD-9001"]').click(); pg.wait_for_selector(".drawer.on")
    r = pg.evaluate("""[...document.querySelectorAll('.drawer.on .facts .fact')].map(e=>{const b=e.getBoundingClientRect();return [Math.round(b.left),Math.round(b.top),Math.round(b.width)]})""")
    rows = {}
    for l, t, w in r: rows.setdefault(t, []).append((l, w))
    last = list(rows.values())[-1]
    assert all(len(v) == 2 for v in list(rows.values())[:-1]) and (len(last) == 2 or last[0][1] > 2 * 100), rows      # full rows of two; a last tile alone spans the whole row
    pg.click(".drawer.on [data-close]")


def test_epic_tiles_say_user_stories_and_story_points_with_an_info_button(pg):
    pg.evaluate("openItem('e', Object.keys(E)[0])"); pg.wait_for_selector(".drawer.on")
    labels = pg.evaluate("[...document.querySelectorAll('.drawer.on .fact span')].map(e=>e.innerText)"); j = " | ".join(labels).upper()
    assert "ALL SPRINTS" not in j and "TOTAL OF ITS USER STORIES" not in j and "USER STORIES" in j
    assert pg.evaluate("[...document.querySelectorAll('.drawer.on .fact')].filter(f=>/^user stories|^story points/i.test(f.querySelector('span').innerText.trim())).every(f=>f.querySelector('.ibtn'))")
    pg.click(".drawer.on [data-close]")
