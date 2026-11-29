"""Five- and seven-card hand evaluation.

Three implementations with strictly separated roles:

* :func:`evaluate_5_reference` -- readable 5-card (category, kickers) oracle.
* :func:`score_5_reference` -- the same oracle encoded as a monotonic integer.
* :func:`score_batch` -- the production vectorized best-5-of-7 scorer.

The encoding matches upstream: ``category * 13**5`` plus five base-13 kicker
digits (rank - 2). The vectorized scorer ports upstream ``jit.py::_score_7``
(suit rank masks, folded kickers) to pure numpy; it allocates no per-row
Python objects, which is what makes 400-iteration Monte Carlo affordable
without numba.
"""

from collections import Counter

import numpy as np

from pokervoi.cards import rank_of, suit_of

CATEGORY_NAMES = (
    "high card",
    "one pair",
    "two pair",
    "three of a kind",
    "straight",
    "flush",
    "full house",
    "four of a kind",
    "straight flush",
)

CAT_WEIGHT = 13**5
_POW = np.array([13**4, 13**3, 13**2, 13, 1], dtype=np.int64)


def _straight_high(ranks):
    """High rank of a 5-rank straight, or None. Handles the wheel as 5-high."""
    uniq = sorted(set(ranks), reverse=True)
    if len(uniq) != 5:
        return None
    if uniq[0] - uniq[4] == 4:
        return uniq[0]
    if uniq[0] == 14 and uniq[1] == 5 and uniq[4] == 2:
        return 5
    return None


def evaluate_5_reference(cards):
    """Return ``(category, kickers)`` for a 5-card hand.

    Kickers are five normalized ranks (rank - 2), most significant first and
    zero padded, so the tuple is directly comparable with an encoded score.
    This is the test oracle only; it is intentionally not used in production.
    """
    ranks = [rank_of(c) for c in cards]
    is_flush = all(suit_of(c) == suit_of(cards[0]) for c in cards)
    straight_high = _straight_high(ranks)
    groups = sorted(((n, r) for r, n in Counter(ranks).items()), reverse=True)

    if straight_high is not None and is_flush:
        return (8, (straight_high - 2, 0, 0, 0, 0))
    if groups[0][0] == 4:
        return (7, (groups[0][1] - 2, groups[1][1] - 2, 0, 0, 0))
    if groups[0][0] == 3 and groups[1][0] == 2:
        return (6, (groups[0][1] - 2, groups[1][1] - 2, 0, 0, 0))
    if is_flush:
        return (5, tuple(r - 2 for r in sorted(ranks, reverse=True)))
    if straight_high is not None:
        return (4, (straight_high - 2, 0, 0, 0, 0))
    if groups[0][0] == 3:
        trips = groups[0][1]
        kickers = [r for r in ranks if r != trips]
        return (3, (trips - 2,) + tuple(sorted((r - 2 for r in kickers), reverse=True)) + (0, 0))
    if groups[0][0] == 2 and groups[1][0] == 2:
        hi_pair, lo_pair = groups[0][1], groups[1][1]
        kick = next(r for r in ranks if r not in (hi_pair, lo_pair))
        return (2, (hi_pair - 2, lo_pair - 2, kick - 2, 0, 0))
    if groups[0][0] == 2:
        pair = groups[0][1]
        kickers = [r for r in ranks if r != pair]
        return (1, (pair - 2,) + tuple(sorted((r - 2 for r in kickers), reverse=True)) + (0,))
    return (0, tuple(r - 2 for r in sorted(ranks, reverse=True)))


def _encode(category, kickers):
    """Fold a (category, five kickers) pair into the monotonic integer score."""
    return int(category) * CAT_WEIGHT + int(np.dot(np.asarray(kickers), _POW))


def score_5_reference(cards) -> int:
    """Encoded score of a 5-card hand computed by the readable oracle."""
    return _encode(*evaluate_5_reference(cards))


