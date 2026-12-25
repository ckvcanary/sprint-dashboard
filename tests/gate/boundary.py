"""Boundary and equivalence classes for numeric and date inputs, declared once. values(name) gives each class value plus its neighbours (n-1, n, n+1)."""
PARTITIONS = {
    "estimate_h": [0, 0.5, 1, 7.5, 8, 64, 72, 10000],
    "logged_vs_estimate": ["zero", "equal", "over"],
    "leave_h": [0, 4, 8, 9, -1, None],              # 9 and -1 and None are invalid and must be ignored or clamped
    "planning_days": [0, 1, 2],
    "working_days": [1, 9, 10],
    "person_count": [0, 1, 7, 60],
    "text_len": [0, 1, 40, 400],
}


def values(name, neighbours=True):
    out = []
    for v in PARTITIONS[name]:
        out.append(v)
        if neighbours and isinstance(v, (int, float)) and not isinstance(v, bool):
            for d in (-1, 1):
                x = v + d
                if x >= 0 and name != "leave_h": out.append(x)
    seen, res = set(), []
    for v in out:
        if v not in seen: seen.add(v); res.append(v)
    return res
