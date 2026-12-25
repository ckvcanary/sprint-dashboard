"""Pairwise (2-way) covering array, greedy with Python ints as bitsets. Deterministic for a given seed, so generated case ids stay stable.
    rows = pairwise({"page": [...], "theme": [...]}, constraint=lambda r: ...)
Every pair of values of two different parameters that some allowed row can contain appears in at least one returned row."""
import hashlib, itertools, random


def _pairs(row, names):
    return [((i, row[names[i]]), (j, row[names[j]])) for i, j in itertools.combinations(range(len(names)), 2)]


def pairwise(params, constraint=None, seed=7, candidates=30):
    names = list(params); ok = constraint or (lambda r: True); rnd = random.Random(seed)
    index = {}                                   # pair -> bit
    def bit(p):
        if p not in index: index[p] = 1 << len(index)
        return index[p]
    # universe: every pair that appears in at least one valid full row (exhaustive for small spaces, sampled for large ones)
    space = 1
    for v in params.values(): space *= max(1, len(v))
    if space <= 20000: rows_all = [dict(zip(names, c)) for c in itertools.product(*params.values())]
    else: rows_all = [dict(zip(names, [rnd.choice(v) for v in params.values()])) for _ in range(20000)]
    rows_all = [r for r in rows_all if ok(r)]
    universe = 0
    for r in rows_all:
        for p in _pairs(r, names): universe |= bit(p)
    def mask(r):
        m = 0
        for p in _pairs(r, names): m |= bit(p)
        return m
    masks = [mask(r) for r in rows_all]
    uncovered, out = universe, []
    while uncovered:
        best, bg = None, -1
        pool = rnd.sample(range(len(rows_all)), min(candidates, len(rows_all)))
        for k in pool + [max(range(len(rows_all)), key=lambda x: bin(masks[x] & uncovered).count("1"))] * (1 if len(rows_all) <= 3000 else 0):
            g = bin(masks[k] & uncovered).count("1")
            if g > bg: best, bg = k, g
        if bg <= 0: break
        out.append(rows_all[best]); uncovered &= ~masks[best]
    return out


def case_id(rule, row):
    """GEN-<rule>-<hash of the tuple>: stable across runs for the same tuple"""
    h = hashlib.sha1("|".join(f"{k}={row[k]}" for k in sorted(row)).encode()).hexdigest()[:8]
    return f"GEN-{rule}-{h}"


def uncovered_pairs(rows, params, constraint=None):
    """test helper: all valid pairs not present in rows"""
    names = list(params); ok = constraint or (lambda r: True); need, have = set(), set()
    for c in itertools.product(*params.values()):
        r = dict(zip(names, c))
        if ok(r): need.update(_pairs(r, names))
    for r in rows: have.update(_pairs(r, names))
    return need - have
