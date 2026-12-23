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


def adf_text(n):
    if isinstance(n, str): return n
    if not isinstance(n, dict): return ""
    out = n.get("text", "") if n.get("type") == "text" else ""
    for m in n.get("marks", []) or []:
        if m.get("type") == "link": out += " " + (m.get("attrs") or {}).get("href", "")
    if n.get("type") == "inlineCard": out += " " + (n.get("attrs") or {}).get("url", "")
    return out + " ".join(adf_text(c) for c in n.get("content", []) or [])


def evidence(fields, remote_urls):
    """What one ticket itself carries. fields: Jira fields with attachment, description and comment; remote_urls: the urls of its remote links."""
    att = safe_names([a.get("filename", "") for a in fields.get("attachment") or []])
    desc = adf_text(fields.get("description") or "")
    cms = ((fields.get("comment") or {}).get("comments") or [])
    return {"attachments": att, "description": safe_names([m.group(0) for m in DOC.finditer(desc)]),
            "comments": safe_names([m.group(0) for c in cms for m in DOC.finditer(adf_text(c.get("body")))]),
            "remote": remote_labels(remote_urls), "not_required": bool(NOT_REQ.search(desc))}


def remote_labels(urls):
    """Remote links that point at a document, as safe labels. Accepts raw links (from Jira) or labels already made (from the cache)."""
    return safe_names([u for u in urls or [] if isinstance(u, str) and u and (DOC.search(u) or not re.match(r"https?://", u, re.I))])


def has_any(ev): return bool(ev["attachments"] or ev["description"] or ev["comments"] or ev["remote"])


def where(ev):
    """('attachment' | 'description link' | 'comment link' | 'remote link', names). The first source found; names list every file name and link."""
    w = []
    if ev["attachments"]: w.append("attachment")
    if ev["description"]: w.append("description link")
    if ev["comments"]: w.append("comment link")
    if ev["remote"]: w.append("remote link")
    return w, safe_names(ev["attachments"] + ev["description"] + ev["comments"] + ev["remote"])


def classify(ev, epic_ev=None):
    """-> {status, where, names}. Own evidence wins (also over 'not required'), then 'not required', then the epic's document, else missing."""
    if has_any(ev):
        w, n = where(ev); return {"status": "exists", "where": w, "names": n[:6]}
    if ev["not_required"]: return {"status": "not_required", "where": [], "names": []}
    if epic_ev is not None and has_any(epic_ev):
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
        for x in search("key in (%s)" % ",".join(allk[i:i + 60]), ["attachment", "description", "comment", "updated"]):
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
        ev_cache[k] = {"upd": f.get("updated"), "rl": ev["remote"], "rl_at": rl_at, "ev": {kk: ev[kk] for kk in ("attachments", "description", "comments", "not_required")}}      # safe labels only, never the raw links
    res = {}
    def ev_of(k):
        c = ev_cache.get(k)
        if not c: return None
        return {**{kk: safe_names(v) if isinstance(v, list) else v for kk, v in c["ev"].items()}, "remote": safe_names(c["rl"])}      # an older cache may hold full links: clean them on the way out
    for k in keys:
        e = ev_of(k)
        if e is None: continue
        ep = epic_of.get(k)
        res[k] = classify(e, ev_of(ep) if ep else None)
    return res, ev_cache, calls + rl_calls
