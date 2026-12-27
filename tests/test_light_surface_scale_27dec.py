"""27 Dec 2026: the light theme has a visible surface scale (page darker than cards, quiet card between, borders that read)
and every text/control pair stays accessible on those surfaces. Dark is untouched."""
import re, pathlib, pytest
pytestmark = pytest.mark.guard
S = (pathlib.Path(__file__).parent.parent / "template.html").read_text()
def block():
    i = S.index(':root[data-theme="light"]{'); return S[i:S.index('}', i)]
def tok(n): return re.search(r'--%s:(#[0-9a-fA-F]{6})' % n, block()).group(1)
def L(h):
    c = [int(h[i:i+2], 16) / 255 for i in (1, 3, 5)]; f = lambda v: v/12.92 if v <= .03928 else ((v+.055)/1.055)**2.4
    return .2126*f(c[0]) + .7152*f(c[1]) + .0722*f(c[2])
def cr(a, b): x, y = sorted((L(a), L(b)), reverse=True); return (x+.05)/(y+.05)
def test_surfaces_step_down():
    assert cr(tok('card'), tok('page')) >= 1.15
    assert cr(tok('card'), tok('soft')) >= 1.05
    assert cr(tok('card'), tok('line')) >= 1.3
    assert cr(tok('sb-bg'), tok('card')) >= 1.0 and tok('sb-bg') != tok('card')
    assert tok('hover') != tok('card') and tok('sel') != tok('hover')
def test_text_and_controls_stay_accessible():
    for s in ('page', 'soft', 'band', 'card'):
        assert cr(tok('ink'), tok(s)) >= 4.5 and cr(tok('muted'), tok(s)) >= 4.5 and cr(tok('faint'), tok(s)) >= 4.5, s
    for s in ('page', 'card', 'soft'): assert cr(tok('ctlLine'), tok(s)) >= 3.0, s
    assert cr(tok('amber'), tok('page')) >= 4.5
