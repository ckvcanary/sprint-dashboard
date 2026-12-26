#!/usr/bin/env python3
"""Report QA: judges a FINISHED retrospective PDF before it is saved (Chetan, 25 Dec 2026: "OCD precise, crystal clear reports").
Read-only. It never touches scripts/retro_pdf.py (the approved generator, git tag retro-generation-good-25dec); it only reads the PDF it produced.
  python3 scripts/retro_check.py FILE.pdf [--pull 2026-12-25T08:25:00Z] [--live] [--json OUT.json]
Exit 1 when there is any ERROR (the workflow then does not save the report). WARNINGs are listed and never block.
What it checks:
  numbers   every figure that appears on more than one page agrees (tasks closed, open and committed, user stories delivered, hours per person added up)
  stale     the pull stamp on the cover equals the footer stamp on every page (and the real pull when --pull is given); with --live every PROD ticket in the PDF still exists in Jira
  contents  each line of the contents page points at the page that really starts with that section number
  overflow  no text outside the page, none in the bottom edge, none past the right margin, no blank page, no repeated page
  wording   no undefined, NaN, None, null, [object, {{ or }} anywhere; no "1 tasks"; no number with two decimals
  verdict   the verdict word matches the rate and the 100% bar
"""
import argparse, json, pathlib, re, sys

PAGE_W, PAGE_H = 841.92, 594.96
TOL = 1.5
BAD_TOKENS = re.compile(r"(?<![\w-])(undefined|NaN|Infinity|null|None)(?![\w-])|\[object|\{\{|\}\}|&amp;|&lt;|&gt;|<[a-z]+[ >]")
PLACEHOLDER = re.compile(r"to be added|\bTBD\b|\bTODO\b|lorem ipsum|Scrum Master to|coming soon", re.I)
CUT_TEXT = re.compile(r"\S*(?:\.{3}|\u2026)")
RAW_STATUS = re.compile(r"\b[A-Z][a-z]+_[A-Z][a-z]+\b")


