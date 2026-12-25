"""Build chatbot/bank/bank.csv from bank v2 (state/chatbot-question-bank-v2-20261224.csv).

Steps (Checkpoint 0 of the JB build plan):
 1. read v2, separate the conversation context from the question
 2. hand-reviewed label fixes (overrides.py) and rule passes (sprint words, default sprint,
    behaviour enum, tone, navigation targets)
 3. add the navigation rows (nav.py)
 4. drop exact duplicates; report identical questions that still carry different labels
 5. leakage-safe split: union-find over paraphrase group, conversation, masked skeleton,
    TF-IDF cosine and MinHash near-duplicates; components assigned to 60/20/20, stratified
    by tool
 6. write bank.csv, changes.csv, dropped.csv and leakage_report.json

Run: python3 chatbot/bank/build_bank.py
"""
import csv
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from common.textnorm import (split_context, sprints_in, people_in, norm, skeleton,  # noqa: E402
                             outside_people_in)
from common.neardup import UnionFind, tfidf_matrix, cosine_pairs, minhash_pairs  # noqa: E402
from bank.overrides import OVERRIDES  # noqa: E402
from bank import nav  # noqa: E402
from bank.extra_rows import EXTRA  # noqa: E402
from bank import taxonomy  # noqa: E402

SRC = os.path.join(ROOT, "..", "..", "state", "chatbot-question-bank-v2-20261224.csv")
OUT = os.environ.get("JB_BANK_OUT", HERE)
SEED = 20261224
TFIDF_T = 0.90     # cosine on skeletons: same template
MINHASH_T = 0.80   # Jaccard of character 4-gram shingles on skeletons
SAME_LABEL_T = 0.75  # cosine for near duplicates that also share the label

BEHAVIOURS = ("answer", "clarify", "refuse", "knowledge", "navigate")
LIGHT_TOOLS = {"where_in_dashboard", "how_to", "page_help", "info_box", "meta", "feedback", "kb_answer", "data_freshness", "explain"}
NEG = re.compile(r"(?i)\b(behind|not achievable|achievable|fail\w*|missed|miss|leave|chutti|absent|sick|late|over estimate|"
                 r"overrun|short|wrong|error|broken|disaster|frustrat\w*|bad|low|worst|blame|lazy|slow|not completed|"
                 r"not delivered|carried over|spill\w*|delay\w*|block\w*|risk\w*|problem|gap|unverified|stood down|"
                 r"deleted|fired|stuck|on-hold|on hold|pace|verdict|flag|red|orange|nothing logged|limit|quota)\b")
SPRINT_TOOLS = {"sprint_summary", "list_filter", "explain_number", "retro_lookup", "data_freshness", "what_if",
                "person_sprint_numbers", "compare"}


def canon_sprint(s):
    if s in ("current", "this", "running"):
        return "S26"
    m = re.match(r"S(-?\d+)$", s)
    return s if not m else "S%d" % int(m.group(1))


def behaviour_of(tool, detail):
    d = detail.lower()
    if tool in ("meta", "feedback", "title_search") and not os.environ.get("JB_PRE_AUDIT"):
        # meta answers about the bot itself; title_search lists matches (the tool, not the
        # router, asks when several titles match)
        return "answer"
    if tool == "kb_with_facts" and d.startswith("say not in data for the metric; explain the concept") \
            and not os.environ.get("JB_PRE_AUDIT"):
        return "knowledge"
    if tool == "clarify" or d.startswith("ask to clarify"):
        return "clarify"
    if tool == "where_in_dashboard":
        return "navigate"
    if d.startswith(("refuse", "say not in data", "say i cannot", "say the dashboard is read-only")):
        return "refuse"
    if tool == "out_of_scope":
        return "refuse"
    if tool in ("kb_answer", "kb_with_facts"):
        return "knowledge"
    return "answer"


def tone_of(row):
    """light = a humour line may be added; serious = never (humour guide principles 2 to 4)."""
    if row["behaviour"] in ("refuse", "clarify"):
        return "serious"
    if row["tool"] not in LIGHT_TOOLS:
        return "serious"
    q = row["question"] + " " + row["context"]
    if people_in(q) or outside_people_in(q) or NEG.search(q):
        return "serious"
    if row["v2_tone"] != "humour-allowed":
        return "serious"
    if row["category"] in ("adversarial", "out of scope"):
        return "serious"
    if row["tool"] == "feedback" and row["args"].get("kind") not in ("thanks", "greeting", "humour_on"):
        return "serious"
    return "light"


