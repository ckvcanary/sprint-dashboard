"""27 Dec guard: a template.html that silently loses work must fail the gate.
 1. It may not shrink by more than 3 percent between commits (HEAD against HEAD~1, and the working copy against HEAD).
 2. Every marker of work we must never lose has to be present.
 3. Within the final stylesheet block (the last authoritative section) one selector may not be given two different font-size or
    font-weight values at the same media level (the later one silently wins and hides a regression)."""
import os, re, subprocess
import pytest

pytestmark = pytest.mark.guard
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMPLATE = os.path.join(ROOT, "template.html")
MAX_SHRINK = 0.03
REQUIRED = ["light-theme column headings", "phoneChartText", "smoothBar", "fnleg", "Backlog layout (26 Dec", "pct1", "openBk",
            "SC_TYPES", "pllegend", "tlgrid", "capGap", "DRC", "fbr", "fninfo", "drEdge", "lbxl"]


def git(*a):
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def size(text): return len(text.encode("utf-8"))


def test_template_does_not_shrink_more_than_3_percent():
    now = open(TEMPLATE, encoding="utf-8").read()
    pairs = [("HEAD", git("show", "HEAD:template.html")), ("HEAD~1", git("show", "HEAD~1:template.html"))]
    pairs = [(n, t) for n, t in pairs if t]
    if not pairs: pytest.skip("no git history")
    head = pairs[0][1]
    assert size(now) >= size(head) * (1 - MAX_SHRINK), f"template.html shrank from {size(head)} to {size(now)} bytes against HEAD"
    if len(pairs) == 2:
        assert size(head) >= size(pairs[1][1]) * (1 - MAX_SHRINK), f"HEAD is more than 3 percent smaller than HEAD~1 ({size(pairs[1][1])} to {size(head)})"


def test_template_keeps_every_required_marker():
    t = open(TEMPLATE, encoding="utf-8").read()
    missing = [m for m in REQUIRED if m not in t]
    assert not missing, f"markers lost from template.html: {missing}"


def _final_block(css):
    """The last stylesheet section: everything after the last 'authoritative' banner comment, else the last 12 percent."""
    marks = [m.start() for m in re.finditer(r"/\*[^*]*(authoritative|final block)[^*]*\*/", css, re.I)]
    return css[marks[-1]:] if marks else css[int(len(css) * 0.88):]


def conflicts(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    seen, bad, depth_media = {}, [], None
    for m in re.finditer(r"(@media[^{]*)\{|([^{}@]+)\{([^{}]*)\}|\}", css):
        if m.group(1): depth_media = m.group(1).strip(); continue
        if m.group(2) is None: depth_media = None; continue
        for sel in (s.strip() for s in m.group(2).split(",")):
            for prop in ("font-size", "font-weight"):
                d = re.search(r"(?:^|;)\s*" + prop + r"\s*:\s*([^;!]+)", m.group(3))
                if not d: continue
                key = (depth_media, sel, prop); v = d.group(1).strip()
                if key in seen and seen[key] != v: bad.append((depth_media, sel, prop, seen[key], v))
                seen[key] = v
    return bad


def test_conflict_finder_works_on_a_planted_defect():
    assert conflicts(".a{font-size:12px}.a{font-size:14px}") and not conflicts(".a{font-size:12px}.b{font-size:14px}")
    assert not conflicts("@media (max-width:1px){.a{font-size:12px}}.a{font-size:14px}")


def test_final_css_block_has_no_conflicting_font_declarations():
    t = open(TEMPLATE, encoding="utf-8").read()
    css = t[t.index("<style>"): t.index("</style>")]
    bad = conflicts(_final_block(css))
    assert not bad, f"{len(bad)} selectors in the final stylesheet block get two different font-size or font-weight values: {bad[:6]}"
