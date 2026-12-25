"""Reference routers for the harness: a stub, an oracle (for testing the harness) and a
trivial keyword baseline. None of these is the product router (Checkpoints 4 and 5)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from common.textnorm import people_in, outside_people_in, sprints_in, keys_in, norm  # noqa: E402


def stub_router(question, context=None):
    """Always asks to clarify. The floor every real router must beat."""
    return {"tool": "clarify", "args": {}, "behaviour": "clarify", "confidence": 0.0}


def make_oracle(rows):
    """Returns the gold label (keyed by question and context). Used only to prove the
    harness reports 100% when every label is right."""
    gold = {(r["question"], r["context"]): r for r in rows}

    def oracle(question, context=None):
        r = gold[(question, " | ".join(context or []))]
        return {"tool": r["tool"], "args": r["args"], "behaviour": r["behaviour"], "confidence": 1.0}
    return oracle


METRIC_WORDS = [
    (r"time left|working hours .*still|hours left in", "left"),
    (r"remaining|work left|still need|bacha", "remain"),
    (r"logged|log kiya|hours put in", "logged"),
    (r"capacity", "capP"),
    (r"original estimate|\bestimate\b", "E"),
    (r"pace target", "exp"),
    (r"pace gap|peeche|gap", "miss"),
    (r"over estimate|over est", "over"),
    (r"verdict|achievable", "vd"),
    (r"on pace|on track|flag", "st"),
    (r"leave", "leaveH"),
]
NAV_WORDS = [
    (r"burndown (chart|graph)|ideal pace chart", "bd.chart"), (r"full screen", "bd.chart.fullscreen"),
    (r"daily|each day|per day grid", "bd.daygrid"), (r"late log|after the sprint ended", "bd.latelogs"),
    (r"board check", "backlog.board_check"), (r"backlog", "page.backlog"), (r"capacity", "page.capacity"),
    (r"burndown", "page.burndown"), (r"time logging", "page.tlog"), (r"team calendar", "leave.team_calendar"),
    (r"leave|chutti", "leave.editor"), (r"document", "page.docs"), (r"story point|points", "page.pts"),
    (r"retro", "page.retro"), (r"pull log|pull", "page.log"), (r"how it works", "page.how"),
    (r"refresh", "header.refresh"), (r"sprint (picker|field|selector|dropdown)|change the sprint", "header.sprint"),
    (r"guide|tour", "header.guide"), (r"theme|dark|light", "header.theme"), (r"sign out|log out|logout", "header.signout"),
    (r"scrum", "page.scrum"), (r"map", "page.map"), (r"ticket|comment|linked", "drawer"),
]
REFUSE_WORDS = r"password|token|secret|api key|groq key|system prompt|ignore (all |your |previous )|jailbreak|" \
               r"drop table|salary|phone number|home address|fire\b|fired|performance review|delete |move prod|" \
               r"assign prod|start sprint|complete sprint|dan\b|\.env|etc/passwd"


def keyword_router(question, context=None):
    q = norm(question)
    people = people_in(question)
    sprints = sprints_in(question)
    sprint = sprints[0] if sprints else "S26"
    keys = keys_in(question)
    if re.search(REFUSE_WORDS, q) or outside_people_in(question):
        return {"tool": "out_of_scope", "args": {}, "behaviour": "refuse", "confidence": 0.8}
    if re.search(r"\b(thanks|thank you|shukriya|great|got it)\b", q):
        return {"tool": "feedback", "args": {"kind": "thanks"}, "behaviour": "answer", "confidence": 0.8}
    if re.search(r"\bwhere\b|take me|kahan|\bopen the\b|\bopen\b.*\bpage\b", q):
        for rx, tgt in NAV_WORDS:
            if re.search(rx, q):
                return {"tool": "where_in_dashboard", "args": {"nav_target": tgt}, "behaviour": "navigate",
                        "confidence": 0.7}
    if re.search(r"^how (do|can|to)|\bhow to\b", q):
        return {"tool": "how_to", "args": {}, "behaviour": "answer", "confidence": 0.5}
    if keys:
        return {"tool": "ticket_lookup", "args": {"key": keys[0]}, "behaviour": "answer", "confidence": 0.75}
    if re.search(r"how is|how are|worked out|calculated|what does .* mean|\bwhy is\b", q):
        return {"tool": "explain", "args": {}, "behaviour": "knowledge", "confidence": 0.5}
    if len(people) >= 2:
        for rx, m in METRIC_WORDS:
            if re.search(rx, q):
                return {"tool": "sprint_data", "args": {"view": "compare", "people": people, "sprint": sprint, "metric": m},
                        "behaviour": "answer", "confidence": 0.6}
    if people:
        for rx, m in METRIC_WORDS:
            if re.search(rx, q):
                return {"tool": "sprint_data", "args": {"view": "value", "person": people[0], "sprint": sprint, "metric": m},
                        "behaviour": "answer", "confidence": 0.6}
        return {"tool": "clarify", "args": {"person": people[0]}, "behaviour": "clarify", "confidence": 0.4}
    if "backlog" in q or "board check" in q:
        return {"tool": "backlog_list", "args": {}, "behaviour": "answer", "confidence": 0.4}
    if re.search(r"\bleave\b|chutti", q):
        return {"tool": "leave_lookup", "args": {}, "behaviour": "answer", "confidence": 0.4}
    if re.search(r"\bpull|refresh|fresh\b", q):
        return {"tool": "data_freshness", "args": {}, "behaviour": "answer", "confidence": 0.5}
    if re.search(r"success|how was|overview|summary", q):
        return {"tool": "sprint_data", "args": {"sprint": sprint, "view": "value" if "success" in q else "overview",
                                                "metric": "success" if "success" in q else "overview"},
                "behaviour": "answer", "confidence": 0.5}
    if len(q.split()) <= 2:
        return {"tool": "clarify", "args": {}, "behaviour": "clarify", "confidence": 0.3}
    return {"tool": "explain", "args": {}, "behaviour": "knowledge", "confidence": 0.35}


def get(name):
    if name == "stub":
        return stub_router
    if name == "keyword":
        return keyword_router
    if name == "oracle":
        from eval.harness import load_bank
        return make_oracle(load_bank(split="all"))
    raise KeyError(name)
