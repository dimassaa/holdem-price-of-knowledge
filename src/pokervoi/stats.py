"""Statistics used by every headline: bootstrap, sign-flip, Wilson, Holm, TOST.

Two rules matter for reproducibility:

* every replicate draws its own ``SeedSequence([seed, replicate])``, so the
  result is independent of how replicates are chunked and of worker count;
* no bare p-value is exposed: the decision functions return the adjusted or
  one-sided values the spec's families use, and intervals are always reported.

All functions are numpy-only; scipy is not a dependency.
"""

from dataclasses import dataclass
import math

import numpy as np

Z975 = 1.959964


@dataclass(frozen=True)
class BootstrapCI:
    """Percentile bootstrap interval plus the sd of the replicate means."""

    lo: float
    hi: float
    se: float


def _replicate_seed(seed: int, replicate: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([int(seed), int(replicate)])


def bootstrap_means(deltas, resamples: int = 10_000, seed: int = 0, chunk: int = 256) -> np.ndarray:
    """Replicate means of a paired-difference vector, in replicate order.

    Each replicate resamples ``n`` deal indices with replacement, so all arms
    of a deal move together by construction. Per-replicate seeding makes the
    output invariant to ``chunk`` and to the worker count.
    """
    x = np.asarray(deltas, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError("bootstrap expects a 1-D vector of paired deltas")
    n = len(x)
    if n == 0:
        raise ValueError("bootstrap needs at least one delta")
    out = np.empty(resamples, dtype=np.float64)
    for start in range(0, resamples, chunk):
        stop = min(resamples, start + chunk)
        for r in range(start, stop):
            rng = np.random.default_rng(_replicate_seed(seed, r))
            idx = rng.integers(0, n, size=n, dtype=np.int64)
            out[r] = float(x[idx].mean())
    return out


def paired_bootstrap_ci(deltas, resamples: int = 10_000, seed: int = 0, chunk: int = 256) -> BootstrapCI:
    """95 % percentile bootstrap interval over deals."""
    means = bootstrap_means(deltas, resamples, seed, chunk)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return BootstrapCI(float(lo), float(hi), float(means.std(ddof=1)))


def wilson(successes: int, total: int, z: float = Z975) -> tuple[float, float]:
    """Wilson score interval without continuity correction."""
    if total <= 0:
        raise ValueError("Wilson interval needs total > 0")
    p = successes / total
    denom = 1.0 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    lo = 0.0 if successes == 0 else max(0.0, centre - half)
    hi = 1.0 if successes == total else min(1.0, centre + half)
    return (lo, hi)


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value from discordant counts."""
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2**n
    return float(min(1.0, 2.0 * tail))


def holm(pvalues) -> list[float]:
    """Holm step-down adjusted p-values, returned in the input order."""
    values = [float(p) for p in pvalues]
    m = len(values)
    order = sorted(range(m), key=lambda i: values[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        candidate = (m - rank) * values[idx]
        running = max(running, candidate)
        adjusted[idx] = min(1.0, running)
    return adjusted


def sign_flip_p(deltas, permutations: int = 10_000, seed: int = 0) -> float:
    """One-sided sign-flip p-value for H: mean > 0.

    The observed sign pattern is included in the reference set through the
    ``+1`` correction, which is why an all-zero vector returns exactly 1.0.
    """
    x = np.asarray(deltas, dtype=np.float64)
    if x.ndim != 1 or len(x) == 0:
        raise ValueError("sign_flip_p expects a non-empty 1-D vector")
    observed = float(x.mean())
    hits = 0
    for r in range(permutations):
        rng = np.random.default_rng(_replicate_seed(seed, r))
        signs = rng.integers(0, 2, size=len(x), dtype=np.int8) * 2 - 1
        if float((signs * x).mean()) >= observed:
            hits += 1
    return float((hits + 1) / (permutations + 1))


def slot_counts(states_a, states_b) -> tuple[int, int]:
    """(comparable, changed) slots between two arms of one deal.

    A slot is a decision state, matched by content, counted once at its first
    occurrence; this stays defined after the arms diverge.
    """
    b_actions: dict[int, str] = {}
    for key, kind in states_b:
        b_actions.setdefault(key, kind)
    seen: set[int] = set()
    comparable = changed = 0
    for key, kind in states_a:
        if key in seen or key not in b_actions:
            continue
        seen.add(key)
        comparable += 1
        changed += int(b_actions[key] != kind)
    return comparable, changed


def decision_change_rate(pairs) -> float:
    """Per-decision proportion of changed actions on identical states.

    ``pairs`` is an iterable of ``(states_arm, states_control)`` per deal, each
    a list of ``(state_key, action)``. The rate is pooled over deals, never a
    per-deal indicator: a deal that diverges once is not one changed decision.
    """
    comparable = changed = 0
    for states_a, states_b in pairs:
        c, d = slot_counts(states_a, states_b)
        comparable += c
        changed += d
    if comparable == 0:
        return 0.0
    return changed / comparable


@dataclass(frozen=True)
class TostResult:
    """Two one-sided bootstrap equivalence tests against a pre-set margin."""

    p_lo: float
    p_hi: float
    margin: float
    ci: BootstrapCI

    @property
    def equivalent(self) -> bool:
        return max(self.p_lo, self.p_hi) <= 0.025


def tost_equivalence(
    deltas,
    margin: float,
    alpha: float = 0.025,
    resamples: int = 10_000,
    seed: int = 0,
    chunk: int = 256,
) -> TostResult:
    """TOST equivalence via the percentile bootstrap at ``alpha`` per side.

    ``p_lo = P(mean* <= -margin)`` and ``p_hi = P(mean* >= +margin)``; both
    must be <= alpha. This is exactly "the 95 % interval lies inside
    (-margin, +margin)" and is the gate the spec fixes for the placebo.
    """
    if margin <= 0:
        raise ValueError("equivalence margin must be positive")
    means = bootstrap_means(deltas, resamples, seed, chunk)
    p_lo = float(np.mean(means <= -margin))
    p_hi = float(np.mean(means >= margin))
    lo, hi = np.percentile(means, [100 * alpha, 100 * (1 - alpha)])
    ci = BootstrapCI(float(lo), float(hi), float(means.std(ddof=1)))
    return TostResult(p_lo=p_lo, p_hi=p_hi, margin=margin, ci=ci)
