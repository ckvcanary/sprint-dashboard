"""Regression baseline and change ledger over the REAL data/ files (minimal step 4).
 facts(): every number the Burndown and Capacity pages must show, per sprint and person, from the independent model (tests/mathmodel.py), plus Sprint success.
 diff():  compares the facts with baseline/facts.json.
   same input data (same input hash) but different facts  -> REGRESSION unless a ledger entry declares the key (the model or data pipeline drifted silently)
   different input data (a new Jira pull)                 -> reported as a data change, never a regression
 accept(): `tests/gate.sh --accept "reason"` records the current facts as the new baseline and appends a ledger entry (the audit trail).
The ledger (baseline/ledger.yml) entry: id, date, summary, declares.facts_changed (exact keys or globs, never "*"), approved_by."""
import datetime as dt, fnmatch, hashlib, json, pathlib, sys
import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import mathmodel as mm      # noqa: E402

BASE = HERE / "baseline" / "facts.json"
LEDGER = HERE / "baseline" / "ledger.yml"
FIRST_SPRINT = 22
MAX_UNDECLARED_KEYS = 25


def _load(name): return json.loads((ROOT / "data" / f"{name}.json").read_text())


def input_hash():
    h = hashlib.sha1()
    for n in ("map", "burndown", "meta", "leave"):
        f = ROOT / "data" / f"{n}.json"
        if f.exists(): h.update(f.read_bytes())
    return h.hexdigest()[:12]


def r(x): return round(float(x), 2) if isinstance(x, (int, float)) and not isinstance(x, bool) else x


def facts():
    bd, mp, leave_raw, meta = _load("burndown"), _load("map"), _load("leave"), _load("meta")
    at = (dt.datetime.fromisoformat(meta["refreshedAt"].replace("Z", "+00:00")) + dt.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M")
    leave = [x for k, v in leave_raw.items() if isinstance(v, list) for x in v]
    out = {}
    for sid, b in bd.items():
        if not (sid.startswith("S") and sid[1:].isdigit() and int(sid[1:]) >= FIRST_SPRINT and b.get("win") and b.get("people")): continue
        wd = mm.weekdays(b["win"][0], b["win"][1]); names = [n for n in b["people"] if n in mm.INDIA]
        tasks = mm.india_tasks(b.get("tasks") or [], mp.get("stories") or [])
        for n in names:
            p = b["people"][n]; pp = {"E": p["E"], "logs": p["logs"], "burn": p.get("burn") or p["logs"], **({"over": p["over"]} if p.get("over") is not None else {})}
            m = mm.person(sid, wd, n, pp, leave, at, tasks=tasks, end=b["win"][1])
            for f in ("E", "cap", "capP", "leaveH", "remain", "left", "logged", "over", "verdict", "flag", "openN"): out[f"burndown:{f}:{n}:{sid}"] = r(m[f])
        for row in mm.capacity_page(sid, wd, mp.get("stories") or [], leave, names):
            for f in ("h", "lv", "cap", "cnt"): out[f"capacity:{f}:{row['n']}:{sid}"] = r(row[f])
        c, t = mm.success(tasks, at[:10], b["win"][1]); out[f"success:closed:{sid}"], out[f"success:committed:{sid}"] = c, t
    return out


def load_base():
    return json.loads(BASE.read_text()) if BASE.exists() else None


def ledger():
    return (yaml.safe_load(LEDGER.read_text()) or []) if LEDGER.exists() else []


def declared(key, entries):
    return any(fnmatch.fnmatch(key, g) for e in entries for g in (e.get("declares") or {}).get("facts_changed", []) if g != "*")


def diff(cur=None, base=None, entries=None):
    """returns dict(status, same_input, changed, added, removed, unmatched, unused_declarations)"""
    cur = cur if cur is not None else facts(); base = base if base is not None else load_base(); entries = entries if entries is not None else ledger()
    if base is None: return dict(status="no baseline", same_input=None, changed={}, added=[], removed=[], unmatched=[], unused=[])
    bf = base["facts"]; same = base.get("input") == input_hash() if "input" in base else False
    changed = {k: (bf[k], cur[k]) for k in cur if k in bf and bf[k] != cur[k]}
    added, removed = sorted(set(cur) - set(bf)), sorted(set(bf) - set(cur))
    unmatched = sorted(k for k in changed if not declared(k, entries)) if same else []
    unused = [g for e in entries for g in (e.get("declares") or {}).get("facts_changed", []) if not any(fnmatch.fnmatch(k, g) for k in changed)]
    status = "regression" if unmatched or (same and (added or removed) and not all(declared(k, entries) for k in added + removed)) else ("data changed" if changed or added or removed else "identical")
    return dict(status=status, same_input=same, changed=changed, added=added, removed=removed, unmatched=unmatched, unused=unused)


def accept(summary, approved_by="chetan", declares=None):
    cur = facts(); old = load_base()
    entries = ledger(); n = len(entries) + 1
    keys = declares or sorted(k for k in cur if old and k in old["facts"] and old["facts"][k] != cur[k])
    if len(keys) > MAX_UNDECLARED_KEYS and not declares: raise SystemExit(f"{len(keys)} fact keys changed: declare them by glob (more than {MAX_UNDECLARED_KEYS} without a glob is refused)")
    entries.append({"id": f"CHG-{n:04d}", "date": dt.date.today().isoformat(), "summary": summary, "declares": {"facts_changed": keys}, "approved_by": approved_by})
    LEDGER.parent.mkdir(exist_ok=True); LEDGER.write_text(yaml.safe_dump(entries, sort_keys=False)); BASE.write_text(json.dumps({"input": input_hash(), "date": dt.date.today().isoformat(), "facts": cur}, indent=0, sort_keys=True))
    return f"CHG-{n:04d}", len(cur), len(keys)


if __name__ == "__main__":
    d = diff(); print(d["status"], "| same input:", d["same_input"], "| changed", len(d["changed"]), "added", len(d["added"]), "removed", len(d["removed"]), "unmatched", len(d["unmatched"]))
