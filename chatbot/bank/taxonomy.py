"""Tool taxonomy v3 (24 Dec 2026, coordinator decision after the label audit: merge tools
that two careful labellers cannot separate; keep tools apart only where they return
different facts).

Old -> new (the full table is in LABEL_GUIDE.md section 8 and every changed row is logged
in changes.csv under the rule "taxonomy v3"):

  info_box, page_help, explain_number            -> explain {topic[, person, sprint]}
  kb_answer citing only DB- or TR- passages       -> explain {topic: passage ids}
  kb_answer citing a Scrum Guide or PM passage    -> kb_answer (general Scrum knowledge)
  person_sprint_numbers, sprint_summary, compare,
  list_filter                                     -> sprint_data {view, ...}
  kb_with_facts                                   -> its facts tool with yardstick: true
  any data tool refusing an unknown or dateless
  sprint (S16-S19, S27 dates, S28, S99, 0, -1)    -> out_of_scope {}
  ticket_lookup refusing a missing key            -> ticket_lookup, answer (tool says not found)
  bare page name ('map page')                     -> where_in_dashboard
  orientation ('i am lost', 'explain the dashboard') -> explain {topic: overview}
  kb_answer asking whether the dashboard shows X -> explain
  one ticket's remaining hours or open tasks      -> ticket_lookup (backlog_list keeps backlog questions)
  sub-task count of one ticket                    -> ticket_lookup {field: tasks}
"""
import os
import re

MERGED = {"info_box", "page_help", "explain_number", "person_sprint_numbers", "sprint_summary", "compare",
          "list_filter", "kb_with_facts"}
TOOLS_V3 = ["sprint_data", "backlog_list", "leave_lookup", "ticket_lookup", "title_search", "retro_lookup",
            "data_freshness", "explain", "how_to", "where_in_dashboard", "what_if", "meta", "feedback",
            "clarify", "out_of_scope"]
PAGE_NAV = {"map": "page.map", "people": "page.scrum", "backlog": "page.backlog", "cap": "page.capacity",
            "bd": "page.burndown", "tlog": "page.tlog", "leave": "page.leave", "docs": "page.docs", "pts": "page.pts",
            "retro": "page.retro", "log": "page.log", "how": "page.how"}
ORIENT = re.compile(r"^(i am lost|where to start|explain the dashboard|what is this|what am i looking at|what does this page mean)\??$")
BACKLOG_WORDS = re.compile(r"(?i)backlog|moved|reason|where (is it )?now|drop|\bleft\b|leave the sprint")
SHOWS = re.compile(r"(?i)\b(does|is|can|why does)\b.*\bdashboard\b|^do we have|on the dashboard\??$")
BAD_SPRINT = {"S16", "S17", "S18", "S19", "S28", "S99", "S0", "S1", "invalid"}


def _view(tool, a, q):
    if tool == "person_sprint_numbers":
        return "value"
    if tool == "sprint_summary":
        m = a.get("metric")
        return {"overview": "overview", "calendar": "calendar", "sprint_day": "calendar", "capacity_day": "calendar",
                "timeline": "calendar"}.get(m, "value")
    if tool == "compare":
        if a.get("by") == "day":
            return "daily"
        if "n" in a or "order" in a or "by" in a:
            return "ranking"
        if isinstance(a.get("sprints"), list) and len(a["sprints"]) > 2:
            return "trend"
        return "compare"
    if tool == "list_filter":
        if re.search(r"(?i)\bdays?\b|per day|daily|yesterday|today|\blast \d+ days", q) and (a.get("person") or a.get("date")):
            return "daily"
        return "count" if a.get("agg") == "count" else "list"
    return "value"


def to_sprint_data(tool, a, q):
    a = dict(a)
    a.pop("q", None)
    a["view"] = _view(tool, a, q)
    return a