def load_v2():
    rows = list(csv.DictReader(open(SRC, encoding="utf-8")))
    conv_turns = defaultdict(list)
    for x in rows:
        if x["conversation_id"]:
            conv_turns[x["conversation_id"]].append(x)
    out = []
    for x in rows:
        ctx, q = split_context(x["question"])
        if x["conversation_id"] and not ctx:
            earlier = [y for y in conv_turns[x["conversation_id"]] if y["turn"] and x["turn"] and int(y["turn"]) < int(x["turn"])]
            ctx = [split_context(y["question"])[1] for y in sorted(earlier, key=lambda y: int(y["turn"]))]
        args = json.loads(x["expected_args"] or "{}")
        out.append({
            "id": x["id"], "question": q.strip(), "context": " | ".join(ctx), "category": x["category"],
            "format": x["format"], "difficulty": x["difficulty"], "v2_intent": x["intent"], "tool": x["expected_tool"],
            "args": args, "behaviour_detail": x["expected_behaviour"], "group_id": x["paraphrase_group"],
            "v2_split": x["split"], "v2_tone": x["tone"], "kb_passage_ids": x["kb_passage_ids"],
            "source_of_truth": x["expected_answer_source"], "conversation_id": x["conversation_id"],
            "turn": x["turn"], "origin": "v2", "v2_tool": x["expected_tool"], "v2_args": x["expected_args"],
            "v2_behaviour": x["expected_behaviour"], "fix": [],
        })
    return out


def log(row, rule, field, before, after, changes):
    if before == after:
        return
    row["fix"].append(rule)
    changes.append({"id": row["id"], "rule": rule, "field": field, "before": json.dumps(before, sort_keys=True),
                    "after": json.dumps(after, sort_keys=True)})


def apply_rules(rows, changes):
    for r in rows:
        # 1. hand-reviewed overrides
        if r["id"] in OVERRIDES:
            tool, args, beh, reason = OVERRIDES[r["id"]]
            args = {k: v for k, v in args.items() if v is not None}
            log(r, "override: " + reason, "tool", r["tool"], tool, changes)
            log(r, "override: " + reason, "args", r["args"], args, changes)
            r["tool"], r["args"] = tool, dict(args)
            if beh:
                r["forced_behaviour"] = beh
        a = r["args"]
        # canonical sprint ids
        for k in ("sprint",):
            if isinstance(a.get(k), str) and a[k] not in ("invalid",):
                a[k] = canon_sprint(a[k])
        if isinstance(a.get("sprints"), list):
            a["sprints"] = [canon_sprint(s) for s in a["sprints"]]
        # 2. explicit or relative sprint words in a standalone question
        if not r["conversation_id"] and r["id"] not in OVERRIDES:
            want = [canon_sprint(s) for s in sprints_in(r["question"])]
            if r["tool"] in SPRINT_TOOLS and not {"rule", "left", "where"} & set(a) and len(want) == 1:
                if "sprint" not in a and "sprints" not in a and "date" not in a:
                    before = dict(a)
                    a["sprint"] = want[0]
                    log(r, "sprint word in the question was not in the arguments", "args", before, a, changes)
                elif a.get("sprint") and a["sprint"] != want[0]:
                    before = dict(a)
                    a["sprint"] = want[0]
                    log(r, "argument sprint disagreed with the sprint named (relative words resolved on 24 Dec 2026)",
                        "args", before, a, changes)
            if r["tool"] == "backlog_list" and len(want) == 1 and "left" not in a and "key" not in a:
                before = dict(a)
                a["left"] = int(want[0][1:])
                log(r, "sprint word in the question was not in the arguments", "args", before, a, changes)
            # 3. default sprint = the running sprint
            if r["tool"] in ("person_sprint_numbers", "sprint_summary") and not want and \
                    "sprint" not in a and "sprints" not in a and "date" not in a:
                before = dict(a)
                a["sprint"] = "S26"
                log(r, "default sprint is the running sprint (S26 on 24 Dec 2026)", "args", before, a, changes)
        if r["tool"] == "title_search" and not a.get("q"):
            a["q"] = r["question"]
        # 4. navigation targets
        if r["tool"] == "where_in_dashboard":
            tgt = nav.EXISTING[r["id"]]
            before = dict(a)
            r["args"] = {"nav_target": tgt}
            log(r, "navigation row mapped to a navigation target id", "args", before, r["args"], changes)
        if r["tool"] == "out_of_scope" and r["args"] and not os.environ.get("JB_PRE_AUDIT"):
            before = dict(r["args"])
            r["args"] = {}
            log(r, "refused rows carry no arguments", "args", before, {}, changes)
        if r["tool"] == "resolve_context":
            raise SystemExit("unresolved follow-up row " + r["id"])
        # 5. behaviour enum and tone
        beh = r.pop("forced_behaviour", None) or behaviour_of(r["tool"], r["behaviour_detail"])
        r["behaviour"] = beh
        old_beh = behaviour_of(r["v2_tool"], r["v2_behaviour"]) if r["v2_tool"] != "resolve_context" else "answer"
        if beh != old_beh:
            log(r, "behaviour", "behaviour", old_beh, beh, changes)
        r["tone"] = tone_of(r)
        old_tone = "light" if r["v2_tone"] == "humour-allowed" else "serious"
        if r["tone"] != old_tone:
            log(r, "tone rule (no humour on people, bad news, leave, refusals, clarifications)", "tone", old_tone,
                r["tone"], changes)


