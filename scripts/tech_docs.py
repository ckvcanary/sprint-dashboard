"""Technical documentation per user story and epic (stdlib only, runs in GitHub Actions).
Evidence = a file attachment, or a link to an artifact, Notion, Google Doc, Drive, Confluence, a PDF, a PPTX or a Markdown file, found in the attachments, the description,
the comments or the remote links of the ticket. Statuses: exists | via_epic | not_required | missing.
"Not required" in the description counts as not_required, unless an attachment or link was added later (then it is exists).
Links are never stored as found: a share key (claude.ai artifact ?sk=...) or any other token lives in the query string or fragment, and the data files are public.
Only a safe label is kept (safe_label): "claude.ai artifact" for an artifact link, scheme, host and path for any other link, the bare file name for an attachment.
Results are cached by the ticket's `updated` stamp, so a ticket that did not change costs no Jira call (remote links are re-read after REMOTE_TTL_H hours, because adding a link may not change `updated`)."""
import datetime as dt, re
from urllib.parse import urlsplit

DOC = re.compile(r"https?://[^\s)\]\"'<>]*(claude\.ai/artifact|notion\.so|notion\.site|docs\.google\.com|drive\.google\.com|atlassian\.net/wiki|\.pdf|\.pptx|\.md\b)[^\s)\]\"'<>]*", re.I)
NOT_REQ = re.compile(r"technical documentation[^\n]{0,40}not required|tech(nical)? doc[^\n]{0,30}not required", re.I)
DOC_EXT = {"pdf", "pptx", "docx", "doc", "md", "txt", "key", "vsdx", "drawio"}      # an attachment counts only as a document file: never png, webp, mp4, zip or xlsx (25 Dec 2026, from the Sprint 22 to 26 research)
SUB_EXT = {"pptx", "docx", "doc", "md"}      # on a SUB-TASK only these count: its pdfs are QA checklists and mail printouts, its xlsx files test matrices
QA_TITLE = re.compile(r"\b(qa|bug|bugs|test|tests|tracker)\b", re.I)      # a story or sub-task named like this holds bug lists and checklists, not a technical document
HEADS = r"(resources|dependency|dependencies|products targeted|value to canary|customer value|outcome|due date|what we deliver|technical documentation)"
REMOTE_TTL_H = 12
MAX_REMOTE_CALLS = 80
STATUSES = ("exists", "via_epic", "not_required", "missing")


URL = re.compile(r"https?://[^\s<>\"'()\[\]{}|\\^`]+", re.I)


def strip_url(u):
    """A link without its query string and fragment (where share keys and tokens live)."""
    return re.split(r"[?#]", u, 1)[0]


def strip_urls(text):
    """Every link in a piece of text without its query string and fragment."""
    return URL.sub(lambda m: strip_url(m.group(0)), text) if "://" in text else text


def safe_label(u):
    """What may be stored for one link or file name: 'claude.ai artifact' for an artifact link, scheme://host/path for any other link
    (no user name, password, query or fragment), a bare file name for an attachment."""
    u = str(u or "").strip()
    if re.match(r"https?://", u, re.I):
        try: p = urlsplit(u)
        except ValueError: return "link"
        host = (p.hostname or "").lower()
        if host.endswith("claude.ai") and "/artifact" in p.path: return "claude.ai artifact"
        return host or "link"      # the host only: for a shared document the path itself can be the access key (Google Docs, Notion, Drive)
    if u in ("claude.ai artifact", "link"): return u
    return strip_url(re.split(r"[\\/]", u)[-1])      # a file name: no folders, nothing after ? or #


def safe_names(names):
    out = []
    for n in names or []:
        if isinstance(n, str) and n:
            x = safe_label(n)
            if x and x not in out: out.append(x)
    return out


BLOCKS = {"paragraph", "heading", "listItem", "bulletList", "orderedList", "codeBlock", "blockquote", "tableRow", "rule"}


def adf_text(n):
    """The text of a Jira document. Paragraphs, headings and list items end with a newline, so a section heading and its answer can be told apart."""
    if isinstance(n, str): return n
    if not isinstance(n, dict): return ""
    out = n.get("text", "") if n.get("type") == "text" else ""
    for m in n.get("marks", []) or []:
        if m.get("type") == "link": out += " " + (m.get("attrs") or {}).get("href", "")
    if n.get("type") == "inlineCard": out += " " + (n.get("attrs") or {}).get("url", "")
    return out + " ".join(adf_text(c) for c in n.get("content", []) or []) + ("\n" if n.get("type") in BLOCKS else "")


