"""Pure-Python copy rules of the gate (no browser). The browser side (audits.py, COPY_JS) collects every visible piece of text once per page visit and hands
a list of items to these functions; each returns (n, bad): n = items it examined, bad = what is wrong.
An item is a dict: t (text), kind ('text' | 'head' | 'ctl' | 'tip'), cell (True when the text sits in a table cell, a key chip, a link or a button), sec (page id), label (aria-label of a control), empty (control with no text)
Texts that come from Jira (ticket titles, names) are removed by the collector before these rules run: they are data, not our copy.
Python 3.9 only."""
import pathlib, re
import yaml

HERE = pathlib.Path(__file__).resolve().parent
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
NOUN = r"(tasks?|stor(?:y|ies)|user stor(?:y|ies)|sub-tasks?|epics?|days?|people|persons?|reasons?|items?|tickets?|logs?|pulls?|sprints?|issues?|hours?|pts?|points?|refreshes|files?|retrospectives?)"


def vocab(path=None):
    return yaml.safe_load((path or HERE / "vocab.yml").read_text())["terms"]


def _ex(items, pat, flags=0):
    r = re.compile(pat, flags); return [i for i in items if r.search(i["t"])]


def plural(items):
    """a count and its noun agree: '1 tasks', '1 user stories', '1 of 1 tasks', '1 people', '0 task', '5 story' are wrong"""
    rx = re.compile(r"(?<![\d.,/-])(\d+(?:\.\d+)?)(?: of (\d+))? " + NOUN + r"(?![\w-])", re.I)
    n = 0; bad = []
    for i in items:
        for m in rx.finditer(i["t"]):
            n += 1; a, b, w = m.group(1), m.group(2), m.group(3).lower(); v = float(b if b else a); plur = w.endswith("s") or w in ("people", "stories")
            if v == 1 and plur: bad.append(m.group(0))
            elif (v == 0 or (v > 1 and v == int(v))) and not plur and w != "people": bad.append(m.group(0))
    return n, sorted(set(bad))[:8]


def leak_tokens(items):
    """null, undefined, NaN, [object Object], ${ or {{ visible on a page: a value was not filled in"""
    pat = re.compile(r"(?<![\w-])(null|undefined|NaN|Infinity|Invalid Date)(?![\w-])|\[object |\$\{|\{\{|%s\b")
    bad = [i["t"][:60] for i in items if pat.search(i["t"])]
    return len(items), sorted(set(bad))[:8]


def repeated_in_group(items, min_rows=3):
    """a fact stated in a group heading (Sprint 22, PROD-4012, March 2026) and then again in a sentence of >= min_rows rows of the same page"""
    bad = []; n = 0; by = {}
    for i in items: by.setdefault(i.get("sec", ""), []).append(i)
    tok = re.compile(r"Sprint \d+|PROD-\d+|(?:%s)[a-z]* 20\d\d" % MONTHS)
    for sec, its in by.items():
        heads = [i for i in its if i["kind"] == "head"]
        toks = {t for h in heads for t in tok.findall(h["t"])}
        if not toks: continue
        n += len(heads)
        rows = [i for i in its if i["kind"] == "text" and not i.get("cell") and len(i["t"].split()) >= 4]
        for t in sorted(toks):
            hit = [r for r in rows if t in r["t"] and r["t"] not in {h["t"] for h in heads}]
            if len(hit) >= min_rows: bad.append(f"{sec}: '{t}' is in the group heading and again in {len(hit)} rows, e.g. \"{hit[0]['t'][:60]}\"")
    return n, bad[:6]


def term_variants(items, phone=False, terms=None):
    terms = terms if terms is not None else vocab(); bad = []
    for t in terms:
        if t.get("phone_only") and not phone: continue
        for b in t["banned"]:
            r = re.compile(b)
            for i in items:
                if r.search(i["t"]): bad.append(f"'{i['t'][:50]}' uses a banned term (prefer '{t['prefer']}')"); break
    return len(items), bad[:8]