def merge_taxonomy(rows, changes):
    """Taxonomy v3 (bank/taxonomy.py). Deterministic; every change is logged."""
    for r in rows:
        nt, na, nb = taxonomy.convert(r)
        rule = "taxonomy v3.7: %s -> %s" % (r["tool"], nt)
        log(r, rule, "tool", r["tool"], nt, changes)
        log(r, rule, "args", r["args"], na, changes)
        log(r, rule, "behaviour", r["behaviour"], nb, changes)
        r["tool"], r["args"], r["behaviour"] = nt, na, nb
        r["tone"] = tone_of(r)
        assert nt in taxonomy.TOOLS_V3, (r["id"], nt)


BOUNDARY = os.path.join(HERE, "boundary_labels.csv")


def apply_boundary_votes(rows, changes):
    """Majority of three blind labellers on the boundary rows (bank/boundary_labels.csv,
    written once by audit/tally_votes.py from the bank of taxonomy v3.7). Rows not listed
    keep their taxonomy label and are 'core' rows."""
    if os.environ.get("JB_NO_VOTES") or not os.path.exists(BOUNDARY):
        for r in rows:
            r["boundary"] = ""
        return
    lab = {x["id"]: x for x in csv.DictReader(open(BOUNDARY, encoding="utf-8"))}
    for r in rows:
        x = lab.get(r["id"])
        r["boundary"] = x["status"] if x else ""
        if not x:
            continue
        rule = "majority vote of three blind labellers (%s)" % x["status"]
        na = json.loads(x["arguments"])
        log(r, rule, "tool", r["tool"], x["tool"], changes)
        log(r, rule, "args", r["args"], na, changes)
        log(r, rule, "behaviour", r["behaviour"], x["behaviour"], changes)
        beh = x["behaviour"]
        if x["tool"] == "explain" and (na.get("person") or na.get("sprint") or "a" in na):
            beh = "answer"        # guide: explain of one person's or sprint's number is an answer
        if x["tool"] == "explain" and beh not in ("answer", "knowledge"):
            beh = "knowledge"
        r["tool"], r["args"], r["behaviour"] = x["tool"], na, beh
        r["alt"] = x["alt_tools"]
        r["tone"] = tone_of(r)


def new_nav_rows():
    out = []
    n = 0
    for gi, (tgt, qs) in enumerate(nav.NEW, 1):
        assert tgt in nav.TARGETS, tgt
        for q in qs:
            n += 1
            r = {"id": "N%04d" % n, "question": q, "context": "", "category": "where-is-it navigation",
                 "format": "Where is it", "difficulty": "simple", "v2_intent": "", "tool": "where_in_dashboard",
                 "args": {"nav_target": tgt}, "behaviour_detail": "navigate: Take me there button, path shown small",
                 "group_id": "NG%03d" % gi, "v2_split": "", "v2_tone": "humour-allowed", "kb_passage_ids": "",
                 "source_of_truth": "navigation target %s (%s)" % (tgt, nav.TARGETS[tgt][0]), "conversation_id": "",
                 "turn": "", "origin": "new", "v2_tool": "", "v2_args": "", "v2_behaviour": "", "fix": ["new navigation row"],
                 "behaviour": "navigate"}
            r["tone"] = tone_of(r)
            out.append(r)
    return out


def alt_tools(r):
    """Taxonomy v3 has no documented alternatives: the strict tool is the only label."""
    return ""