def pages_of(path):
    import fitz
    doc = fitz.open(str(path)); out = []
    for p in doc:
        d = p.get_text("dict"); spans = []
        for b in d["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    if s["text"].strip(): spans.append({"t": s["text"], "x0": s["bbox"][0], "y0": s["bbox"][1], "x1": s["bbox"][2], "y1": s["bbox"][3], "size": s["size"]})
        out.append({"text": p.get_text(), "spans": spans, "w": p.rect.width, "h": p.rect.height})
    return out


def flat(t): return re.sub(r"\s+", " ", t).strip()


def check_pages(pages, pull=None):
    E, W = [], []
    err = lambda i, m: E.append(f"page {i}: {m}"); warn = lambda i, m: W.append(f"page {i}: {m}")
    n = len(pages)
    if n < 4: E.append(f"only {n} pages")
    # ---- overflow and blank pages
    seen = {}
    for i, p in enumerate(pages, 1):
        if abs(p["w"] - PAGE_W) > 2 or abs(p["h"] - PAGE_H) > 2: err(i, f"page size {p['w']:.0f} x {p['h']:.0f} is not A4 landscape")
        t = flat(p["text"])
        if i > 1 and len(t) < 25: err(i, "blank page")
        if i > 2:      # 26 Dec 2026 (Chetan): a page whose body says almost nothing ("No user story is open.") is a blank page in disguise; the header and footer do not count
            body_words = sum(len(sp["t"].split()) for sp in p["spans"] if p["h"] * 0.24 < sp["y0"] < p["h"] * 0.9)
            if body_words < 8: err(i, f"almost empty page: only {body_words} words between the header and the footer")
        body_t = flat(re.sub(r"Source: Jira \(PROD\), .*$", "", p["text"].strip().rsplit("Source: Jira", 1)[0], flags=re.S)) if "Source: Jira" in p["text"] else t      # the footer (date, name, page number) is not content
        if body_t in seen and i > 1: err(i, f"same content as page {seen[body_t]}")
        seen.setdefault(body_t, i)
        for s in p["spans"]:
            if s["x0"] < -TOL or s["x1"] > p["w"] + TOL or s["y0"] < -TOL or s["y1"] > p["h"] + TOL: err(i, f"text outside the page: {s['t'][:40]!r}")
            elif s["y1"] > p["h"] - 10: err(i, f"text in the bottom edge: {s['t'][:40]!r}")
            elif s["x1"] > p["w"] - 20 and i > 1: warn(i, f"text past the right margin: {s['t'][:40]!r}")
        m = PLACEHOLDER.search(p["text"])
        if m: err(i, f"placeholder text {m.group(0)!r}")
        m = CUT_TEXT.search(p["text"])
        if m: err(i, f"text cut with an ellipsis: {m.group(0)!r}")
        m = RAW_STATUS.search(p["text"])
        if m: err(i, f"raw Jira status {m.group(0)!r} (print it as plain words)")
        m = BAD_TOKENS.search(p["text"])
        if m: err(i, f"unfinished text {m.group(0)!r}")
        for m in re.finditer(r"(?<![\w.(-])(0|[2-9]|\d{2,}) (task|hour|user story|story point|open task)(?![\w-])", t): err(i, "singular after a number: " + m.group(0))
        for m in re.finditer(r"(?<![\w.-])1 (tasks|hours|user stories|story points|open tasks)\b", t): err(i, "plural after 1: " + m.group(0))
        for m in re.finditer(r"(?<![\w-])\d+\.\d{2,}(?![\d-])", t): err(i, "more than one decimal: " + m.group(0))
        # a heading line alone at the very bottom is an orphan
        body = [s for s in p["spans"] if s["y1"] < p["h"] - 40]
        if body and i > 2:
            low = max(body, key=lambda s: s["y1"])
            if low["size"] >= 13 and low["y1"] > p["h"] - 70: warn(i, f"a heading may be left alone at the bottom: {low['t'][:40]!r}")
    # ---- contents: every line points at a page that really starts with that section number
    L = [x.strip() for x in pages[1]["text"].split("\n") if x.strip()] if n > 1 else []
    rows = []
    if "PAGE" in L:
        i = L.index("PAGE") + 1
        while i + 2 < len(L) and L[i].isdigit() and L[i + 2].isdigit() and not L[i + 1].isdigit(): rows.append((L[i], L[i + 1], L[i + 2])); i += 3
    for sec, title, pg in rows:
        pg = int(pg)
        if pg > n: err(2, f"contents says section {sec} is on page {pg}, the report has {n} pages"); continue
        first = flat(pages[pg - 1]["text"]).split(" ", 1)[0]
        if first != sec: err(2, f"contents says section {sec} ({title}) is on page {pg}, but that page starts with {first!r}")
    if not rows: warn(2, "could not read the contents lines")
    elif len(rows) != len({int(r[0]) for r in rows}): err(2, "a section number is listed twice in the contents")
    # ---- page numbers: the last line of every page after the cover is its own number, and the footer dates agree
    dates = set()
    for i, p in enumerate(pages, 1):
        ls = [x.strip() for x in p["text"].split("\n") if x.strip()]
        if i > 1 and ls and ls[-1] != str(i): err(i, f"page number reads {ls[-1]!r}")
        for x in ls:
            m = re.match(r"Source: Jira \(PROD\), (.+)$", x)
            if m: dates.add(m.group(1).strip())
    if len(dates) > 1: err(1, "footers carry different dates: " + ", ".join(sorted(dates)))
    # ---- stale stamp: the cover pull stamp is the stamp of the data
    cover = flat(pages[0]["text"]); m = re.search(r"Based on the Jira pull of (.+?)(?:$| SO FAR)", cover)
    stamp = m.group(1).strip() if m else None
    if not stamp: err(1, "the cover does not say which Jira pull it is based on")
    for i, p in enumerate(pages, 1):
        for d in re.findall(r"(?:pull|Pull) of (\d{1,2} \w{3} \d{4}, \d{1,2}:\d{2} [AP]M IST)", flat(p["text"])):
            if stamp and d != stamp: err(i, f"pull stamp {d!r} differs from the cover's {stamp!r}")
    if stamp and len(dates) == 1 and not stamp.startswith(next(iter(dates))): err(1, f"the footer date {next(iter(dates))!r} is not the cover's pull date {stamp!r}")
    if pull and stamp:
        import datetime as dt
        try:
            t = dt.datetime.fromisoformat(pull.replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30)))
            want = f"{t.day} {t.strftime('%b %Y')}, {t.strftime('%I:%M %p').lstrip('0')} IST"
            if want != stamp: err(1, f"the cover says {stamp!r} but the data was pulled {want!r}")
        except Exception: warn(1, "could not read --pull")
    return E, W


