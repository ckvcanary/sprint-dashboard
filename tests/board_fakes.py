"""A small fake Jira for the board memory and story coverage tests: issues in a dict, a search that understands the few queries refresh.py sends."""
import re, urllib.error


def issue(key, ty="Story", sprints=(), parent=None, parent_ty="Epic", status="In Progress", assignee="Nikita Rao", oe=0, subs=(), title=None, created="2026-11-10T09:00:00.000+0530", hist=None, labels=None):
    f = {"summary": title or f"Title of {key}", "status": {"name": status}, "issuetype": {"name": ty, "subtask": ty.lower().endswith("sub-task")}, "created": created,
         "customfield_10020": [{"name": f"Sprint {n}", "state": "active"} for n in sprints], "timeoriginalestimate": int(oe * 3600) if oe else None,
         "subtasks": [{"key": s} for s in subs], "assignee": {"displayName": assignee} if assignee else None}
    if parent: f["parent"] = {"key": parent, "fields": {"issuetype": {"name": parent_ty}}}
    return {"key": key, "fields": f, "changelog": {"histories": hist or [], "total": len(hist or [])}}


def sprint_hist(when, frm, to):
    return {"created": when, "items": [{"field": "Sprint", "fromString": frm, "toString": to}]}


def parent_hist(when, frm, to):
    return {"created": when, "items": [{"field": "Parent", "from": "1", "fromString": frm, "to": "2", "toString": to}]}


class Jira:
    """sprints: {id: 'Sprint N'}; issues: {key: issue}. Deleted issues are simply absent. Counts the calls."""
    def __init__(self, sprints, issues):
        self.sprints, self.issues, self.calls = sprints, issues, []

    def api(self, path, body=None, method=None):
        self.calls.append(path)
        if "/board/" in path: return {"values": [{"id": i, "name": n, "state": "active"} for i, n in self.sprints.items()], "isLast": True}
        m = re.match(r"/rest/api/3/issue/([A-Z]+-\d+)/remotelink", path)
        if m: return self.remote.get(m.group(1), []) if hasattr(self, "remote") else []
        m = re.match(r"/rest/api/3/issue/([A-Z]+-\d+)", path)
        if m:
            if m.group(1) not in self.issues: raise urllib.error.HTTPError(path, 404, "nf", {}, None)
            return self.issues[m.group(1)]
        raise AssertionError(path)

    def search(self, jql, fields, expand=None):
        self.calls.append(jql)
        m = re.search(r"sprint = (\d+)", jql)
        if m:
            if int(m.group(1)) not in self.sprints: return []
            n = int(re.search(r"\d+", self.sprints[int(m.group(1))]).group())
            return [self._out(x, None) for k, x in sorted(self.issues.items()) if any(sp["name"] == f"Sprint {n}" for sp in x["fields"]["customfield_10020"])]
        m = re.search(r"key in \(([^)]*)\)", jql)
        if m: return [self._out(self.issues[k], expand) for k in m.group(1).split(",") if k in self.issues]
        if "updated >=" in jql: return [self._out(x, None) for x in self.issues.values()]
        raise AssertionError(jql)

    @staticmethod
    def _out(x, expand):
        import copy
        y = copy.deepcopy(x)
        if not expand: y.pop("changelog", None)
        return y