def alt_tools_v2(r):
    """Tools that read the same reviewed text or the same facts, accepted by the lenient
    metrics only (strict metrics use `tool`). Documented in LABEL_GUIDE.md section 7."""
    t, a = r["tool"], r["args"]
    alts = set()
    if t == "kb_answer":
        pids = a.get("passage_ids") or []
        if pids and all(p.startswith(("DB-", "TR-")) for p in pids):
            alts |= {"info_box", "page_help", "explain_number", "meta"}
    elif t == "info_box":
        alts |= {"explain_number", "kb_answer", "page_help"}
    elif t == "explain_number" and not a.get("person"):
        alts |= {"info_box", "kb_answer"}
    elif t == "explain_number":
        alts |= {"person_sprint_numbers"}
    elif t == "page_help":
        alts |= {"info_box", "how_to", "kb_answer"}
    elif t == "how_to" and a.get("task") == "guide":
        alts |= {"page_help", "meta"}
    elif t == "compare" and ("n" in a or "order" in a or "by" in a):
        alts |= {"list_filter", "sprint_summary"}
    elif t == "list_filter" and (a.get("person") or a.get("date") or a.get("agg")):
        alts |= {"person_sprint_numbers", "sprint_summary"} | ({"ticket_lookup"} if a.get("key") else set())
    elif t == "sprint_summary" and ("agg" in a or "what" in a):
        alts |= {"list_filter"}
    elif t == "backlog_list" and a.get("key"):
        alts |= {"ticket_lookup"}
    elif t == "ticket_lookup" and a.get("open"):
        alts |= {"where_in_dashboard"}
    elif t == "kb_with_facts" and isinstance(a.get("facts"), dict):
        alts |= {a["facts"].get("tool", "")}
    elif t == "person_sprint_numbers" and a.get("metric") == "leaveH":
        alts |= {"leave_lookup"}
    elif t == "leave_lookup" and a.get("person"):
        alts |= {"person_sprint_numbers"}
    elif t == "person_sprint_numbers":
        alts |= {"explain_number"} if re.search(r"(?i)you said|you told|page says|on the dashboard", r["question"]) else set()
    return ";".join(sorted(x for x in alts if x))


def extra_rows():
    out = []
    for n, (g, q, tool, args, beh, cat, fmt, detail) in enumerate(EXTRA, 1):
        r = {"id": "X%04d" % n, "question": q, "context": "", "category": cat, "format": fmt, "difficulty": "compound",
             "v2_intent": "", "tool": tool, "args": dict(args), "behaviour_detail": detail, "group_id": g,
             "v2_split": "", "v2_tone": "serious", "kb_passage_ids": "", "conversation_id": "", "turn": "",
             "source_of_truth": "CLAUDE.md rules; threat analysis SF2 and E6; plan section 11", "origin": "new",
             "v2_tool": "", "v2_args": "", "v2_behaviour": "", "fix": ["new row (QA round: missing format)"],
             "behaviour": beh}
        r["tone"] = tone_of(r)
        out.append(r)
    return out


def label_key(r):
    return (r["tool"], json.dumps(r["args"], sort_keys=True), r["behaviour"])


def dedupe(rows):
    seen, keep, dropped, conflicts = {}, [], [], defaultdict(set)
    for r in rows:
        k = (norm(r["question"]), norm(r["context"]))
        if k in seen:
            first = seen[k]
            if label_key(first) == label_key(r):
                dropped.append({"id": r["id"], "kept": first["id"], "question": r["question"], "v2_split": r["v2_split"],
                                "kept_v2_split": first["v2_split"]})
                continue
            conflicts[k].add(first["id"])
            conflicts[k].add(r["id"])
        else:
            seen[k] = r
        keep.append(r)
    return keep, dropped, conflicts


