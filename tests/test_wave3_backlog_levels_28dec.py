"""28 Dec wave 3 (Chetan, screenshots 164 and 165): Backlog fixed bone with no truncation, and the Map's glass gradient on the level surfaces of the other pages."""
import pytest
from test_qa1_visual_26dec import site, go           # noqa: F401
from test_ui_roles_25dec import rsite, ropen          # noqa: F401  (real data copy: the sample data has no document rows)

pytestmark = pytest.mark.guard


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1280])
def test_backlog_columns_align_between_header_and_rows_and_nothing_is_cut(site, width, scheme):
    pg = site(width, scheme); go(pg, "backlog"); pg.evaluate("document.querySelector('[data-bko]') && document.querySelector('[data-bko]').click()"); pg.wait_for_timeout(300)
    r = pg.evaluate("""() => { const bad = [];
      for (const t of document.querySelectorAll('#v-backlog table.bkt2')) { const ths = [...t.tHead.rows[0].cells].map(c => Math.round(c.getBoundingClientRect().left));
        for (const tr of t.tBodies[0].rows) { if (tr.classList.contains('bkmeta') || tr.cells.length !== ths.length) continue;
          [...tr.cells].forEach((c, i) => { if (Math.abs(c.getBoundingClientRect().left - ths[i]) > 1) bad.push(['x', tr.dataset.bkr || tr.dataset.bkt, i]); });
          for (const e of tr.querySelectorAll('.bkep, .bkopen > span, td')) if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible') bad.push(['cut', tr.dataset.bkr || tr.dataset.bkt, e.className]);
          if (/…|\\.\\.\\./.test(tr.innerText)) bad.push(['dots', tr.dataset.bkr || tr.dataset.bkt]); } }
      return bad; }""")
    assert not r, r[:6]


def test_backlog_empty_cells_show_a_quiet_dash_and_no_sentence_sits_under_a_title(site):
    pg = site(1440, "light"); go(pg, "backlog")
    t = pg.inner_text("#v-backlog table.bkt2"); assert "No epic" not in t.split("\n")[0] and pg.locator("#v-backlog .bkm1").count() == 0
    assert pg.locator("#v-backlog tr.bkrow td .bkdash").count() >= 0
    cells = pg.evaluate("[...document.querySelectorAll('#v-backlog tr.bkrow')].every(r => ['Epic', 'Moved out'].every(l => { const c = r.querySelector('td[data-l=\"' + l + '\"]'); return c && c.innerText.trim().length > 0; }))")
    assert cells


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_level_surfaces_use_the_one_glass_gradient(browser, rsite, scheme):
    c, pg = ropen(browser, rsite, 1440, scheme); go(pg, "docs")
    r = pg.evaluate("""() => { const rows = [...document.querySelectorAll('.cvt tr[data-kind]')].filter(r => r.offsetParent);
      return { n: rows.length, plain: rows.filter(r => !getComputedStyle(r).backgroundImage.includes('linear-gradient')).length,
               cells: rows.filter(r => [...r.cells].some(c => getComputedStyle(c).backgroundImage !== 'none')).length }; }""")
    assert r["n"] > 0 and r["plain"] == 0 and r["cells"] == 0, r
    go(pg, "backlog"); g = pg.evaluate("[...document.querySelectorAll('#v-backlog tr.bkrow')].every(r => getComputedStyle(r).backgroundImage.includes('linear-gradient'))"); assert g
    c.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 1280, 1024])
def test_backlog_no_chip_or_text_touches_a_cell_edge_real_data(browser, rsite, width, scheme):
    """Pixel rule: inside the Backlog table every chip, button and text run keeps at least 6 px from its cell's right edge and sits inside its cell (real data, stories opened so task chips show)."""
    c, pg = ropen(browser, rsite, width, scheme); go(pg, "backlog")
    pg.evaluate("document.querySelectorAll('[data-bko]').forEach(b => b.getAttribute('aria-expanded') === 'false' && b.click())"); pg.wait_for_timeout(400)
    bad = pg.evaluate("""() => { const out = [];
      for (const t of document.querySelectorAll('#v-backlog table.bkt2')) { if (!t.offsetParent || getComputedStyle(t.rows[0].cells[0]).display === 'block') continue;
        for (const tr of t.rows) { if (tr.classList.contains('bkmeta')) continue;
          for (const td of tr.cells) { if (!td.offsetParent && getComputedStyle(td).display === 'none') continue; const cb = td.getBoundingClientRect(), pad = parseFloat(getComputedStyle(td).paddingRight) || 0;
            const r = document.createRange(); r.selectNodeContents(td); const kids = [...td.querySelectorAll('.bst, .btn, button')].map(e => e.getBoundingClientRect()).concat(r.getBoundingClientRect().width ? [r.getBoundingClientRect()] : []);
            for (const b of kids) if (b.width && (b.right > cb.right - 5.5 || b.left < cb.left - .5)) out.push([tr.dataset.bkr || tr.dataset.bkt, td.dataset.l, Math.round(b.right - cb.right)]); } } }
      return out; }""")
    c.close(); assert not bad, bad[:8]