def check_numbers(pages):
    """Cross-page agreement of the headline numbers. Every pattern is read from the report itself."""
    E, W = [], []
    T = [flat(p["text"]) for p in pages]
    all_t = " ".join(T)
    err = lambda m: E.append(m)
    ex = next((t for t in T if "EXECUTIVE SUMMARY" in t[:60]), "")
    ve = next((t for t in T if "VERDICT" in t[:40]), "")
    if not ex: W.append("no executive summary page found")
    if not ve: W.append("no verdict page found")
    deliv = re.search(r"(\d+) user stor\w+ delivered; (\d+) not delivered", ex); closed = re.search(r"(\d+) Tasks? closed", ex); opn = re.search(r"(\d+) Tasks? open", ex)
    vcom = re.search(r"Tasks committed in Sprint \d+ (\d+)", ve); vcl = re.search(r"Tasks closed (\d+)", ve); vop = re.search(r"Tasks not closed (\d+)", ve)
    title = re.search(r"(?:missed|met|reached) the (\d+)% bar: (\d+) of (\d+) committed tasks? closed", ve)
    if not title:      # "met the 100% bar: all 66 committed tasks closed"
        t2 = re.search(r"(?:missed|met|reached) the (\d+)% bar: all (\d+) committed tasks? closed", ve)
        if t2: title = re.match(r"(\d+) (\d+) (\d+)", f"{t2.group(1)} {t2.group(2)} {t2.group(2)}")
    if closed and opn and vcom and vcl and vop:
        c, o, vc, vl, vo = map(int, (closed.group(1), opn.group(1), vcom.group(1), vcl.group(1), vop.group(1)))
        if c != vl: err(f"executive summary says {c} tasks closed, the verdict says {vl}")
        if o != vo: err(f"executive summary says {o} tasks open, the verdict says {vo}")
        if c + o != vc: err(f"closed {c} plus open {o} is {c + o}, the verdict says {vc} committed")
        if vl + vo != vc: err(f"verdict: closed {vl} plus not closed {vo} is {vl + vo}, committed says {vc}")
        if title:
            bar, tc, tt = int(title.group(1)), int(title.group(2)), int(title.group(3))
            if (tc, tt) != (vl, vc): err(f"verdict headline says {tc} of {tt}, the numbers below say {vl} of {vc}")
            word = re.search(r"Sprint \d+ (missed|met|reached) the", ve).group(1)
            ok = vc > 0 and vl * 100 >= bar * vc
            if ok and word == "missed": err(f"the verdict says missed, but {vl} of {vc} reaches the {bar}% bar")
            if not ok and word != "missed": err(f"the verdict says {word}, but {vl} of {vc} is below the {bar}% bar")
        for m in re.finditer(r"(\d+) of (\d+) (?:committed )?tasks? closed", all_t):
            a, b = int(m.group(1)), int(m.group(2))
            if (a, b) != (vl, vc) and b == vc: err(f"'{m.group(0)}' disagrees with {vl} of {vc} closed")
            if b != vc and re.search(r"\d+ of \d+ tasks closed", m.group(0)) and ("user stories delivered, " + m.group(0)) in all_t: err(f"'{m.group(0)}' disagrees with {vl} of {vc}")
        for m in re.finditer(r"(\d+) open tasks? (?:move|moves) to the backlog", all_t):
            if int(m.group(1)) != vo: err(f"the backlog page says {m.group(1)} open tasks, the verdict says {vo}")
    elif ex and ve: W.append("could not read the task numbers on the executive summary or the verdict page")
    if deliv:
        d, nd = int(deliv.group(1)), int(deliv.group(2))
        for m in re.finditer(r"(\d+) of (\d+) user stories delivered", all_t):
            if (int(m.group(1)), int(m.group(2))) != (d, d + nd): err(f"'{m.group(0)}' disagrees with {d} delivered and {nd} not delivered")
        m = re.search(r"The (\d+) user stories delivered in Sprint \d+", all_t)
        if m and int(m.group(1)) != d: err(f"a page says {m.group(1)} user stories delivered, the summary says {d}")
        m = re.search(r"(\d+) user stor\w+ (?:is|are) not delivered", all_t)
        if m and int(m.group(1)) != nd: err(f"a page says {m.group(1)} user stories not delivered, the summary says {nd}")
    # hours page: the headline totals equal the sum of the people rows
    hi = next((i for i, t in enumerate(T) if "CAPACITY AND TIME LOGGED" in t[:60]), None)
    if hi is not None:
        hp = T[hi]; LN = [x.strip() for x in pages[hi]["text"].split("\n") if x.strip()]
        m = re.search(r"logged ([\d,.]+) hours against ([\d,.]+) hours of capacity and ([\d,.]+) hours of original estimate", hp)
        rows = []
        if "All values in hours" in LN:
            i = LN.index("All values in hours") + 1
            isnum = lambda x: re.fullmatch(r"[\d,]+(?:\.\d)?", x) is not None
            while i + 3 < len(LN) and not isnum(LN[i]) and all(isnum(LN[i + k]) for k in (1, 2, 3)): rows.append((LN[i], *[float(LN[i + k].replace(",", "")) for k in (1, 2, 3)])); i += 4
        if m and rows:
            f = lambda x: float(x.replace(",", ""))
            lg, cp, es = f(m.group(1)), f(m.group(2)), f(m.group(3))
            sc, se, sl = (sum(r[i] for r in rows) for i in (1, 2, 3))
            if abs(sc - cp) > .06: err(f"hours page: capacity {cp:g} in the headline, the people add up to {sc:g}")
            if abs(se - es) > .06: err(f"hours page: original estimate {es:g} in the headline, the people add up to {se:g}")
            if abs(sl - lg) > .06: err(f"hours page: time logged {lg:g} in the headline, the people add up to {sl:g}")
            tiles = [f(x) for x in re.findall(r"(?:^| )([\d,]+(?:\.\d)?) hours (?:of capacity after leave|of original estimate|logged)", " ".join(LN[i:]))]
            if tiles and sorted(tiles) != sorted([cp, es, lg]): err(f"hours page: the three big numbers {tiles} differ from the headline {[cp, es, lg]}")
        else: W.append("could not read the hours page rows")
    return E, W