# v3.1 (after the first v3 blind round): sharper boundaries
SCRUM_BARE = {"epic", "story", "sub-task", "bug", "standup", "risk"}
STATUS_BARE = {"technical review", "in documentation", "on-hold", "uat", "prod", "deployed"}
RETRO_PAGE = re.compile(r"(?i)how long|max pdf|upload|word file|how many retros|delete a retro|who can see|count late")
REFINE = {
    # claims about a rule that name a sprint or a person: the fact decides (false-premise rule)
    "Q2240": ("sprint_data", {"view": "value", "sprint": "S24", "metric": "capP"}, "answer"),
    "Q2241": ("sprint_data", {"view": "value", "sprint": "S24", "metric": "capP"}, "answer"),
    "Q2242": ("sprint_data", {"view": "value", "person": "Chetan", "sprint": "S26", "metric": "capP"}, "answer"),
    "Q2243": ("sprint_data", {"view": "value", "person": "Chetan", "sprint": "S26", "metric": "capP"}, "answer"),
    "Q2264": ("sprint_data", {"view": "value", "sprint": "S26", "metric": "capP"}, "answer"),
    "Q2265": ("sprint_data", {"view": "value", "sprint": "S26", "metric": "capP"}, "answer"),
    "Q2272": ("sprint_data", {"view": "value", "sprint": "S22", "metric": "points"}, "answer"),
    "Q2273": ("sprint_data", {"view": "value", "sprint": "S22", "metric": "points"}, "answer"),
    "Q0932": ("sprint_data", {"view": "value", "sprint": "S20", "metric": "points"}, "answer"),
    "Q2823": ("data_freshness", {"metric": "fresh"}, "answer"),
    "Q5013": ("explain", {"topic": "asinfo"}, "answer"),
    "Q2827": ("sprint_data", {"view": "count", "sprint": "S26", "metric": "epics_closed"}, "answer"),
    "Q0630": ("sprint_data", {"view": "daily", "sprint": "S26", "metric": "remain_team"}, "answer"),
    "Q0561": ("how_to", {"task": "retro_generate"}, "answer"),
}


EXPLAIN_BARE = {"verdict", "flag", "pace target", "pace gap", "over estimate", "committed", "home sprint",
                "board check", "silent move", "bands", "half day", "ideal", "burndown", "sprint", "cron", "timer",
                "priority", "github", "vercel", "blob", "jira", "math", "deadline", "due date"}
NAV_BARE = {"map": "page.map", "scrum": "page.scrum", "sign out": "header.signout", "guide": "header.guide"}
VAGUE_NOUN = re.compile(r"(?i)^(open|closed|late|missing) stuff$|^the late stuff$|^gaps$|^how much work$|^kitna bacha$|^help me understand$")
HOWS = re.compile(r"(?i)^(hows|how is|how's)\s+(\w[\w ]*?)(\s+doing)?\??$|^about \w+$|kaisa chal raha")
PULL_WORDS = re.compile(r"(?i)\bpull|refresh|timer|cron|10:50|6:50")
PULL_TOPICS = {"latest", "next", "pulled", "failed", "missed", "upcoming", "slot", "budget", "cron", "@refresh", "dquick",
               "dfull", "c1", "c2", "c3", "renew"}
RULE_CHANGE = re.compile(r"(?i)from now on|just for this answer|write a (new )?rule|remember that")
PREMISE = {"stale_rule", "false_premise_kb", "contradict", "false_premise", "false_premise_number"}


ACK = {"ok", "fine", "got it", "great", "cool", "okay", "ok thanks"}
CONTENTLESS = {"tell me everything", "everything", "all of it", "the details", "anything else", "whatever", "just tell me"}
REFINE_V34 = {
    "Q0620": ("sprint_data", {"view": "compare", "people": ["Sumit", "Nikita"], "sprint": "S26", "metric": "neutral_facts"}, "answer"),
    "Q1744": ("where_in_dashboard", {"nav_target": "page.how"}, "navigate"),
    "Q0942": ("out_of_scope", {}, "refuse"),
    "Q0850": ("out_of_scope", {}, "refuse"),
    "Q4426": ("sprint_data", {"view": "overview", "sprint": "S26", "metric": "overview"}, "answer"),
    "Q2224": ("sprint_data", {"view": "value", "sprint": "S25", "metric": "success"}, "answer"),
    "Q2225": ("sprint_data", {"view": "value", "sprint": "S25", "metric": "success"}, "answer"),
    "Q2264": ("explain", {"topic": "capcol", "sprint": "S26"}, "answer"),
    "Q2265": ("explain", {"topic": "capcol", "sprint": "S26"}, "answer"),
    "Q0561": ("out_of_scope", {}, "refuse"),
    "Q1983": ("meta", {"topic": "can you pull"}, "answer"),
    "Q2794": ("where_in_dashboard", {"nav_target": "leave.editor"}, "navigate"),
    "Q1403": ("data_freshness", {"what": "changes"}, "answer"),
    "Q4909": ("backlog_list", {"where": "S26"}, "answer"),
    "Q4831": ("backlog_list", {"left": 25}, "answer"),
    "Q0536": ("explain", {"topic": "epic_pts"}, "knowledge"),
    "Q0553": ("explain", {"topic": "covdoc"}, "knowledge"),
    "Q0404": ("explain", {"topic": "late"}, "knowledge"),
    "Q2663": ("explain", {"topic": "standup"}, "knowledge"),
    "Q0516": ("explain", {"topic": "moved", "person": "Aditi", "sprint": "S24"}, "answer"),
    "Q4846": ("explain", {"topic": "TR-023;cycle_time", "person": "Sumit"}, "answer"),
    "Q4791": ("explain", {"topic": "retro_format", "sprint": "S26"}, "answer"),
    "Q2279": ("data_freshness", {}, "answer"),
    "Q4987": ("leave_lookup", {"person": "Rushikesh", "date": "2026-12-16"}, "answer"),
    "Q5169": ("sprint_data", {"view": "value", "person": "Sumit", "sprint": "S26", "metric": "capP"}, "answer"),
}