def tech_section(text):
    """The lines under the 'Technical documentation' heading, up to the next section heading ('' when there is no such heading)."""
    lines = [l.strip() for l in (text or "").split("\n")]
    for i, l in enumerate(lines):
        m = re.match(r"^technical documentation\b[\s:.\-]*(.*)$", l, re.I)
        if not m: continue
        out = [m.group(1)] if m.group(1) else []
        for x in lines[i + 1:]:
            if not x: continue
            if re.match(r"^" + HEADS + r"\W*(:.*)?$", x, re.I): break
            out.append(x)
        return "\n".join(out)
    return ""


def says_not_required(text):
    """True only when the first line of the Technical documentation section starts with 'Not required' (not 'not required for the UI part', 'not required yet', 'not required for now')."""
    first = (tech_section(text).split("\n") or [""])[0]
    return bool(re.match(r"^\W*not required\b(?!\s+(?:yet\b|for\s+now\b|for\s+the\s+\w+\s+part\b))", first, re.I))


def doc_kind(url):
    """'document', 'artifact' or 'diagram' for a link that is a real document; None for everything else (forms, sheets, folders, pull requests, Jira pages, short links)."""
    try: p = urlsplit(url)
    except ValueError: return None
    host = (p.hostname or "").lower(); path = p.path or ""
    if host.endswith("claude.ai") and path.startswith("/artifact"): return "artifact"
    if host.endswith("notion.so") or host.endswith("notion.site"): return "document"
    if host == "docs.google.com": return "document" if re.match(r"^/(document|presentation)/d/", path) else None
    if host == "drive.google.com": return "document" if path.startswith("/file/d/") else None
    if host.endswith("atlassian.net"): return "document" if path.startswith("/wiki/") else None
    if host.endswith("figma.com") or host.endswith("lucid.app") or host.endswith("miro.com"): return "diagram"
    last = path.rstrip("/").rsplit("/", 1)[-1].lower()
    if host == "github.com": return None
    return "document" if "." in last and last.rsplit(".", 1)[-1] in DOC_EXT else None


def doc_links(text):
    """Every real document link in a piece of text (no query string, no fragment)."""
    return [strip_url(u) for u in URL.findall(text or "") if doc_kind(u)]


def link_id(u):
    """A short one-way fingerprint of a link, to tell that two tickets point at the same document without storing where it is."""
    import hashlib
    return hashlib.sha256(strip_url(u).encode()).hexdigest()[:8]


def evidence(fields, remote_urls):
    """What one ticket itself carries. fields: Jira fields with attachment, description and comment; remote_urls: the urls of its remote links."""
    att = safe_names([a.get("filename", "") for a in fields.get("attachment") or [] if _ext(a.get("filename", "")) in DOC_EXT])
    desc = adf_text(fields.get("description") or "")
    cms = ((fields.get("comment") or {}).get("comments") or [])
    qa = bool(QA_TITLE.search(str(fields.get("summary") or "")))      # bug lists and checklists live in the comments of these
    d_links = doc_links(desc); c_links = [] if qa else [u for c in cms for u in doc_links(adf_text(c.get("body")))]
    r_links = [u for u in remote_urls or [] if isinstance(u, str) and doc_kind(u)]
    return {"attachments": att, "description": safe_names(d_links), "comments": safe_names(c_links), "remote": remote_labels(remote_urls),
            "ids": sorted({link_id(u) for u in d_links + c_links + r_links}), "not_required": says_not_required(desc)}


def _ext(name): return str(name or "").rsplit(".", 1)[-1].lower() if "." in str(name or "") else ""


def remote_labels(urls):
    """Remote links that point at a document, as safe labels. Accepts raw links (from Jira) or labels already made (from the cache)."""
    return safe_names([u for u in urls or [] if isinstance(u, str) and u and (doc_kind(u) or not re.match(r"https?://", u, re.I))])


def has_any(ev): return bool(ev["attachments"] or ev["description"] or ev["comments"] or ev["remote"])


def where(ev):
    """('attachment' | 'description link' | 'comment link' | 'remote link', names). The first source found; names list every file name and link."""
    w = []
    if ev["attachments"]: w.append("attachment")
    if ev["description"]: w.append("description link")
    if ev["comments"]: w.append("comment link")
    if ev["remote"]: w.append("remote link")
    return w, safe_names(ev["attachments"] + ev["description"] + ev["comments"] + ev["remote"])


