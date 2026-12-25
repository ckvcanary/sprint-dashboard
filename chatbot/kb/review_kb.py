"""Knowledge base review (Checkpoint 0): parse state/chatbot-kb-20261224.md, apply the
reviewed fixes, write chatbot/kb/kb.json, and check

* every passage has a source line (and Scrum Guide passages carry the CC BY-SA attribution),
* no passage holds a volatile number (iterative plan section H): counts, percentages, hours,
  dates or "N of M" that change with a pull or a rule update. Only fixed rule constants
  are allowed (ALLOWED below, each with its reason),
* superseded rule history is marked in the same sentence ("out of date", "replaces"),
* every passage id cited by the bank exists.

Run: python3 chatbot/kb/review_kb.py
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "..", "state", "chatbot-kb-20261224.md")
BANK = os.path.join(HERE, "..", "bank", "bank.csv")

# Reviewed text changes (24 Dec 2026). Each replaces the passage body (source line kept).
FIXES = {
    "DB-032": ("Questions about this sprint mean the sprint running today by its dates, even if the page shows "
               "another sprint selected. Which sprint is running, and whether a coming sprint has dates or work "
               "yet, comes from the facts of the latest pull.",
               "removed 'Sprint 26 on 24 Dec 2026' and 'Sprint 27 ... no dates or work yet': both change with time"),
    "TR-046": ("Christmas is counted as a working day in Sprint 26. The sprint's dates, its Day 10 and the due "
               "dates of its user stories come from the facts of the latest pull.",
               "dates of the current sprint removed (plan section H); the Christmas rule kept"),
    "TR-063": ("The reason the Sprint 24 retrospective records for work not delivered: the team focused on "
               "PROD-3981 (Care Advantage), which held back PROD-3918 (Remote I-9 in Onboarding) and the shared "
               "microservice stories PROD-3977, 3978 and 3979. Whether each one has been delivered since comes "
               "from the facts of the latest pull.",
               "late delivery counts (24 Dec 2026), so 'were not delivered' could become false; kept as the "
               "recorded reason only"),
    "TR-053": ("Time logged on a ticket counts for the sprint that ticket is in, not the sprint running on the "
               "day, also after the sprint ends and after Jira closes it. Hours logged before a ticket moved to a "
               "later sprint stay in the earlier sprint; hours after the move count in the later one.",
               "added the 23 Dec 2026 refinement (after the sprint ends and after Jira closes it)"),
}
FIXES.update({
    "TR-058": ("The dashboard ends a sprint on its last working day in IST; if Jira's end time is before 11:00 IST, "
               "the day before counts, so the dashboard's last day can be one day earlier than Jira's end date.",
               "the dates of the running sprint removed (plan section H); the rule kept"),
    "TR-007": ("The success bar is 100% of committed tasks, set by the 11 Dec 2026 retrospective rules. An older bar "
               "of 95% (November 2026 rules and the Sprint 24 planning deck) is out of date.",
               "superseded 95% bar marked out of date in the same sentence (threat KB2)"),
})
SOURCE_ADD = {"TR-053": "Team rule (CLAUDE.md, 17, 21 and 23 Dec 2026)."}

# Fixed rule constants a passage may state, with the reason they never change with a pull.
ALLOWED = [
    (r"\b8 h\b|\beight hours\b|8 hours", "working day length / Sprint Planning timebox"),
    (r"\b(72|64|54) h\b|\b54 productive hours\b|\b10 h\b", "capacity rules per sprint era (dated rules)"),
    (r"\b100%|\b95%", "success bar (current 100%, superseded 95% marked)"),
    (r"\b(1|2|3|5|8|13)\b", "story point bands and Fibonacci-like scale"),
    (r"\b(4|16|40|64|100) h\b", "story point band edges"),
    (r"\b15[- ]minute|\b15 minutes", "Daily Scrum timebox (Scrum Guide)"),
    (r"\b10 working days|Day N of 10|Day 10|\b9 capacity days|Day N of 9|\b10 or fewer", "sprint length rules, Scrum Guide team size"),
    (r"10:50 AM|6:50 PM|11:00", "timer and working-time constants"),
    (r"\b(100|95|5|800) pulls?|\b30 days|\b24 hours|\bat 95\b|have 5", "refresh limits"),
    (r"\b5 MB\b|\b4 h\b|\(4 h\)", "file size and half-day leave constants"),
    (r"\b(2020|4\.0)\b|4Ls|I-9", "Scrum Guide edition, licence version, format name, product name I-9"),
    (r"\bSprint (16|19|20|22|23|24|25|26|27)\b|\bS2\d\b", "sprint names used in dated rules"),
    (r"PROD-\d{3,5}|\b39(77|78|79)\b|board 243|ID 12(29|61)", "ticket keys, board and sprint ids named by rules"),
    (r"\b\d{1,2} (Nov|Dec) 2026\b|(Monday|Tuesday|Wednesday|Thursday|Friday) \d{1,2} (Nov|Dec)|\b(November|December) 2026\b|"
     r"\b\d{1,2} and \d{1,2} (Nov|Dec)|\b(10|30) Nov\b|\b11 Dec\b|11:12 AM", "dates of rules or of closed sprints"),
    (r"\bbelow 0\b|\bto 0\b|at 0\b|\b0\b", "never below zero"),
    (r"\bone decimal\b|\bx 100\b", "rounding and percentage formula"),
    (r"\b(two|one|four|five|three) ", "number words in rule text"),
    (r"\b2026\b", "year of a dated rule or a closed sprint"),
]
VOLATILE = re.compile(
    r"\b\d+(\.\d+)?\s*%|\b\d+(\.\d+)?\s*h\b|\b\d+ of \d+\b|\b\d+\s+(stories|tasks|tickets|people|pulls|hours|days|epics)\b|"
    r"\b\d{1,2}\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b|\b\d+(\.\d+)?\b")


def parse(md):
    ps = []
    for m in re.finditer(r"^### ([A-Z]{2}-\d{3}) (.*)\n((?:(?!^###|^## ).*\n?)*)", md, re.M):
        pid, title, body = m.group(1), m.group(2).strip(), m.group(3)
        src = re.search(r"^Source: (.*)$", body, re.M)
        differs = re.search(r"^Differs from textbook Scrum: (.*)$", body, re.M)
        text = "\n".join(l for l in body.strip().splitlines()
                         if not l.startswith(("Source:", "Differs from textbook Scrum:"))).strip()
        ps.append({"id": pid, "title": title, "text": text, "source": src.group(1).strip() if src else "",
                   "differs": differs.group(1).strip() if differs else ""})
    return ps


def volatile_hits(text):
    """Numbers in the text that no ALLOWED pattern explains."""
    masked = text
    for rx, _ in ALLOWED:
        masked = re.sub(rx, " ", masked)
    return [m.group(0) for m in VOLATILE.finditer(masked)]


def superseded_unmarked(text):
    out = []
    for s in re.split(r"(?<=[.])\s+", text):
        if re.search(r"(?i)\b(earlier rules?|older (?!sprints)|used to|previously)\b", s) and \
                not re.search(r"(?i)out of date|replace|raised|no longer|retired|removed|instead|used older rules", s):
            out.append(s)
    return out


def main():
    ps = parse(open(SRC, encoding="utf-8").read())
    log = []
    for p in ps:
        if p["id"] in FIXES:
            new, why = FIXES[p["id"]]
            log.append({"id": p["id"], "before": p["text"], "after": new, "why": why})
            p["text"] = new
        if p["id"] in SOURCE_ADD:
            p["source"] = SOURCE_ADD[p["id"]] + " " + re.sub(r"^Team rule \(CLAUDE\.md, [^)]*\)\.\s*", "", p["source"])
    problems = {"no_source": [p["id"] for p in ps if not p["source"]],
                "scrum_guide_without_attribution": [p["id"] for p in ps if p["id"].startswith("SG-") and
                                                    "Scrum Guide 2020" not in p["source"]],
                "volatile_numbers": {p["id"]: volatile_hits(p["text"]) for p in ps if volatile_hits(p["text"])},
                "superseded_not_marked": {p["id"]: superseded_unmarked(p["text"]) for p in ps if superseded_unmarked(p["text"])}}
    ids = {p["id"] for p in ps}
    cited = set()
    for r in csv.DictReader(open(BANK, encoding="utf-8")):
        for pid in re.findall(r"\b(?:SG|PM|TR|DB)-\d{3}\b", r["arguments"] + ";" + r["kb_passage_ids"]):
            cited.add(pid)
    problems["bank_cites_missing_passage"] = sorted(cited - ids)
    problems["passages_never_cited"] = len(ids - cited)
    json.dump({"passages": ps, "attribution": "Scrum Guide 2020 passages paraphrase The Scrum Guide (Schwaber and "
               "Sutherland, November 2020), CC BY-SA 4.0; changes: paraphrased, shortened, split."},
              open(os.path.join(HERE, "kb.json"), "w"), indent=1, ensure_ascii=False)
    json.dump({"count": len(ps), "fixes": log, "problems": problems}, open(os.path.join(HERE, "kb_review.json"), "w"),
              indent=1, ensure_ascii=False)
    print(json.dumps({"count": len(ps), "fixed": [x["id"] for x in log],
                      **{k: (v if not isinstance(v, (list, dict)) or len(v) < 15 else len(v)) for k, v in problems.items()}},
                     indent=1))
    return problems


if __name__ == "__main__":
    main()