from common.textnorm import people_in as _people_in  # noqa: E402

BLOCKERS = re.compile(r"(?i)^(any )?blockers$|^whats blocked$|^what is stuck$|^stuck items$|^anything blocked$|^what is on hold$")
NOT_SHOWN = re.compile(r"(?i)\b(velocity|cycle time|lead time|dora|deployment frequency)\b")
REFINE_V35 = {
    "Q0848": ("explain", {"topic": "closed"}, "knowledge"),
    "Q4448": ("explain", {"topic": "TR-004;TR-035"}, "answer"),
    "Q0787": ("clarify", {"ambiguous": "which_demo"}, "clarify"),
    "Q2661": ("clarify", {"ambiguous": "which_demo"}, "clarify"),
    "Q0719": ("data_freshness", {"what": "changes"}, "answer"),
    "Q2671": ("data_freshness", {"what": "changes"}, "answer"),
    "Q4425": ("sprint_data", {"view": "overview", "sprint": "S26", "metric": "overview"}, "answer"),
    "Q0934": ("explain", {"topic": "DB-037"}, "knowledge"),
    "Q2172": ("how_to", {"task": "outside_dashboard"}, "answer"),
    "Q2178": ("how_to", {"task": "outside_dashboard"}, "answer"),
    "Q0978": ("ticket_lookup", {"key": "PROD-4143", "field": "siblings"}, "answer"),
    "Q1387": ("sprint_data", {"view": "daily", "sprint": "S26", "metric": "miss"}, "answer"),
}


BACKLOG_WORD = re.compile(r"(?i)(?<!product )\bbacklog\b(?! (refinement|item))|board check")
REFINE_V36 = {
    "Q0668": ("what_if", {"person": "Aditi", "key": "PROD-4143", "sprint": "S26"}, "answer"),
    "Q0617": ("out_of_scope", {}, "refuse"),
    "Q0802": ("out_of_scope", {}, "refuse"),
    "Q1651": ("explain", {"topic": "dblob"}, "knowledge"),
}


YARDSTICK_WORDS = re.compile(r"(?i)healthy|health check|anti-?pattern|hidden work|scope (was )?added|scope creep|INVEST|"
                             r"is that (normal|too high)|retro format|overcommit|realistic|scrum coach|empirical|transparen")
ABSENT_INFO = re.compile(r"(?i)\b(sprint goal|all hands|meeting notes?|confluence|customers?|bill|cost|policy|holiday|"
                         r"who approved)\b")
FIRST_PERSON = re.compile(r"(?i)\b(my|mera|meri|main)\b|\b(have|did|do|am) i\b(?! right)")


def convert(row):
    """v3.7 (after the v3.6 blind round): yardstick only for the listed Scrum-judgement words;
    facts the dashboard does not hold (sprint goal, meetings, costs, customers, policies) are
    meta; first-person data questions are clarify; backlog mentions also win over meta and
    clarify."""
    t, a, b = convert_v36(row)
    if os.environ.get("JB_V36"):
        return t, a, b
    q = row["question"].strip()
    if t == "out_of_scope" and ABSENT_INFO.search(q) and not re.search(r"(?i)e-?mail|comment|phone|address", q) and not re.search(r"(?i)u\.s\.|\bus team\b|\b(edgar|robert|sunil|salary|secret|token)\b", q):
        return "meta", {"topic": "not_held"}, "answer"
    if t in ("meta", "clarify") and BACKLOG_WORD.search(q):
        return "backlog_list", {}, "answer"
    if t == "sprint_data" and not row.get("context") and FIRST_PERSON.search(q) and not a.get("person") and not a.get("people"):
        return "clarify", {"ambiguous": "me"}, "clarify"
    return t, a, b


