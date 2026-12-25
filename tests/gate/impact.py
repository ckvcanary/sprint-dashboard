"""Maps what changed (git diff of the dashboard repo, or file hashes when git cannot say) to pages, test files and a tier.
    python3 tests/gate/impact.py [--explain]     prints {tier, pages, tests, reasons}; unsure always means FULL."""
import fnmatch, hashlib, json, pathlib, re, subprocess, sys
import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CFG = yaml.safe_load((HERE / "impact.yml").read_text())
ALL_PAGES = list(yaml.safe_load((HERE / "app.yml").read_text())["pages"])
STAMP = HERE / "baseline" / "last_green_files.json"        # file hashes at the last green gate: the fallback when git has no committed base


def git(*a):
    try:
        p = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=30)
        return p.stdout if p.returncode == 0 else None
    except Exception: return None


def changed_files():
    """[(path, hunks_text)] from git diff against HEAD plus untracked files; None when git cannot tell (then the caller goes full)"""
    names = git("diff", "--name-only", "HEAD")
    if names is None: return None
    files = {n for n in names.splitlines() if n}
    files |= {n for n in (git("ls-files", "--others", "--exclude-standard") or "").splitlines() if n}
    return sorted(files)


def hunks(path):
    return git("diff", "-U0", "HEAD", "--", path) or ""


def hash_files():
    out = {}
    for pat in ("template.html", "scripts/*.py", "api/*", "vercel.json", "data/*.json", "tests/conftest.py", "tests/mathmodel.py", "tests/fixture.py"):
        for f in sorted(ROOT.glob(pat)):
            if f.is_file(): out[str(f.relative_to(ROOT))] = hashlib.sha1(f.read_bytes()).hexdigest()
    return out


def stamp_green():
    STAMP.parent.mkdir(exist_ok=True); STAMP.write_text(json.dumps(hash_files(), indent=0, sort_keys=True))


def changed_since_green():
    if not STAMP.exists(): return None
    old = json.loads(STAMP.read_text()); new = hash_files()
    return sorted({k for k in set(old) | set(new) if old.get(k) != new.get(k)})


def rule_for(path):
    for r in CFG["files"]:
        if fnmatch.fnmatch(path, r["glob"]): return r
    return {"pages": "ALL", "shared": True}


def template_pages(path):
    """pages a template.html change touches; None = a hunk named no page, so it is shared"""
    txt = hunks(path); found = set()
    if not txt: return None
    for page, hints in CFG["template_hints"].items():
        if any(h in txt for h in hints): found.add(page)
    if not found: return None
    body = "\n".join(l for l in txt.splitlines() if l[:1] in "+-" and l[:3] not in ("+++", "---"))
    if re.search(r"(:root|\[data-theme|--(?:ink|muted|line|blue|bg|card)\b|\.ibtn|#gtip|\.btn\b|@media)", body): return None      # shared CSS or shared widgets
    return found


def analyse(since_stamp=True):
    files = changed_files(); src = "git"
    if files is not None and since_stamp and STAMP.exists():
        pass                                           # git is authoritative when it works
    if files is None:
        files = changed_since_green(); src = "hash"
    if files is None: return dict(tier="full", pages=ALL_PAGES, tests=[], reasons=["cannot tell what changed (no git base and no last-green stamp): full tier"], files=[], source="none")
    pages, tests, reasons, shared = set(), set(), [], False
    if "template.html" in files and "index.html" in files: files = [f for f in files if f != "index.html"]
    for f in files:
        r = rule_for(f)
        if r.get("special") == "template":
            tp = template_pages(f) if src == "git" else None
            if tp is None: shared = True; reasons.append(f"{f}: shared CSS, shared widget or unlabelled hunk")
            else: pages |= tp; reasons.append(f"{f}: touches {sorted(tp)}")
            continue
        if r.get("special") == "built": reasons.append(f"{f}: built file, ignored unless alone"); pages |= set(ALL_PAGES) if "template.html" not in files else set(); continue
        pg = ALL_PAGES if r.get("pages") == "ALL" else r.get("pages", [])
        pages |= set(pg); tests |= set(r.get("tests", []))
        if r.get("shared"): shared = True; reasons.append(f"{f}: shared file")
        else: reasons.append(f"{f}: pages {pg if pg != ALL_PAGES else 'ALL'}")
    if not files: return dict(tier="quick", pages=[], tests=[], reasons=["no changes since the last green gate"], files=[], source=src)
    if shared: pages = set(ALL_PAGES)
    return dict(tier="full" if shared else "quick", pages=sorted(pages), tests=sorted(tests), reasons=reasons, files=files, source=src)


if __name__ == "__main__":
    r = analyse(); print(json.dumps(r, indent=1) if "--explain" in sys.argv else f"{r['tier']}: {len(r['pages'])} pages, {len(r['files'])} files changed")