def score_5(cards) -> int:
    """Encoded score of an exactly-5-card hand, fastest Python path.

    Kept because the fixture generator and the slow 5-card sweep need a scorer
    independent of :func:`score_batch`.
    """
    ranks = sorted((rank_of(c) for c in cards), reverse=True)
    suits = [suit_of(c) for c in cards]
    is_flush = all(s == suits[0] for s in suits)
    uniq = sorted(set(ranks), reverse=True)
    straight_high = None
    if len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            straight_high = uniq[0]
        elif uniq[0] == 14 and uniq[1] == 5 and uniq[4] == 2:
            straight_high = 5
    groups = sorted(((n, r) for r, n in Counter(ranks).items()), reverse=True)

    if is_flush and straight_high is not None:
        kick, cat = (straight_high - 2, 0, 0, 0, 0), 8
    elif groups[0][0] == 4:
        kick, cat = (groups[0][1] - 2, groups[1][1] - 2, 0, 0, 0), 7
    elif groups[0][0] == 3 and groups[1][0] == 2:
        kick, cat = (groups[0][1] - 2, groups[1][1] - 2, 0, 0, 0), 6
    elif is_flush:
        kick, cat = tuple(r - 2 for r in ranks), 5
    elif straight_high is not None:
        kick, cat = (straight_high - 2, 0, 0, 0, 0), 4
    elif groups[0][0] == 3:
        trip_r = groups[0][1]
        rest = sorted((r for r in ranks if r != trip_r), reverse=True)
        kick, cat = (trip_r - 2,) + tuple(r - 2 for r in rest) + (0, 0), 3
    elif groups[0][0] == 2 and groups[1][0] == 2:
        hi, lo = groups[0][1], groups[1][1]
        third = next(r for r in ranks if r not in (hi, lo))
        kick, cat = (hi - 2, lo - 2, third - 2, 0, 0), 2
    elif groups[0][0] == 2:
        pair_r = groups[0][1]
        rest = sorted((r for r in ranks if r != pair_r), reverse=True)
        kick, cat = (pair_r - 2,) + tuple(r - 2 for r in rest) + (0,), 1
    else:
        kick, cat = tuple(r - 2 for r in ranks), 0
    return cat * CAT_WEIGHT + int(np.dot(np.asarray(kick), _POW))


def hand_score(cards7) -> int:
    """Best-5-of-7 score: max :func:`score_5` over all 21 subsets."""
    best = -1
    for i in range(7):
        for j in range(i + 1, 7):
            five = np.delete(cards7, [i, j])
            s = score_5(five)
            if s > best:
                best = s
    return best


def _straight_digit(mask):
    """Highest straight in a rank bitmask as a score digit, or -1 (vectorized).

    ``mask & mask>>1 & ... & mask>>4`` has bit i set iff ranks i..i+4 are all
    present; i is the run's lowest bit, so its top rank digit is i+4. The wheel
    is not contiguous in the mask and is checked explicitly (digit 3).
    """
    run = mask & (mask >> 1) & (mask >> 2) & (mask >> 3) & (mask >> 4)
    top = np.full(mask.shape, -1, dtype=np.int64)
    for b in range(13):
        # Ascending scan: the last assignment is the highest start bit.
        top = np.where((run >> b) & 1 == 1, b, top)
    wheel = np.where((mask & 0x100F) == 0x100F, 3, -1)
    return np.where(run > 0, top + 4, wheel)


def _top_fold(mask, n):
    """Fold the top ``n`` set-bit indices of ``mask`` into base-13 digits."""
    out = np.zeros(mask.shape, dtype=np.int64)
    got = np.zeros(mask.shape, dtype=np.int64)
    for b in range(12, -1, -1):
        take = (((mask >> b) & 1) == 1) & (got < n)
        out = np.where(take, out * 13 + b, out)
        got = np.where(take, got + 1, got)
    return out


def _popcount(mask):
    """Number of set bits (13-bit masks; a suit holds at most seven cards)."""
    out = np.zeros(mask.shape, dtype=np.int64)
    for _ in range(13):
        out += mask & 1
        mask = mask >> 1
    return out