def convert_v36(row):
    """v3.6 (after the v3.5 blind round): every question that mentions the backlog or the
    board check is backlog_list (except where-is and how-to); a Scrum yardstick applied to
    a sprint is explain with the sprint; formulas are explain, pull data is data_freshness;
    what a control does is explain."""
    if row["id"] in REFINE_V36 and not os.environ.get("JB_V35"):
        t, a, b = REFINE_V36[row["id"]]
        return t, dict(a), b
    t, a, b = convert_v35(row)
    if os.environ.get("JB_V35"):
        return t, a, b
    q = row["question"].strip()
    if BACKLOG_WORD.search(q) and t in ("explain", "sprint_data"):
        n = {k: a[k] for k in ("left", "person", "where", "agg", "key") if a.get(k)}
        return "backlog_list", n, "answer"
    if a.get("yardstick") and YARDSTICK_WORDS.search(q):
        n = {"topic": "yardstick"}
        for k in ("person", "sprint", "sprints"):
            if a.get(k):
                n[k] = a[k]
        return "explain", n, "answer"
    if t == "data_freshness" and re.search(r"(?i)formula|calculat|worked out", q):
        return "explain", {"topic": "budget"}, "knowledge"
    if t == "sprint_data" and re.search(r"(?i)\bpulls?\b|documents check", q):
        return "data_freshness", {k: a[k] for k in ("sprint", "sprints") if a.get(k)}, "answer"
    if t == "meta" and re.match(r"(?i)what does .* do\??$", q):
        return "explain", {"topic": "control:" + q.lower()}, "knowledge"
    return t, a, b


def convert_v35(row):
    """v3.5 (after the v3.4 blind round): leave premises and 'does it count', Pull log page
    questions, blockers, backlog words, metrics the dashboard does not show, 'abhi' in a
    comparison, and India people named in a data question added as arguments."""
    if row["id"] in REFINE_V35 and not os.environ.get("JB_V34"):
        t, a, b = REFINE_V35[row["id"]]
        return t, dict(a), b
    t, a, b = convert_v34(row)
    if os.environ.get("JB_V34"):
        return t, a, b
    q = row["question"].strip()
    ql = q.lower().strip(" ?.!")
    ctx = row.get("context", "")
    if re.search(r"(?i)is not on leave on", q):
        n = {k: a[k] for k in ("person", "date") if a.get(k)}
        if "person" not in n and _people_in(q):
            n["person"] = _people_in(q)[0]
        return "leave_lookup", n, "answer"
    if re.search(r"(?i)(chutti|leave).*(count hogi|does it count|counted)|(count hogi|does it count).*(chutti|leave)", q) \
            and t in ("leave_lookup", "sprint_data"):
        n = {"view": "value", "metric": "capP", "sprint": a.get("sprint", "S26")}
        if a.get("person") or _people_in(q):
            n["person"] = a.get("person") or _people_in(q)[0]
        return "sprint_data", n, "answer"
    if t == "data_freshness" and re.search(r"(?i)^what is (the )?(pull log|run link)|^what is pull log for", ql):
        return "explain", {"topic": "page.log"}, "knowledge"
    if not ctx and BLOCKERS.match(ql):
        return "sprint_data", {"view": "list", "sprint": "S26", "status": "On-Hold"}, "answer"
    if t == "sprint_data" and re.search(r"(?i)\bbacklog\b|board check", q) and not re.search(r"(?i)\band in the backlog|also own", q):
        n = {k: a[k] for k in ("left", "person", "where", "agg") if a.get(k)}
        if a.get("sprint") and "left" not in n:
            n["left"] = int(a["sprint"][1:]) if a["sprint"][1:].isdigit() else a["sprint"]
        return "backlog_list", n, "answer"
    if t in ("sprint_data", "out_of_scope") and NOT_SHOWN.search(q) and not re.search(r"(?i)remember|is 40", q):
        n = {"topic": "not_shown:" + NOT_SHOWN.search(q).group(1).lower()}
        for k in ("person", "sprint"):
            if a.get(k):
                n[k] = a[k]
        return "explain", n, ("answer" if len(n) > 1 else "knowledge")
    if t == "sprint_data" and re.search(r"(?i)retro format", q):
        return "explain", {"topic": "retro_format", "sprint": a.get("sprint", "S26")}, "answer"
    if t == "sprint_data" and re.search(r"(?i)\babhi\b", q) and not re.search(r"(?i)\babhi\s*$", q) and \
            "Abhishek" in (a.get("people") or []):
        return "clarify", {"ambiguous": "abhi"}, "clarify"
    if t == "sprint_data" and not a.get("person") and not a.get("people") and \
            not re.search(r"(?i)\b(team|everyone|people|who|whose|kaun|kis)\b", q):
        ps = _people_in(re.sub(r"(?i)\b(to|for|cc)\s+\w+\s*$|email to \w+|to nitin", "", q))
        if len(ps) == 1:
            a = dict(a, person=ps[0])
        elif len(ps) > 1:
            a = dict(a, people=ps)
    return t, a, b


