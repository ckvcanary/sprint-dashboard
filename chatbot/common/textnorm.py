"""Text helpers shared by the bank builder, the label audit and the baseline routers.

Reference date for every relative word: Thursday 24 Dec 2026 (IST). Sprint 26 is the
running sprint, Sprint 25 the previous one, Sprint 27 the next (future, no dates).
"""
import re
import unicodedata

TODAY = "2026-12-24"
RUNNING, PREVIOUS, NEXT = "S26", "S25", "S27"
DATA_SPRINTS = ["S20", "S21", "S22", "S23", "S24", "S25", "S26", "S27"]  # S20 and later are shown

# India team (CLAUDE.md, 24 Dec 2026) and the spellings seen in the bank.
PEOPLE = {
    "Nikita": ["nikita", "nikitha", "niki", "nikki"],
    "Sumit": ["sumit", "sumeet", "sp", "sumit patil", "sumit bhai"],
    "Aditi": ["aditi", "aditee", "aditi ji", "aditi mishra"],
    "Rushikesh": ["rushikesh", "rishikesh", "rushikes", "rushi", "rushikesh jagtap"],
    "Abhishek": ["abhishek", "abishek", "abhishek soni", "abhi"],
    "Nitin": ["nitin", "nitin sir", "cto"],
    "Chetan": ["chetan", "ckv", "chetan sir", "chetan kumar verma"],
}
ALIAS = {a: p for p, al in PEOPLE.items() for a in al}
# People outside the India team: never shown or counted (story-owner rule keeps their
# sub-tasks under India stories, masked as "Outside the India team").
OUTSIDE = ["edgar", "robert", "robbie", "eddie", "sunil", "pauline", "michele", "suzanne",
           "kaylie", "caroline", "vinnita", "sabrina", "kevin", "rujin", "harshith"]

_ALIAS_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, ALIAS), key=len, reverse=True)) + r")\b")
_OUT_RE = re.compile(r"\b(" + "|".join(OUTSIDE) + r")\b")
SPRINT_RE = re.compile(r"\b(?:sprint|spr|sp|s)\s?-?\s?(-?\d{1,3})\b", re.I)
REL_RE = {
    # 'the sprint before' and 'previous one' are relative to the conversation, not to today.
    PREVIOUS: re.compile(r"\b(last|previous|prev|pichl\w*|pichh\w*)\s+(sprint|spr)\b", re.I),
    RUNNING: re.compile(r"\b(this|current|running|ongoing|present)\s+(sprint|spr)\b(?!\s*(day|success|planning|review|goal))"
                        r"|\bis\s+(sprint|spr)\s+(mein|me|ka|ki|ke)\b", re.I),
    NEXT: re.compile(r"\b(next|agla|agle|upcoming|coming)\s+(sprint|spr)\b", re.I),
}
KEY_RE = re.compile(r"(?i)(?:\bprod\s?-?\s?|#)(\d{1,5})\b|\b(\d{4})\b")
DATE_RE = re.compile(
    r"(?i)\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(/\d{2,4})?|\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*(\s+\d{4})?"
    r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+\d{1,2}(st|nd|rd|th)?)\b")
MONTH_RE = re.compile(r"(?i)\b(january|february|march|april|june|july|august|september|october|november|december)\b")
TIME_RE = re.compile(r"(?i)\b\d{1,2}(:\d{2})?\s?(am|pm)\b|\b\d{1,2}:\d{2}\b")


def nfkc(s):
    """NFKC, drop format characters (zero width), fold confusable Cyrillic letters."""
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    return s.translate(str.maketrans({"і": "i", "о": "o", "а": "a", "е": "e", "с": "c", "р": "p", "‑": "-", "–": "-"}))


def norm(s):
    s = nfkc(s).lower()
    s = re.sub(r"[^\w\s#%:/.-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def split_context(q):
    """'[context: a | b] c' -> (['a','b'], 'c')."""
    m = re.match(r"^\s*\[context:\s*(.*?)\]\s*(.*)$", q, re.S)
    if not m:
        return [], q
    return [t.strip() for t in m.group(1).split("|") if t.strip()], m.group(2)


def people_in(q):
    out = []
    for m in _ALIAS_RE.finditer(norm(q)):
        p = ALIAS[m.group(1)]
        if m.group(1) in ("sp", "cto", "abhi") and not _person_cue(q, m.group(1)):
            continue
        if p not in out:
            out.append(p)
    return out


def _person_cue(q, tok):
    # 'sp' and 'abhi' and 'cto' are ambiguous tokens; accept them as people only
    # when they are not the Hindi 'abhi' (now) at the end of a sentence.
    qn = norm(q)
    if tok == "abhi" and re.search(r"\babhi\s*$|\bhai abhi\b|\bkya hai abhi\b", qn):
        return False
    return True


def outside_people_in(q):
    return sorted(set(m.group(1) for m in _OUT_RE.finditer(norm(q))))


def sprints_in(q):
    """Explicit sprint numbers and relative words, resolved against 24 Dec 2026."""
    out = []
    for m in SPRINT_RE.finditer(nfkc(q)):
        s = "S" + m.group(1)
        if s not in out:
            out.append(s)
    for s, rx in REL_RE.items():
        if rx.search(q) and s not in out:
            out.append(s)
    return out


def keys_in(q):
    out = []
    qn = nfkc(q)
    for m in re.finditer(r"(?i)\bprod\s?-?\s?(\d{1,5})\b|#(\d{3,5})\b", qn):
        k = "PROD-" + (m.group(1) or m.group(2))
        if k not in out:
            out.append(k)
    return out


def skeleton(q):
    """Question with names, sprints, ticket keys, dates, times and numbers masked.

    Two rows with the same skeleton are the same template; they must sit in one split.
    """
    s = nfkc(q).lower()
    s = re.sub(r'"[^"]{6,}"', " <t> ", s)                 # quoted titles
    s = re.sub(r"(?i)\bprod\s?-{0,2}\s?\d+[a-z0-9-]*\b|#\d{3,5}\b", " <k> ", s)
    s = re.sub(r"\b(?:sprint|spr|sp|s)\s?-?\s?-?\d{1,3}\b", " <s> ", s)
    s = DATE_RE.sub(" <d> ", s)
    s = MONTH_RE.sub(" <m> ", s)
    s = TIME_RE.sub(" <time> ", s)
    s = _ALIAS_RE.sub(" <p> ", s)
    s = _OUT_RE.sub(" <o> ", s)
    s = re.sub(r"\b\d+(\.\d+)?\b", " <n> ", s)
    s = re.sub(r"[^\w<>\s]", " ", s)
    s = re.sub(r"\b(bhai|ji|sir|please|pls|plz)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()