def classify(ev, epic_ev=None, sub=None):
    """-> {status, where, names}. Order: own evidence (also over 'not required'), a document on one of its sub-tasks, 'not required', the epic's document, else missing.
    A story that only repeats a link its epic already holds (same fingerprint, no file of its own) shows via_epic, not exists. sub: [(sub-task key, file name)]."""
    epic_has = epic_ev is not None and has_any(epic_ev)
    if has_any(ev):
        if epic_has and not ev["attachments"] and ev.get("ids") and set(ev["ids"]) <= set(epic_ev.get("ids") or []):
            w, n = where(epic_ev); return {"status": "via_epic", "where": w, "names": n[:6]}
        w, n = where(ev); return {"status": "exists", "where": w, "names": n[:6]}
    if sub:
        return {"status": "exists", "where": ["sub-task " + k for k in sorted({x[0] for x in sub})][:3], "names": safe_names([x[1] for x in sub])[:6]}
    if ev["not_required"]: return {"status": "not_required", "where": [], "names": []}
    if epic_has:
        w, n = where(epic_ev); return {"status": "via_epic", "where": w, "names": n[:6]}
    return {"status": "missing", "where": [], "names": []}


def _age_h(iso, now):
    try: return (now - dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() / 3600
    except Exception: return 1e9


def build(keys, epic_of, search, api, cache, now=None):
    """keys: story and epic keys to check; epic_of: story key -> epic key or None; search(jql, fields) and api(path) are Jira readers; cache: the previous data/tech_docs.json "evidence" block.
    Returns (results {key: {status, where, names}}, new evidence cache, number of Jira calls). Stories and epics are read in batches of 60 (one search call per batch);
    the remote links cost one call per ticket and only for tickets whose `updated` changed or whose cached links are older than REMOTE_TTL_H hours."""
    now = now or dt.datetime.now(dt.timezone.utc)
    allk = sorted(set(keys) | {e for e in epic_of.values() if e})
    calls, fresh, ev_cache = 0, {}, {}
    for i in range(0, len(allk), 60):
        for x in search("key in (%s)" % ",".join(allk[i:i + 60]), ["attachment", "description", "comment", "updated", "summary"]):
            fresh[x["key"]] = x["fields"]
        calls += 1
    rl_calls = 0
    for k in allk:
        f = fresh.get(k)
        if f is None: continue
        c = cache.get(k)
        if c and c.get("upd") == f.get("updated") and _age_h(c.get("rl_at", ""), now) < REMOTE_TTL_H:
            remote, rl_at = c.get("rl", []), c["rl_at"]
        elif rl_calls < MAX_REMOTE_CALLS:
            try:
                remote = [r.get("object", {}).get("url", "") for r in (api(f"/rest/api/3/issue/{k}/remotelink") or [])]
                rl_at = now.isoformat(); rl_calls += 1
            except Exception: remote, rl_at = (c or {}).get("rl", []), (c or {}).get("rl_at", "")
        else:
            remote, rl_at = (c or {}).get("rl", []), (c or {}).get("rl_at", "")
        ev = evidence(f, remote)
        ev_cache[k] = {"upd": f.get("updated"), "rl": ev["remote"], "rl_at": rl_at, "ev": {kk: ev[kk] for kk in ("attachments", "description", "comments", "not_required", "ids")}}      # safe labels only, never the raw links
    subs = {}      # story key -> [(sub-task key, file name)]: documents attached to its sub-tasks (one search per 60 stories, no per-sub-task call)
    story_keys = [k for k in keys if k in epic_of and k not in set(epic_of.values())]
    for i in range(0, len(story_keys), 60):
        try:
            for x in search("parent in (%s)" % ",".join(story_keys[i:i + 60]), ["attachment", "issuetype", "summary", "parent"]):
                f = x["fields"]; par = (f.get("parent") or {}).get("key")
                if not par or (f.get("issuetype") or {}).get("name") == "Bug sub-task" or QA_TITLE.search(str(f.get("summary") or "")): continue
                for a in f.get("attachment") or []:
                    if _ext(a.get("filename", "")) in SUB_EXT: subs.setdefault(par, []).append((x["key"], a.get("filename", "")))
            calls += 1
        except Exception: pass      # a failed read leaves sub-task evidence out for this pull, never the whole result
    res = {}
    def ev_of(k):
        c = ev_cache.get(k)
        if not c: return None
        return {**{kk: (v if kk == "ids" else safe_names(v)) if isinstance(v, list) else v for kk, v in c["ev"].items()}, "ids": list(c["ev"].get("ids") or []), "remote": safe_names(c["rl"])}      # an older cache may hold full links: clean them on the way out
    for k in keys:
        e = ev_of(k)
        if e is None: continue
        ep = epic_of.get(k)
        res[k] = classify(e, ev_of(ep) if ep else None, subs.get(k))
    return res, ev_cache, calls + rl_calls