def live_check(pages, search=None):
    """Every PROD ticket named in the report must still exist in Jira (read-only). With no Jira access the check is skipped with a warning."""
    keys = sorted({k for p in pages for k in re.findall(r"PROD-\d+", p["text"])})
    if not keys: return [], []
    try:
        if search is None:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); import retro_pdf as RP
            found = RP.live_found(keys)
        else: found = search(keys)
    except Exception as e: return [], [f"could not ask Jira whether {len(keys)} tickets exist ({str(e)[:80]})"]
    gone = [k for k in keys if k not in found]
    return ([f"the report names {', '.join(gone)}, which Jira no longer has"] if gone else []), []


def run(path, pull=None, live=False, search=None):
    pages = pages_of(path)
    e1, w1 = check_pages(pages, pull); e2, w2 = check_numbers(pages); e3, w3 = live_check(pages, search) if live else ([], [])
    return {"file": pathlib.Path(path).name, "pages": len(pages), "errors": e1 + e2 + e3, "warnings": w1 + w2 + w3, "checks": 7}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("pdf"); ap.add_argument("--pull"); ap.add_argument("--live", action="store_true"); ap.add_argument("--json")
    a = ap.parse_args(argv); r = run(a.pdf, a.pull, a.live)
    print(f"Report check: {r['file']}, {r['pages']} pages, {len(r['errors'])} errors, {len(r['warnings'])} warnings")
    for x in r["errors"]: print("  ERROR  ", x)
    for x in r["warnings"]: print("  warning", x)
    if a.json: pathlib.Path(a.json).write_text(json.dumps(r, indent=1))
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