def score_batch(hands: np.ndarray) -> np.ndarray:
    """Vectorized best-5-of-7 scores for an ``(N, 7)`` integer array.

    Bit-identical to ``max(score_5)`` over the 21 five-card subsets (pinned by
    ``tests/test_evaluator.py``), but ~90x faster because every step is a
    numpy array operation instead of a Python loop over rows.
    """
    hands = np.asarray(hands)
    if hands.ndim != 2 or hands.shape[1] != 7:
        raise ValueError(f"score_batch expects (N, 7), got {hands.shape}")
    hands = hands.astype(np.int64, copy=False)
    n = hands.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.int64)

    ranks = hands >> 2          # id // 4 == rank - 2
    suits = hands & 3           # id % 4 == suit
    bits = np.left_shift(np.int64(1), ranks)
    suit_masks = []
    for s in range(4):
        m = np.zeros(n, dtype=np.int64)
        for i in range(7):
            m = m | np.where(suits[:, i] == s, bits[:, i], 0)
        suit_masks.append(m)
    m0, m1, m2, m3 = suit_masks
    allmask = m0 | m1 | m2 | m3

    sf = _straight_digit(m0)
    for m in (m1, m2, m3):
        sf = np.maximum(sf, _straight_digit(m))
    straight = _straight_digit(allmask)

    counts = np.zeros((n, 13), dtype=np.int64)
    for m in suit_masks:
        for b in range(13):
            counts[:, b] += (m >> b) & 1

    quad = np.full(n, -1, dtype=np.int64)
    t1 = np.full(n, -1, dtype=np.int64)
    t2 = np.full(n, -1, dtype=np.int64)
    p1 = np.full(n, -1, dtype=np.int64)
    p2 = np.full(n, -1, dtype=np.int64)
    for b in range(12, -1, -1):
        c = counts[:, b]
        quad = np.where(c >= 4, b, quad)
        is_trip = c == 3
        is_pair = c == 2
        new_t1 = np.where(is_trip & (t1 < 0), b, t1)
        t2 = np.where(is_trip & (t1 >= 0) & (t2 < 0), b, t2)
        t1 = new_t1
        new_p1 = np.where(is_pair & (p1 < 0), b, p1)
        p2 = np.where(is_pair & (p1 >= 0) & (p2 < 0), b, p2)
        p1 = new_p1

    safe_quad = np.maximum(quad, 0)
    safe_t1 = np.maximum(t1, 0)
    safe_p1 = np.maximum(p1, 0)
    safe_p2 = np.maximum(p2, 0)

    kick_quad = _top_fold(allmask ^ np.left_shift(np.int64(1), safe_quad), 1)
    pair = np.where(t2 >= 0, t2, p1)
    kick_trip = _top_fold(allmask ^ np.left_shift(np.int64(1), safe_t1), 2)
    kick_two = _top_fold(
        allmask ^ np.left_shift(np.int64(1), safe_p1) ^ np.left_shift(np.int64(1), safe_p2), 1
    )
    kick_pair = _top_fold(allmask ^ np.left_shift(np.int64(1), safe_p1), 3)

    flush = np.full(n, -1, dtype=np.int64)
    for m in suit_masks:
        v = _top_fold(m, 5)
        flush = np.where(_popcount(m) >= 5, np.maximum(flush, v), flush)

    c8 = 8 * CAT_WEIGHT + sf * (13**4)
    c7 = 7 * CAT_WEIGHT + quad * (13**4) + kick_quad * (13**3)
    c6 = 6 * CAT_WEIGHT + t1 * (13**4) + pair * (13**3)
    c5 = 5 * CAT_WEIGHT + flush
    c4 = 4 * CAT_WEIGHT + straight * (13**4)
    c3 = 3 * CAT_WEIGHT + t1 * (13**4) + kick_trip * (13**2)
    c2 = 2 * CAT_WEIGHT + p1 * (13**4) + p2 * (13**3) + kick_two * (13**2)
    c1 = 1 * CAT_WEIGHT + p1 * (13**4) + kick_pair * 13
    c0 = _top_fold(allmask, 5)

    conditions = [
        sf >= 0,
        quad >= 0,
        (t1 >= 0) & ((t2 >= 0) | (p1 >= 0)),
        flush >= 0,
        straight >= 0,
        t1 >= 0,
        (p1 >= 0) & (p2 >= 0),
        p1 >= 0,
    ]
    return np.select(conditions, [c8, c7, c6, c5, c4, c3, c2, c1], default=c0).astype(np.int64)