def date_format(items):
    """one way to write a date: 17 Dec, Thu 17 Dec, 17 Dec 2026; a range is 9 – 20 Nov; times are 6:50 PM"""
    pats = [(r"\b20\d\d-\d\d-\d\d\b", "ISO date"), (r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", "slash date"), (r"\b\d{1,2}(?:st|nd|rd|th) (?:%s)" % MONTHS, "ordinal day"),
            (r"\b(?:%s)[a-z]{3,8} \d{1,2}\b(?!:)" % MONTHS, "month before day"), (r"\b\d{1,2} (?:January|February|March|April|June|July|August|September|October|November|December)\b", "long month"),
            (r"\b\d{1,2} (?:%s)(?: 20\d\d)? to \d{1,2} (?:%s)" % (MONTHS, MONTHS), "'to' range (write 9 – 20 Nov)"), (r"\b\d{1,2}:\d\d ?(?:am|pm)\b", "lower-case am or pm"), (r"\b\d{1,2}:\d\d(?:AM|PM)\b", "no space before AM or PM")]
    n = len(_ex(items, r"\b(?:%s)\b|\d:\d\d|\b20\d\d-\d\d" % MONTHS)); bad = []
    for i in items:
        for p, what in pats:
            m = re.search(p, i["t"])
            if m: bad.append(f"{what}: '{m.group(0)}' in \"{i['t'][:50]}\"")
    return n, bad[:8]


def units(items):
    """hours are written '8 h' (a space) or '8 hours'; never 8h, 8 hrs, 8 Hr; a decimal never ends in a dot"""
    n = len(_ex(items, r"\d ?(?:h|hrs?|hours?)\b", re.I)); bad = []
    for i in items:
        for p in (r"\b\d+(?:\.\d+)?h\b", r"\b\d+(?:\.\d+)? ?hrs?\b", r"\b\d+(?:\.\d+)? H\b"):
            m = re.search(p, i["t"])
            if m: bad.append(f"'{m.group(0)}' in \"{i['t'][:50]}\"")
    return n, bad[:8]


KEEP_CAPS = re.compile(r"^(?:Sprint|Jira|Canary|Zippy|India|U\.S\.|IST|GitHub|Vercel|Scrum|Burndown|Backlog|Leave|Map|Capacity|Epic|Epics|PROD|ATS|I-9|UAT|Prod|Test|Done|PDF|QA|CTO|Notion|Figma|Blob|Retail|Q|API|Remote|Care|Advantage|Audit|Agent|Documentation|In|Technical|Review|Code_Review|On-Hold|Deployed|Story|Planning|Retrospective|Retrospectives|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|Mon|Tue|Wed|Thu|Fri|Sat|Sun|November|December|October)$")


def case(items):
    """headings, buttons and table headers are sentence case: only the first word and proper names start with a capital"""
    cand = [i for i in items if i["kind"] in ("head", "ctl") and 3 <= len(i["t"].split()) <= 9 and len(i["t"]) <= 70 and not re.search(r"[0-9]|PROD-", i["t"])]
    bad = []
    for i in cand:
        w = i["t"].split(); caps = [x for x in w[1:] if x[:1].isupper() and not x.isupper() and not KEEP_CAPS.match(x.strip(".,:;()·"))]
        if len(caps) >= 2: bad.append(f"Title Case: \"{i['t'][:50]}\"")
    return len(cand), sorted(set(bad))[:8]


def em_dash(items):
    bad = [i["t"][:60] for i in items if "—" in i["t"] or " -- " in i["t"] or "&mdash;" in i["t"]]
    return len(items), sorted(set(bad))[:8]


def dangling_key(items):
    """in a sentence a ticket number is followed by its label in brackets: PROD-3981 (Care Advantage). A key at the start of a meta line ('PROD-4112 · Sprint 26 · Nikita') is a heading, not a sentence."""
    pool = [i for i in items if i["kind"] != "ctl-probe" and re.search(r"PROD-\d+", i["t"]) and len(i["t"].split()) >= 4 and not re.match(r"PROD-\d+ ·", i["t"])]; bad = []
    for i in pool:
        for m in re.finditer(r"PROD-\d+(?![\d]| \()", i["t"]):
            bad.append(f"{m.group(0)} has no label in \"{i['t'][:60]}\""); break
    return len(pool), bad[:8]


def empty_label(items):
    """every button, link, field and drop-down has a name a person (or a screen reader) can read"""
    ctl = [i for i in items if i["kind"] == "ctl-probe"]
    bad = [f"{i.get('desc', '')[:50]} has no text, no aria-label and no title" for i in ctl if i.get("empty")]
    return len(ctl), bad[:8]


def stops(items):
    """sentences inside an info box (definition rows, intro line, note) end with a full stop, so the list reads the same all the way down"""
    s = [i for i in items if i["kind"] == "tip" and len(i["t"].split()) >= 4]
    bad = [f"no full stop: \"{i['t'][:70]}\"" for i in s if not re.search(r"[.?!:)]$|=", i["t"].strip()) and not i["t"].strip().startswith("(")]
    return len(s), bad[:8]
