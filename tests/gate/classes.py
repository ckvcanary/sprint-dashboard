"""Bug-class registry helpers: suggest a class for a defect-log row (keyword score, no ML library), and list classes whose audit is still a stub or points at nothing."""
import csv, pathlib, re
import yaml
import audits as A

HERE = pathlib.Path(__file__).resolve().parent
DEFECTS = HERE.parents[2] / "state" / "defect-log.csv"


def registry(): return yaml.safe_load((HERE / "classes.yml").read_text())["classes"]


def suggest(text, reg=None):
    """best class for a summary: number of keyword hits (longer keywords count more); None when nothing matches. A human confirms."""
    reg = reg or registry(); t = text.lower(); best, score = None, 0
    for c in reg:
        s = sum(len(str(k).split()) + 1 for k in map(str, c.get("keywords", [])) if k.lower() in t)
        if s > score: best, score = c["class"], s
    return best


def problems(reg=None):
    reg = reg or registry(); out = []
    for c in reg:
        if c.get("audit") and c["audit"] not in A.BY_ID: out.append(f"class {c['class']}: audit '{c['audit']}' does not exist")
        if not (c.get("audit") or c.get("check") or c.get("status") == "stub"): out.append(f"class {c['class']}: no audit, no check and not marked stub")
    return out


def stubs(reg=None): return [c["class"] for c in (reg or registry()) if c.get("status") == "stub"]


def classify_defect_log(path=DEFECTS):
    """for each defect-log row without a bug_class: the suggested class (printed by the gate, never written back)"""
    if not pathlib.Path(path).exists(): return []
    rows = list(csv.DictReader(open(path, newline="")))
    return [(r.get("summary", "")[:60], suggest(r.get("summary", "") + " " + r.get("root_cause", ""))) for r in rows if not r.get("bug_class")]
