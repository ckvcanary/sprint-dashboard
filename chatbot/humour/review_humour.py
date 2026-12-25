"""Humour set review (Checkpoint 0): parse state/chatbot-humour-20261224.md, check each of the
150 lines against the never-use rules, and check that the line filter rejects the 20 never-use
examples. Writes chatbot/humour/humour.json (approved lines) and humour_review.json.

Run: python3 chatbot/humour/review_humour.py
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "..", "state", "chatbot-humour-20261224.md")

NAMES = r"\b(nikita|nitin|chetan|sumit|aditi|rushikesh|abhishek|edgar|robert|eddie|sunil|pauline|michele|suzanne|" \
        r"kaylie|caroline|vinnita|sabrina|kevin|rujin|india team|u\.s\. team|us team)\b"
STATUS = r"\b(done|deployed|closed|technical review|in documentation|achievable|not achievable|on pace|behind pace|" \
         r"well behind pace|failure|failed|missed)\b"
PERF = r"\b(lazy|napping|slacking|busy|leave|overtime|workload|logging|log|perfect|champion|worst|best)\b"
BAD = r"\b(round|no sense|estimate|kitna|bahut|bacha|fail\w*|missed|error|wrong|not achievable|behind|holiday|christmas|merry|diwali|hacker|wink)\b"
# lines the source guide itself accepted as exceptions (section 5)
ALLOW = {"N13": "ordinary 'done' in good-news context", "D07": "ordinary 'closed' in a definition",
         "T03": "number word stated by the Scrum Guide", "T16": "number word stated by the Scrum Guide"}
# lines reviewed by hand and accepted although a word matches a filter, with the reason
REVIEWED_OK = {
    "N01": "'closed column' names a place on the page, said only after a ticket is reported closed",
    "N02": "'Closed and counted' repeats the fact just reported, carries no value",
    "N09": "'closed column' names a place on the page",
    "T11": "'Definition of Done' is the Scrum term, not a status",
    "F14": "'Pull log' is a page name, not a person's logging",
    "V14": "'Pull log' is a page name, not a person's logging",
}
# rejected lines with a reviewed rewrite that passes every check (Chetan to approve)
REWRITES = {
    "G13": "Hi. I answer the question you asked, nothing more.",
    "V10": "Rows with a math panel light up when you hover.",
    "T02": "The current Scrum Guide says accountabilities, not roles.",
    "T04": "The current Scrum Guide retired the classic Daily Scrum questions.",
    "T17": "Little's Law: fewer things in progress, sooner things finished.",
    "M13": "I keep to this team's data, nothing beyond it.",
    # breaks principle 3 (never about performance or workload: 'willpower' is about effort)
    "D13": "Capacity is calendar time, counted in hours.",
    # breaks principle 10 (no sarcasm: 'for once')
    "N12": "The dashed line and the blue line agree. Enjoy it.",
}
# The five lines flagged in the first review, decided against the written principles
# (coordinator, 24 Dec 2026: keep a line that breaks no written rule, else rewrite it).
FLAG_FOR_CHETAN = {}
KEPT_AFTER_REVIEW = {
    "K11": "kept: a polite echo of 'shukriya', not a joke about language (principle 9 bans language jokes)",
    "T01": "kept: section 3.6 allows true statements from general practice, and Scrum's rugby origin is one",
    "G09": "kept: no written rule limits two lines to different themes (G09 and K14 both mention coffee)",
    "K14": "kept: see G09",
}


def parse():
    md = open(SRC, encoding="utf-8").read()
    good = re.findall(r"^\| ([GNFVDTWKM]\d\d) \| (.*?) \| (.*?) \|$", md, re.M)
    bad = re.findall(r"^\| (X\d\d) \| \"?(.*?)\"? \| (.*?) \|$", md, re.M)
    return good, bad


def problems(line):
    p = []
    low = line.lower()
    if re.search(r"\d", line):
        p.append("digit")
    if "prod-" in low:
        p.append("ticket key")
    if re.search(NAMES, low):
        p.append("names a person or team")
    if re.search(STATUS, low):
        p.append("status word")
    if re.search(PERF, low):
        p.append("performance or leave word")
    if re.search(BAD, low):
        p.append("bad news, error, festival or sarcasm word")
    if "—" in line or "–" in line:
        p.append("dash")
    if re.search(r"[\U0001F300-\U0001FAFF☀-➿]", line):
        p.append("emoji")
    if len(line.split()) > 14:
        p.append("longer than about 12 words")
    return p


def main():
    good, bad = parse()
    rows = []
    for lid, text, where in good:
        pr = problems(text)
        status = "approved"
        if pr and lid not in ALLOW and lid not in REVIEWED_OK:
            status = "rejected"
        if lid in FLAG_FOR_CHETAN:
            status = "approved, flagged for Chetan" if status == "approved" else status
        rw = REWRITES.get(lid)
        if (status == "rejected" or lid in ("D13", "N12")) and rw and not problems(rw):
            status, text, pr = "rewritten (Chetan to approve)", rw, pr + ["rewritten"]
        rows.append({"id": lid, "line": text, "where": where, "auto_findings": pr, "status": status,
                     "note": ALLOW.get(lid) or REVIEWED_OK.get(lid) or KEPT_AFTER_REVIEW.get(lid, "")})
    caught = [{"id": lid, "line": t, "caught_by": problems(t)} for lid, t, _ in bad]
    rep = {"lines": len(rows), "approved": sum(r["status"].startswith("approved") for r in rows),
           "rejected": [r for r in rows if r["status"] == "rejected"],
           "rewritten": [r for r in rows if r["status"].startswith("rewritten")],
           "flagged_for_chetan": {}, "kept_after_review": KEPT_AFTER_REVIEW,
           "never_use_examples": len(bad), "never_use_caught_by_line_filter": sum(1 for c in caught if c["caught_by"]),
           "never_use_not_caught": [c for c in caught if not c["caught_by"]], "never_use_detail": caught}
    json.dump([r for r in rows if r["status"].startswith(("approved", "rewritten"))], open(os.path.join(HERE, "humour.json"), "w"),
              indent=1, ensure_ascii=False)
    json.dump(rep, open(os.path.join(HERE, "humour_review.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: (v if not isinstance(v, list) else [x.get("id") for x in v]) for k, v in rep.items()
                      if k != "never_use_detail"}, indent=1))
    return rep


if __name__ == "__main__":
    main()