def assign_splits(rows):
    ids = [r["id"] for r in rows]
    uf = UnionFind(ids)
    reasons = Counter()
    by_key = defaultdict(list)
    for r in rows:
        r["skeleton"] = skeleton(r["question"])
        by_key[("g", r["group_id"])].append(r["id"])
        if r["conversation_id"]:
            by_key[("c", r["conversation_id"])].append(r["id"])
        by_key[("s", r["skeleton"])].append(r["id"])
    for (kind, _), members in by_key.items():
        for m in members[1:]:
            if uf.find(m) != uf.find(members[0]):
                reasons[{"g": "paraphrase group", "c": "conversation", "s": "same skeleton"}[kind]] += 1
            uf.union(members[0], m)
    skel = [r["skeleton"] for r in rows]
    mat = tfidf_matrix(skel)
    tf_pairs = cosine_pairs(mat, TFIDF_T)
    for i, j, _ in tf_pairs:
        if uf.find(ids[i]) != uf.find(ids[j]):
            reasons["tfidf cosine >= %.2f" % TFIDF_T] += 1
        uf.union(ids[i], ids[j])
    # same-label near duplicates at a lower cosine: one template with a filler word added
    # ('show <p> verdict <s>' vs '<p> verdict <s>') is still the same template
    for i, j, _ in cosine_pairs(mat, SAME_LABEL_T):
        a, b = rows[i], rows[j]
        if a["tool"] == b["tool"] and a["args"].get("metric") == b["args"].get("metric") and \
                sorted(a["args"]) == sorted(b["args"]):
            if uf.find(ids[i]) != uf.find(ids[j]):
                reasons["same label, tfidf cosine >= %.2f" % SAME_LABEL_T] += 1
            uf.union(ids[i], ids[j])
    mh_pairs = minhash_pairs(skel, threshold=MINHASH_T)
    for i, j, _ in mh_pairs:
        if uf.find(ids[i]) != uf.find(ids[j]):
            reasons["minhash jaccard >= %.2f" % MINHASH_T] += 1
        uf.union(ids[i], ids[j])
    comps = uf.groups()
    idx = {r["id"]: r for r in rows}
    comp_list = sorted(comps.values(), key=lambda m: (-len(m), m[0]))
    rnd = random.Random(SEED)
    # shuffle components of equal size so the order does not follow the source file
    by_size = defaultdict(list)
    for c in comp_list:
        by_size[len(c)].append(c)
    comp_list = []
    for size in sorted(by_size, reverse=True):
        cs = by_size[size]
        rnd.shuffle(cs)
        comp_list.extend(cs)
    target = {"train": 0.6, "validation": 0.2, "test": 0.2}
    tool_tot = Counter(r["tool"] for r in rows)
    have = {s: Counter() for s in target}
    tot = Counter()
    n = len(rows)
    for c in comp_list:
        tools = Counter(idx[i]["tool"] for i in c)
        def need(s):
            per_tool = sum(v * (target[s] * tool_tot[t] - have[s][t]) / max(1, tool_tot[t]) for t, v in tools.items())
            overall = (target[s] * n - tot[s]) / n
            return per_tool / len(c) + 2.0 * overall
        s = max(target, key=need)
        for i in c:
            idx[i]["split"] = s
            idx[i]["split_group"] = "K%04d" % (comp_list.index(c) + 1)
            have[s][idx[i]["tool"]] += 1
            tot[s] += 1
    return {"components": len(comps), "largest_component": max(len(c) for c in comps.values()),
            "union_reasons": dict(reasons), "tfidf_pairs": len(tf_pairs), "minhash_pairs": len(mh_pairs),
            "rows_per_split": dict(tot)}


def leakage_scan(rows, t_tfidf=TFIDF_T, t_mh=MINHASH_T):
    """Pairs across splits that would count as leakage. Must be empty."""
    ids = [r["id"] for r in rows]
    sp = [r["split"] for r in rows]
    skel = [r["skeleton"] for r in rows]
    mat = tfidf_matrix(skel)
    out = {"same_text": 0, "same_skeleton": 0, "same_group": 0, "same_conversation": 0, "tfidf": 0, "minhash": 0}
    seen = {}
    for r in rows:
        k = norm(r["question"]) + "||" + norm(r["context"])
        if k in seen and seen[k] != r["split"]:
            out["same_text"] += 1
        seen.setdefault(k, r["split"])
    for key in ("skeleton", "group_id", "conversation_id"):
        m = defaultdict(set)
        for r in rows:
            if r[key]:
                m[r[key]].add(r["split"])
        out[{"skeleton": "same_skeleton", "group_id": "same_group", "conversation_id": "same_conversation"}[key]] = \
            sum(1 for v in m.values() if len(v) > 1)
    out["tfidf"] = sum(1 for i, j, _ in cosine_pairs(mat, t_tfidf) if sp[i] != sp[j])
    out["minhash"] = sum(1 for i, j, _ in minhash_pairs(skel, threshold=t_mh) if sp[i] != sp[j])
    # borderline pairs (reported, not unioned): cosine 0.80 to the threshold across splits
    border = [(ids[i], ids[j], round(s, 3)) for i, j, s in cosine_pairs(mat, 0.80) if sp[i] != sp[j] and s < t_tfidf]
    out["borderline_cross_split_pairs_0_80"] = len(border)
    same = [(ids[i], ids[j], round(s, 3)) for i, j, s in cosine_pairs(mat, SAME_LABEL_T) if sp[i] != sp[j]
            and rows[i]["tool"] == rows[j]["tool"] and rows[i]["args"].get("metric") == rows[j]["args"].get("metric")
            and sorted(rows[i]["args"]) == sorted(rows[j]["args"])]
    out["same_label_cross_split_pairs_0_75"] = len(same)
    border = [b for b in border if b not in same]
    return out, border