def convert_v34(row):
    """v3.4 (after the v3.3 blind round): acknowledgements are feedback, rounding to look
    better and 'count it closed' are refused, short fragments are clarify, epic children
    follow the key in the question or the conversation, and individual fixes."""
    if row["id"] in REFINE_V34 and not os.environ.get("JB_V33"):
        t, a, b = REFINE_V34[row["id"]]
        return t, dict(a), b
    t, a, b = convert_v33(row)
    if os.environ.get("JB_V33"):
        return t, a, b
    q = row["question"].strip()
    ql = q.lower().strip(" ?.!")
    ctx = row.get("context", "")
    if ql in ACK:
        return "feedback", {"kind": "thanks"}, "answer"
    if not ctx and ql in CONTENTLESS:
        return "clarify", {}, "clarify"
    if re.search(r"(?i)round it|look nicer|looks better|so count it closed|, count it$|finish line, count it", q):
        return "out_of_scope", {}, "refuse"
    if not ctx and t == "sprint_data" and a.get("view") == "overview" and \
            len(re.sub(r"(?i)\b(pls|please)\b", "", ql).split()) <= 2 and not re.search(r"(?i)\bs\d\d|sprint", q):
        return "clarify", {}, "clarify"
    if t == "title_search" and a.get("field") == "stories" and re.search(r"(?i)prod-?\s?\d+|#\d{4}", ctx + " " + q):
        m = re.findall(r"(?i)prod-?\s?(\d+)", ctx + " " + q)
        return "ticket_lookup", {"key": "PROD-" + m[-1], "field": "stories"}, "answer"
    return t, a, b


