"""Statistics contract: known fixtures, reproducibility, chunk invariance, TOST."""

import numpy as np
import pytest

from pokervoi.stats import (
    bootstrap_means,
    decision_change_rate,
    holm,
    mcnemar_exact,
    paired_bootstrap_ci,
    sign_flip_p,
    slot_counts,
    tost_equivalence,
    wilson,
)


def test_wilson_known_values():
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.236593, abs=1e-6)
    assert hi == pytest.approx(0.763407, abs=1e-6)
    lo, hi = wilson(0, 40)
    assert lo == 0.0
    assert hi == pytest.approx(0.087622, abs=1e-6)
    lo, hi = wilson(40, 40)
    assert hi == 1.0 and lo > 0.9


def test_mcnemar_known_value():
    # The spec prints the exact 158/4096 as 0.03857422 (8 dp).
    assert mcnemar_exact(10, 2) == pytest.approx(0.03857422, abs=1e-8)
    assert mcnemar_exact(0, 0) == 1.0


def test_bootstrap_reproducible():
    rng = np.random.default_rng(4)
    deltas = rng.normal(0.1, 1.0, size=200)
    a = paired_bootstrap_ci(deltas, resamples=500, seed=11)
    b = paired_bootstrap_ci(deltas, resamples=500, seed=11)
    c = paired_bootstrap_ci(deltas, resamples=500, seed=12)
    assert (a.lo, a.hi, a.se) == (b.lo, b.hi, b.se)
    assert (a.lo, a.hi) != (c.lo, c.hi)
    assert a.lo <= deltas.mean() <= a.hi


def test_bootstrap_chunking_matches_naive():
    rng = np.random.default_rng(5)
    deltas = rng.normal(0.0, 2.0, size=90)
    full = bootstrap_means(deltas, resamples=64, seed=7, chunk=256)
    for chunk in (1, 3, 7, 64):
        assert np.array_equal(bootstrap_means(deltas, resamples=64, seed=7, chunk=chunk), full)


def test_holm_known_sequence():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5]) == [0.5]


def test_sign_flip_all_zero_is_one():
    assert sign_flip_p([0.0] * 8, permutations=200, seed=3) == 1.0
    strong = sign_flip_p([1.0] * 20, permutations=500, seed=3)
    assert strong < 0.01


def test_decision_change_rate_fixture():
    """A pair diverging at the second decision must give 1/2, not 1/1."""
    a = [(10, "check"), (20, "call")]
    b = [(10, "check"), (20, "fold")]
    assert slot_counts(a, b) == (2, 1)
    assert decision_change_rate([(a, b)]) == 0.5
    # Repeated states count once, at their first occurrence.
    a2 = [(10, "check"), (10, "bet"), (20, "call")]
    b2 = [(10, "check"), (20, "fold")]
    assert slot_counts(a2, b2) == (2, 1)


def test_tost_known_values():
    rng = np.random.default_rng(20261129)
    null = rng.normal(0.0, 1.0, size=2000)
    se = null.std(ddof=1) / np.sqrt(len(null))
    passed = tost_equivalence(null, margin=4 * se, resamples=2000, seed=1)
    assert passed.equivalent and max(passed.p_lo, passed.p_hi) <= 0.025

    shifted = null + 0.1
    failed = tost_equivalence(shifted, margin=0.06, resamples=2000, seed=1)
    assert not failed.equivalent
    assert max(failed.p_lo, failed.p_hi) > 0.025
