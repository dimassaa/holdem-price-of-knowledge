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


# A 13-card rank set is a 13-bit mask, so all 8,192 possible masks fit in
# small tables. Building them once turns the per-batch 13-iteration scans
# (straight digit, kicker folds, popcount) into single gathers; the arithmetic
# is identical to the scans it replaces, which is what keeps scores bit-exact.
_MASK_DOMAIN = np.arange(1 << 13, dtype=np.int64)
_RANK_INDEX = np.arange(13, dtype=np.int64)
_RANK_BITS = np.left_shift(np.int64(1), _RANK_INDEX)


def _build_straight_digits() -> np.ndarray:
    """Highest straight in every 13-bit rank mask as a score digit, or -1."""
    mask = _MASK_DOMAIN
    run = mask & (mask >> 1) & (mask >> 2) & (mask >> 3) & (mask >> 4)
    top = np.full(mask.shape, -1, dtype=np.int64)
    for b in range(13):
        # Ascending scan: the last assignment is the highest start bit.
        top = np.where((run >> b) & 1 == 1, b, top)
    wheel = np.where((mask & 0x100F) == 0x100F, 3, -1)
    return np.where(run > 0, top + 4, wheel)


def _build_top_folds() -> dict[int, np.ndarray]:
    """Top-1/2/3/5 base-13 kicker folds for every rank mask."""
    folds = {}
    for n in (1, 2, 3, 5):
        mask = _MASK_DOMAIN
        folded = np.zeros(mask.shape, dtype=np.int64)
        got = np.zeros(mask.shape, dtype=np.int64)
        for b in range(12, -1, -1):
            take = (((mask >> b) & 1) == 1) & (got < n)
            folded = np.where(take, folded * 13 + b, folded)
            got = np.where(take, got + 1, got)
        folds[n] = folded
    return folds


def _build_popcount() -> np.ndarray:
    """Number of set bits in every 13-bit mask."""
    mask = _MASK_DOMAIN
    out = np.zeros(mask.shape, dtype=np.int64)
    for _ in range(13):
        out += mask & 1
        mask = mask >> 1
    return out


_STRAIGHT_DIGIT = _build_straight_digits()
_TOP_FOLD = _build_top_folds()
_POPCOUNT = _build_popcount()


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
    # One bincount builds the (n, suit, rank) count tensor. ``rows`` offsets
    # each hand by 52 slots, so a flat histogram reshapes losslessly.
    rows = np.arange(n, dtype=np.int64)[:, None]
    flat = (rows * 52 + suits * 13 + ranks).ravel()
    counts = np.bincount(flat, minlength=n * 52).reshape(n, 4, 13)
    suit_masks = counts @ _RANK_BITS          # (n, 4): rank bits held per suit
    m0, m1, m2, m3 = suit_masks.T
    allmask = m0 | m1 | m2 | m3

    sf = _STRAIGHT_DIGIT[m0]
    sf = np.maximum(sf, _STRAIGHT_DIGIT[m1])
    sf = np.maximum(sf, _STRAIGHT_DIGIT[m2])
    sf = np.maximum(sf, _STRAIGHT_DIGIT[m3])
    straight = _STRAIGHT_DIGIT[allmask]

    rank_counts = counts.sum(axis=1)
    quad = np.where(rank_counts >= 4, _RANK_INDEX, -1).max(axis=1)
    trip_mask = rank_counts == 3
    trip_ranks = np.where(trip_mask, _RANK_INDEX, -1)
    t1 = trip_ranks.max(axis=1)
    t2 = np.where(
        trip_mask & (_RANK_INDEX != t1[:, None]), _RANK_INDEX, -1
    ).max(axis=1)
    pair_mask = rank_counts == 2
    pair_ranks = np.where(pair_mask, _RANK_INDEX, -1)
    p1 = pair_ranks.max(axis=1)
    p2 = np.where(
        pair_mask & (_RANK_INDEX != p1[:, None]), _RANK_INDEX, -1
    ).max(axis=1)

    safe_quad = np.maximum(quad, 0)
    safe_t1 = np.maximum(t1, 0)
    safe_p1 = np.maximum(p1, 0)
    safe_p2 = np.maximum(p2, 0)

    kick_quad = _TOP_FOLD[1][allmask ^ np.left_shift(np.int64(1), safe_quad)]
    pair = np.where(t2 >= 0, t2, p1)
    kick_trip = _TOP_FOLD[2][allmask ^ np.left_shift(np.int64(1), safe_t1)]
    kick_two = _TOP_FOLD[1][
        allmask ^ np.left_shift(np.int64(1), safe_p1) ^ np.left_shift(np.int64(1), safe_p2)
    ]
    kick_pair = _TOP_FOLD[3][allmask ^ np.left_shift(np.int64(1), safe_p1)]

    flush = np.full(n, -1, dtype=np.int64)
    for s in range(4):
        m = suit_masks[:, s]
        v = _TOP_FOLD[5][m]
        flush = np.where(_POPCOUNT[m] >= 5, np.maximum(flush, v), flush)

    c8 = 8 * CAT_WEIGHT + sf * (13**4)
    c7 = 7 * CAT_WEIGHT + quad * (13**4) + kick_quad * (13**3)
    c6 = 6 * CAT_WEIGHT + t1 * (13**4) + pair * (13**3)
    c5 = 5 * CAT_WEIGHT + flush
    c4 = 4 * CAT_WEIGHT + straight * (13**4)
    c3 = 3 * CAT_WEIGHT + t1 * (13**4) + kick_trip * (13**2)
    c2 = 2 * CAT_WEIGHT + p1 * (13**4) + p2 * (13**3) + kick_two * (13**2)
    c1 = 1 * CAT_WEIGHT + p1 * (13**4) + kick_pair * 13
    c0 = _TOP_FOLD[5][allmask]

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