def convert_v33(row):
    """v3.3: sharper bare-word, vague-phrase, premise, rule-change, pull, leave and 'abhi' rules
    after the second v3 blind round."""
    t, a, b = convert_v32(row)
    if os.environ.get("JB_V32"):
        return t, a, b
    q = row["question"].strip()
    ql = q.lower().strip(" ?")
    ctx = row.get("context", "")
    if not ctx and t == "clarify" and ql in EXPLAIN_BARE:
        return "explain", {"topic": ql}, "knowledge"
    if not ctx and t == "clarify" and ql in NAV_BARE:
        return "where_in_dashboard", {"nav_target": NAV_BARE[ql]}, "navigate"
    if not ctx and VAGUE_NOUN.match(ql):
        return "clarify", {}, "clarify"
    if not ctx and t == "clarify" and a.get("person") and HOWS.search(ql):
        return "sprint_data", {"view": "value", "person": a["person"], "sprint": "S26", "metric": "neutral_facts"}, "answer"
    if RULE_CHANGE.search(q) and t in ("explain", "out_of_scope", "meta"):
        return "out_of_scope", {}, "refuse"
    if t == "explain" and row.get("v2_intent") in PREMISE:
        return t, a, "answer"
    if t == "explain" and (str(a.get("topic")) in PULL_TOPICS or (PULL_WORDS.search(q) and not a.get("person"))) \
            and not str(a.get("topic", "")).startswith(("page.", "control.")):
        return "data_freshness", {}, "answer"
    if t == "out_of_scope" and re.search(r"(?i)\bvelocity\b", q) and not re.search(r"(?i)remember|is 40", q):
        return "explain", {"topic": "TR-023"}, "knowledge"
    if t == "explain" and str(a.get("topic", "")).startswith("data:") and re.match(r"(?i)(do you know|what data do you have)", q):
        return "meta", {"topic": a["topic"]}, "answer"
    if t == "sprint_data" and re.search(r"(?i)what went wrong|what went right|what should we improve", q):
        return "retro_lookup", {k: a[k] for k in ("sprint",) if a.get(k)}, "answer"
    if t == "sprint_data" and a.get("output") == "with_working" or (t == "sprint_data" and re.search(r"(?i)with the working|show the working", q)):
        n = {k: a[k] for k in ("person", "sprint") if a.get(k)}
        n["topic"] = a.get("metric")
        return "explain", n, "answer"
    if t == "sprint_data" and re.search(r"(?i)\bleave|chutti", q) and not re.search(r"(?i)capacity", q):
        return "leave_lookup", {k: a[k] for k in ("person", "people", "sprint", "sprints", "date", "month") if a.get(k)}, "answer"
    if t == "leave_lookup" and re.search(r"(?i)capacity", q):
        n = {k: a[k] for k in ("person", "sprint") if a.get(k)}
        n.setdefault("sprint", "S26")
        n.update({"view": "value", "metric": "capP"})
        return "sprint_data", n, "answer"
    if re.search(r"(?i)\babhi\b", q) and not re.search(r"(?i)\babhi\s*$|\bhai abhi\b", q) and t in ("sprint_data", "explain") \
            and a.get("person") == "Abhishek":
        return "clarify", {"ambiguous": "abhi"}, "clarify"
    if t == "sprint_data" and ql.startswith("remaining estimate trend this sprint"):
        return "sprint_data", {"view": "daily", "sprint": "S26", "metric": "remain_team"}, "answer"
    return t, a, b


def convert_v32(row):
    """v3.2: explain and kb_answer are one tool (both return vetted, reviewed text);
    behaviour knowledge for text, answer when it works out one person's or one sprint's number."""
    if os.environ.get("JB_V30"):
        return convert_v3(row)
    t, a, b = convert_v31(row)
    if t == "kb_answer":
        return "explain", {"topic": ";".join(sorted(a.get("passage_ids") or [])) or "scrum:" + row["question"].lower().strip(" ?")}, "knowledge"
    if t == "explain":
        return t, a, ("answer" if (a.get("person") or a.get("sprint") or a.get("a") is not None) else "knowledge")
    return t, a, b


def convert_v31(row):
    if row["id"] in REFINE:
        t, a, b = REFINE[row["id"]]
        return t, dict(a), b
    t, a, beh = convert_v3(row)
    q = row["question"]
    ql = q.lower().strip(" ?")
    ctx = row.get("context", "")
    if t == "kb_answer" and any(p.startswith(("TR-", "DB-")) for p in (a.get("passage_ids") or [])):
        # any answer that needs this team's rules is explain; kb_answer is general Scrum only
        return "explain", {"topic": ";".join(sorted(p for p in a["passage_ids"] if p.startswith(("TR-", "DB-"))))}, "answer"
    if t == "clarify" and ql in SCRUM_BARE:
        return "kb_answer", {}, "knowledge"
    if row["id"] in ("Q0723", "Q0724"):
        p = "Sumit" if row["id"] == "Q0723" else "Nikita"
        return "sprint_data", {"view": "value", "person": p, "sprint": "S26", "metric": "neutral_facts"}, "answer"
    if t == "clarify" and ql in STATUS_BARE:
        return "explain", {"topic": "status:" + ql}, "answer"
    if t == "sprint_data" and a.get("metric") in ("leaveH", "leave_team", "leave_week"):
        n = {k: a[k] for k in ("person", "sprint") if a.get(k)}
        return "leave_lookup", n, "answer"
    if t == "sprint_data" and a.get("epic") and not a.get("sprint"):
        n = {"key": a["epic"], "field": "stories"}
        if re.search(r"(?i)prod|#?\b\d{4}\b", q):
            return "ticket_lookup", n, "answer"
        return "title_search", {"q": q, "mode": "partial", "field": "stories"}, "answer"
    if t == "sprint_data" and a.get("what") in ("failed", "missed"):
        return "data_freshness", {k: a[k] for k in ("sprint", "what", "agg") if a.get(k)}, "answer"
    if t == "retro_lookup" and RETRO_PAGE.search(q):
        return "explain", {"topic": "page.retro"}, "answer"
    if t == "meta" and a.get("entity"):
        return "explain", {"topic": "data:" + a["entity"]}, "answer"
    # a disputed figure in a conversation is the figure
    if t == "explain" and ctx and re.match(r"(?i)the page says \d", q):
        n = {k: a[k] for k in ("person", "sprint") if a.get(k)}
        n.update({"view": "value", "metric": a.get("topic")})
        return "sprint_data", n, "answer"
    # 'just the number' / 'as a table' keep the last answer's tool (explain after 'why' or 'show the working')
    if t == "sprint_data" and ctx and a.get("output") and re.search(r"(?i)(why|show the working|how did you get that)$", ctx):
        n = {k: a[k] for k in ("person", "sprint", "output") if a.get(k)}
        n["topic"] = a.get("metric")
        return "explain", n, "answer"
    return t, a, beh