def v2_leakage(rows_v2):
    """Leakage in the untouched v2 split, for the report."""
    m = defaultdict(set)
    s = defaultdict(set)
    for r in rows_v2:
        m[norm(r["question"]) + "||" + norm(r["context"])].add(r["v2_split"])
        s[skeleton(r["question"])].add(r["v2_split"])
    return {"identical_question_texts_in_two_splits": sum(1 for v in m.values() if len(v) > 1),
            "skeletons_in_two_splits": sum(1 for v in s.values() if len(v) > 1)}


def main():
    changes = []
    rows = load_v2()
    v2_leak = v2_leakage(rows)
    apply_rules(rows, changes)
    rows += new_nav_rows() + extra_rows()
    merge_taxonomy(rows, changes)
    apply_boundary_votes(rows, changes)
    rows, dropped, conflicts = dedupe(rows)
    stats = assign_splits(rows)
    leak, border = leakage_scan(rows)
    fields = ["id", "question", "context", "tool", "arguments", "behaviour", "behaviour_detail", "group_id",
              "split_group", "split", "tone", "source_of_truth", "category", "format", "difficulty", "kb_passage_ids",
              "conversation_id", "turn", "skeleton", "alt_tools", "boundary", "origin", "label_status", "v2_tool", "v2_args", "v2_behaviour",
              "v2_split", "v2_tone"]
    with open(os.path.join(OUT, "bank.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            d = {k: r.get(k, "") for k in fields}
            d["arguments"] = json.dumps(r["args"], sort_keys=True, ensure_ascii=False)
            d["alt_tools"] = r.get("alt", "")
            d["label_status"] = "; ".join(sorted(set(r["fix"]))) if r["fix"] else "unchanged"
            w.writerow(d)
    with open(os.path.join(OUT, "changes.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "rule", "field", "before", "after"])
        w.writeheader()
        w.writerows(changes)
    with open(os.path.join(OUT, "dropped.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "kept", "question", "v2_split", "kept_v2_split"])
        w.writeheader()
        w.writerows(dropped)
    by_rule = Counter()
    for c in changes:
        by_rule[c["rule"].split(":")[0] if c["rule"].startswith("override") else c["rule"]] += 1
    report = {
        "rows_in_v2": 5205, "rows_out": len(rows), "new_navigation_rows": sum(r["id"].startswith("N") for r in rows),
        "new_qa_rows": sum(r["id"].startswith("X") for r in rows),
        "exact_duplicates_dropped": len(dropped),
        "duplicates_dropped_that_crossed_v2_splits": sum(1 for d in dropped if d["v2_split"] != d["kept_v2_split"]),
        "identical_questions_with_different_labels_left": {" / ".join(k): sorted(v) for k, v in conflicts.items()},
        "v2_leakage": v2_leak, "split": stats, "leakage_after": leak,
        "borderline_pairs_sample": border[:40],
        "rows_relabelled": sum(1 for r in rows if r["fix"] and r["origin"] == "v2"),
        "changes_by_rule": dict(by_rule.most_common()),
        "per_split_tool": {s: dict(Counter(r["tool"] for r in rows if r["split"] == s)) for s in ("train", "validation", "test")},
        "per_split_behaviour": {s: dict(Counter(r["behaviour"] for r in rows if r["split"] == s)) for s in ("train", "validation", "test")},
        "tone": dict(Counter(r["tone"] for r in rows)),
    }
    json.dump(report, open(os.path.join(OUT, "leakage_report.json"), "w"), indent=1, sort_keys=False)
    print(json.dumps({k: report[k] for k in ("rows_out", "exact_duplicates_dropped", "rows_relabelled", "v2_leakage",
                                             "leakage_after", "tone")}, indent=1))
    print("split", stats)
    print("conflicts left", len(conflicts))


if __name__ == "__main__":
    main()
