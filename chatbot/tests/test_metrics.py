"""Harness maths against hand-computed examples."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eval.metrics import (wilson, cohen_kappa, mcnemar, calibration, coverage_curve,  # noqa: E402
                          cluster_bootstrap, design_effect_n)


def close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def test_wilson_8_of_10():
    # p = 0.8, z = 1.96: centre = (0.8 + 0.19208) / 1.38415 = 0.71678;
    # half = 1.96 * sqrt(0.016 + 0.0096040) / 1.38415 = 0.22661 -> (0.4902, 0.9433)
    p, lo, hi = wilson(8, 10)
    assert close(p, 0.8) and close(lo, 0.4902) and close(hi, 0.9433)


def test_wilson_zero_and_all():
    p, lo, hi = wilson(0, 10)
    assert p == 0 and lo == 0 and close(hi, 0.2775)
    p, lo, hi = wilson(10, 10)
    assert p == 1 and close(lo, 0.7225) and close(hi, 1.0)


def test_wilson_lower_bound_for_gate():
    # 99% on 1,000 rows has a lower bound of 0.9817, above a 97% gate
    assert close(wilson(990, 1000)[1], 0.98169, 1e-4)


def test_wilson_empty():
    p, lo, hi = wilson(0, 0)
    assert math.isnan(p) and lo == 0 and hi == 1


def test_kappa_two_by_two():
    # 50 items: yes/yes 20, yes/no 5, no/yes 10, no/no 15.
    # po = 35/50 = 0.7; rater A yes 25, rater B yes 30: pe = (25*30 + 25*20)/2500 = 0.5; kappa = 0.4
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert close(cohen_kappa(a, b), 0.4)


def test_kappa_perfect_and_chance():
    assert cohen_kappa(list("abcab"), list("abcab")) == 1.0
    # identical marginals, half agreement on two balanced classes -> 0
    assert close(cohen_kappa(list("aabb"), list("abab")), 0.0)


def test_mcnemar_exact():
    # b = 1 (A right only), c = 9 (B right only): p = 2 * (C(10,0) + C(10,1)) / 1024 = 22/1024
    a = [1] * 1 + [0] * 9 + [1] * 5
    b = [0] * 1 + [1] * 9 + [1] * 5
    r = mcnemar(a, b)
    assert r["b"] == 1 and r["c"] == 9
    assert close(r["p_exact"], 22 / 1024)
    assert close(r["chi2_cc"], (8 - 1) ** 2 / 10)


def test_mcnemar_no_discordant():
    assert mcnemar([1, 0], [1, 0])["p_exact"] == 1.0


def test_calibration_ece_hand_example():
    # two bins used: [0.2, 0.3) conf 0.25 acc 0 (2 rows); [0.9, 1.0] conf 0.95 acc 0.5 (2 rows)
    # ECE = 0.5 * |0.25 - 0| + 0.5 * |0.95 - 0.5| = 0.125 + 0.225 = 0.35
    ece, bins = calibration([0.25, 0.25, 0.95, 0.95], [0, 0, 1, 0])
    assert close(ece, 0.35)
    used = [b for b in bins if b["n"]]
    assert len(used) == 2 and used[1]["acc"] == 0.5


def test_calibration_perfect():
    ece, _ = calibration([1.0, 1.0, 0.0], [1, 1, 0])
    assert close(ece, 0.0)


def test_coverage_curve():
    conf = [0.9, 0.8, 0.3, 0.1]
    ok = [1, 1, 0, 1]
    pts = {round(p["threshold"], 2): p for p in coverage_curve(conf, ok, points=10)}
    assert pts[0.0]["coverage"] == 1.0 and close(pts[0.0]["accuracy"], 0.75)
    assert pts[0.5]["answered"] == 2 and pts[0.5]["accuracy"] == 1.0
    assert pts[1.0]["answered"] == 0


def test_cluster_bootstrap_constant():
    m, lo, hi = cluster_bootstrap([1, 1, 1, 1], ["a", "a", "b", "c"], reps=200)
    assert m == lo == hi == 1.0


def test_cluster_bootstrap_wider_than_rows():
    # correlated clusters (all right or all wrong) give a wider interval than independent rows
    vals = [1] * 50 + [0] * 50
    clustered = [i // 10 for i in range(100)]
    single = list(range(100))
    _, lo_c, hi_c = cluster_bootstrap(vals, clustered, reps=1000)
    _, lo_s, hi_s = cluster_bootstrap(vals, single, reps=1000)
    assert (hi_c - lo_c) > (hi_s - lo_s)


def test_design_effect_identical_clusters():
    # every cluster all 1 or all 0: ICC = 1, effective n = number of clusters
    vals = [1] * 5 + [0] * 5 + [1] * 5 + [0] * 5
    cl = [0] * 5 + [1] * 5 + [2] * 5 + [3] * 5
    assert close(design_effect_n(vals, cl), 4.0, 1e-6)


def test_design_effect_independent():
    assert close(design_effect_n([1, 0, 1, 0], [0, 1, 2, 3]), 4.0)