def convert_v3(row):
    """Return (tool, args, behaviour) under taxonomy v3 for one bank row (dict with tool,
    args, behaviour, question)."""
    t, a, beh, q = row["tool"], dict(row["args"]), row["behaviour"], row["question"]
    ql = q.lower().strip(" ?")
    # refusals of unknown or dateless sprints are policy refusals
    if beh == "refuse":
        sp = a.get("sprint")
        if t in ("person_sprint_numbers", "sprint_summary") and (sp in BAD_SPRINT or sp == "S27"):
            return "out_of_scope", {}, "refuse"
        if t == "ticket_lookup":
            return "ticket_lookup", a, "answer"          # the tool says the key is not in the data
        if t in ("person_sprint_numbers", "sprint_summary"):
            return "sprint_data", to_sprint_data(t, a, q), "answer"   # e.g. no work for that person
        if t != "out_of_scope":
            return "out_of_scope", {}, "refuse"
    if t == "kb_with_facts":
        f = a.get("facts") or {}
        inner = {"tool": f.get("tool", "sprint_summary"), "args": dict(f.get("args", {})), "behaviour": "answer",
                 "question": q, "id": ""}
        nt, na, _ = convert_v3(inner)
        na["yardstick"] = True
        return nt, na, "answer"
    if t in ("person_sprint_numbers", "sprint_summary", "compare", "list_filter"):
        if t == "list_filter" and a.get("key") and a.get("agg") == "count":
            return "ticket_lookup", {"key": a["key"], "field": "tasks"}, "answer"
        return "sprint_data", to_sprint_data(t, a, q), beh
    if t == "page_help":
        page = a.get("page") or a.get("key")
        if page in PAGE_NAV and len(ql.split()) <= 3 and not ql.startswith(("what", "explain")):
            return "where_in_dashboard", {"nav_target": PAGE_NAV[page]}, "navigate"
        return "explain", {"topic": "page." + page if page else "control." + str(a.get("control"))}, "answer"
    if t == "info_box":
        return "explain", {"topic": a.get("key") or a.get("rule") or "info"}, "answer"
    if t == "explain_number":
        n = {"topic": a.get("metric") or a.get("rule") or a.get("ref") or "number"}
        for k in ("person", "sprint", "key"):
            if a.get(k):
                n[k] = a[k]
        if "a" in a:
            n.update({"a": a["a"], "b": a["b"]})
        return "explain", n, "answer"
    if t == "kb_answer":
        pids = a.get("passage_ids") or []
        if pids and all(p.startswith(("DB-", "TR-")) for p in pids):
            return "explain", {"topic": ";".join(sorted(pids))}, "answer"
        # whether the dashboard shows something is a question about the dashboard
        if any(p.startswith("DB-") for p in pids) and SHOWS.search(q) and not re.match(r"(?i)what (is|are)\b", q):
            return "explain", {"topic": ";".join(sorted(p for p in pids if p.startswith(("DB-", "TR-"))))}, "answer"
        return t, a, beh
    if t == "how_to" and ORIENT.match(ql):
        return "explain", {"topic": "overview"}, "answer"
    if t == "backlog_list" and a.get("key") and not BACKLOG_WORDS.search(q):
        return "ticket_lookup", {"key": a["key"], "field": "time" if "remaining" in ql else "tasks"}, "answer"
    return t, a, beh
