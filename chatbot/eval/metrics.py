"""Statistics used by the JB evaluation harness and the label audit (numpy and stdlib only)."""
import math
import random
from collections import Counter, defaultdict

Z95 = 1.959963984540054


def wilson(k, n, z=Z95):
    """Wilson score interval for k successes in n trials -> (p, low, high)."""
    if n == 0:
        return (float("nan"), 0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def cluster_bootstrap(values, clusters, reps=2000, seed=11, alpha=0.05):
    """Percentile CI of the mean of 0/1 values, resampling whole clusters (paraphrase groups)."""
    by = defaultdict(list)
    for v, c in zip(values, clusters):
        by[c].append(v)
    keys = list(by)
    sums = [sum(by[k]) for k in keys]
    lens = [len(by[k]) for k in keys]
    rnd = random.Random(seed)
    m = len(keys)
    stats = []
    for _ in range(reps):
        s = n = 0
        for _ in range(m):
            i = rnd.randrange(m)
            s += sums[i]
            n += lens[i]
        stats.append(s / n if n else float("nan"))
    stats.sort()
    lo = stats[int(math.floor(alpha / 2 * reps))]
    hi = stats[min(reps - 1, int(math.ceil((1 - alpha / 2) * reps)) - 1)]
    return (sum(values) / len(values) if values else float("nan"), lo, hi)


def design_effect_n(values, clusters):
    """Effective sample size n / (1 + (m - 1) * icc) using the one-way ANOVA ICC estimate."""
    by = defaultdict(list)
    for v, c in zip(values, clusters):
        by[c].append(v)
    n = len(values)
    k = len(by)
    if n == 0 or k < 2:
        return float(n)
    grand = sum(values) / n
    ssb = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in by.values())
    ssw = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in by.values())
    msb = ssb / (k - 1)
    msw = ssw / (n - k) if n > k else 0.0
    n0 = (n - sum(len(g) ** 2 for g in by.values()) / n) / (k - 1)
    icc = (msb - msw) / (msb + (n0 - 1) * msw) if (msb + (n0 - 1) * msw) > 0 else 0.0
    icc = max(0.0, icc)
    mbar = n / k
    return n / (1 + (mbar - 1) * icc)


def cohen_kappa(a, b):
    """Cohen's kappa for two equal-length label lists."""
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    if pe == 1:
        return 1.0
    return (po - pe) / (1 - pe)


def mcnemar(correct_a, correct_b):
    """Exact two-sided McNemar test on paired 0/1 outcomes.

    Returns dict with b (A right, B wrong), c (A wrong, B right), p_exact and the
    continuity-corrected chi-square statistic.
    """
    b = sum(1 for x, y in zip(correct_a, correct_b) if x and not y)
    c = sum(1 for x, y in zip(correct_a, correct_b) if y and not x)
    n = b + c
    if n == 0:
        return {"b": 0, "c": 0, "p_exact": 1.0, "chi2_cc": 0.0}
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    p = min(1.0, 2 * tail)
    chi2 = (abs(b - c) - 1) ** 2 / n
    return {"b": b, "c": c, "p_exact": p, "chi2_cc": chi2}


def calibration(conf, correct, bins=10):
    """Expected calibration error and reliability bins (equal-width on [0, 1])."""
    edges = [i / bins for i in range(bins + 1)]
    out = []
    ece = 0.0
    n = len(conf)
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        idx = [j for j, c in enumerate(conf) if (lo <= c < hi) or (i == bins - 1 and c == 1.0)]
        if not idx:
            out.append({"lo": lo, "hi": hi, "n": 0, "conf": None, "acc": None})
            continue
        mc = sum(conf[j] for j in idx) / len(idx)
        ma = sum(correct[j] for j in idx) / len(idx)
        ece += len(idx) / n * abs(mc - ma)
        out.append({"lo": lo, "hi": hi, "n": len(idx), "conf": mc, "acc": ma})
    return ece, out


def coverage_curve(conf, correct, points=20):
    """Answer only when confidence >= t. For each t: coverage, accuracy on answered, Wilson low."""
    out = []
    n = len(conf)
    for t in [i / points for i in range(points + 1)]:
        idx = [j for j, c in enumerate(conf) if c >= t]
        k = sum(correct[j] for j in idx)
        p, lo, _ = wilson(k, len(idx))
        out.append({"threshold": t, "coverage": len(idx) / n if n else 0.0, "answered": len(idx),
                    "accuracy": p, "wilson_low": lo})
    return out
