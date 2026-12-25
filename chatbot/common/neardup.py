"""Near-duplicate detection with numpy only (no scikit-learn on this machine).

* TF-IDF over word unigrams + bigrams and character 3-grams, L2-normalised, cosine.
* MinHash (128 permutations, LSH 32 bands x 4 rows) over character 4-gram shingles,
  estimated Jaccard verified against the exact Jaccard of the shingle sets.
* Union-find to turn pairs into groups.
"""
import math
import re
import zlib
from collections import Counter, defaultdict

import numpy as np


class UnionFind:
    def __init__(self, items):
        self.p = {x: x for x in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra > rb:
                ra, rb = rb, ra
            self.p[rb] = ra

    def groups(self):
        g = defaultdict(list)
        for x in self.p:
            g[self.find(x)].append(x)
        return g


def features(text):
    toks = re.findall(r"<\w+>|\w+", text.lower())
    f = Counter("w:" + t for t in toks)
    f.update("b:" + a + "_" + b for a, b in zip(toks, toks[1:]))
    padded = " " + " ".join(toks) + " "
    f.update("c:" + padded[i:i + 3] for i in range(len(padded) - 2))
    return f


def tfidf_matrix(texts):
    """Dense float32 matrix of L2-normalised TF-IDF rows. Features seen in one document
    only are kept in the norm but dropped from the matrix (they cannot add similarity)."""
    feats = [features(t) for t in texts]
    df = Counter()
    for f in feats:
        df.update(f.keys())
    n = len(texts)
    idf = {k: math.log((1 + n) / (1 + v)) + 1 for k, v in df.items()}
    vocab = {k: i for i, k in enumerate(sorted(k for k, v in df.items() if v >= 2))}
    m = np.zeros((n, len(vocab)), dtype=np.float32)
    for r, f in enumerate(feats):
        norm2 = 0.0
        for k, tf in f.items():
            w = (1 + math.log(tf)) * idf[k]
            norm2 += w * w
            j = vocab.get(k)
            if j is not None:
                m[r, j] = w
        if norm2 > 0:
            m[r] /= math.sqrt(norm2)
    return m


def cosine_pairs(m, threshold, chunk=512):
    """All pairs (i < j) with cosine >= threshold, with their score."""
    out = []
    n = m.shape[0]
    for s in range(0, n, chunk):
        with np.errstate(all="ignore"):  # Accelerate BLAS raises spurious flags
            sim = m[s:s + chunk] @ m.T
        ii, jj = np.nonzero(sim >= threshold)
        for i, j in zip(ii, jj):
            gi = s + int(i)
            if gi < int(j):
                out.append((gi, int(j), float(sim[i, j])))
    return out


_P = (1 << 61) - 1


def shingles(text, k=4):
    t = " " + re.sub(r"\s+", " ", text.lower()).strip() + " "
    if len(t) <= k:
        return {t}
    return {t[i:i + k] for i in range(len(t) - k + 1)}


def minhash_signatures(texts, num_perm=128, seed=7, k=4):
    rng = np.random.RandomState(seed)
    a = rng.randint(1, 1 << 30, size=num_perm, dtype=np.int64)
    b = rng.randint(0, 1 << 30, size=num_perm, dtype=np.int64)
    sigs = np.empty((len(texts), num_perm), dtype=np.int64)
    sets = []
    for r, t in enumerate(texts):
        sh = shingles(t, k)
        sets.append(sh)
        h = np.array([zlib.crc32(s.encode()) for s in sh], dtype=np.int64)
        # (a*h + b) mod p with values kept below 2^61 (a, b, h < 2^32)
        v = (np.outer(h, a) + b) % _P
        sigs[r] = v.min(axis=0)
    return sigs, sets


def minhash_pairs(texts, threshold=0.7, bands=32, rows=4, num_perm=128):
    sigs, sets = minhash_signatures(texts, num_perm=num_perm)
    buckets = defaultdict(list)
    for r in range(len(texts)):
        for bnd in range(bands):
            key = (bnd, sigs[r, bnd * rows:(bnd + 1) * rows].tobytes())
            buckets[key].append(r)
    cand = set()
    for members in buckets.values():
        if 1 < len(members) <= 400:
            for x in range(len(members)):
                for y in range(x + 1, len(members)):
                    cand.add((members[x], members[y]))
    out = []
    for i, j in cand:
        est = float(np.mean(sigs[i] == sigs[j]))
        if est >= threshold - 0.1:
            inter = len(sets[i] & sets[j])
            jac = inter / len(sets[i] | sets[j])
            if jac >= threshold:
                out.append((min(i, j), max(i, j), jac))
    return out


def jaccard(a, b, k=4):
    sa, sb = shingles(a, k), shingles(b, k)
    return len(sa & sb) / len(sa | sb)
