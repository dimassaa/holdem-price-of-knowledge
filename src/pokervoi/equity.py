"""Monte Carlo equity against random opponent hands.

The sampler is the upstream procedure: one row of uniform keys per iteration,
stable argsort, first ``k`` columns. The runout cards are the *same physical
cards* for hero and every opponent, because they share the board.

:func:`calc_equity` is the uninformed path (``known`` cards are excluded from
the pool but no opponent is conditioned). :mod:`pokervoi.belief` adds the
conditional layout for a live revealed opponent; keeping the two functions
separate is what lets ``test_belief_k0_identical_to_uniform`` pin the control
arm to this sampler bit-for-bit.
"""

import numpy as np

from pokervoi.evaluator import score_batch


def deal_permutations(rng: np.random.Generator, pool: np.ndarray, mc: int, k_draw: int) -> np.ndarray:
    """Draw ``mc`` independent permutations of ``pool`` and keep ``k_draw`` each.

    Stable argsort over uniform keys is deterministic for a fixed stream and
    avoids the non-vectorized ``replace=False``.
    """
    keys = rng.random((mc, len(pool)))
    order = np.argsort(keys, axis=1, kind="stable")
    return pool[order[:, :k_draw]]


def cards_left(hand, board, known=()) -> np.ndarray:
    """Cards not visible in the belief pool: 52 minus hand, board and ``known``.

    ``known`` may overlap ``hand`` (the placebo reveals a card the focal seat
    already holds); that is why the pool is a set difference and not a length
    assertion. Duplicate cards *within* hand, board or between them are a
    dealing bug and fail loudly.
    """
    hand_ids = [int(c) for c in np.asarray(hand).ravel()]
    board_ids = [int(c) for c in np.asarray(board).ravel()]
    if len(set(hand_ids)) != len(hand_ids):
        raise ValueError("duplicate card in hand")
    if len(set(board_ids)) != len(board_ids):
        raise ValueError("duplicate card in board")
    if set(hand_ids) & set(board_ids):
        raise ValueError("card appears in both hand and board")
    used = set(hand_ids) | set(board_ids) | {int(c) for c in known}
    return np.array(sorted(set(range(52)) - used), dtype=np.int32)


def _seven(hand, board, opp_holes, runout) -> tuple[np.ndarray, np.ndarray]:
    """Assemble the ``(mc, 7)`` hero and opponent card matrices.

    ``opp_holes`` is a list of ``(mc, 2)`` arrays; ``runout`` is ``(mc, m)``.
    The runout slice is shared by reference for every player, which is what
    makes the community cards identical across hero and opponents.
    """
    mc = runout.shape[0]
    board_arr = np.asarray(board, dtype=np.int32)
    hero = np.empty((mc, 7), dtype=np.int32)
    hero[:, :2] = np.broadcast_to(np.asarray(hand, dtype=np.int32), (mc, 2))
    hero[:, 2 : 2 + len(board_arr)] = board_arr
    hero[:, 2 + len(board_arr) :] = runout
    opps = np.empty((mc, len(opp_holes), 7), dtype=np.int32)
    for j, hole in enumerate(opp_holes):
        opps[:, j, :2] = hole
        opps[:, j, 2 : 2 + len(board_arr)] = board_arr
        opps[:, j, 2 + len(board_arr) :] = runout
    return hero, opps


def equity_from_holes(hand, board, opp_holes, runout, mc: int) -> float:
    """Equity ``(wins + 0.5 * ties) / mc`` against the best sampled opponent.

    Hero and every opponent are scored in one ``score_batch`` call. Scoring
    them separately costs seven numpy passes per query and was measured to be
    the difference between a 45-minute campaign and a 70-minute one; the
    concatenation is the same rows in the same order, so the scores are
    bit-identical.
    """
    if not opp_holes:
        return 1.0
    hero, opps = _seven(hand, board, opp_holes, runout)
    stacked = np.concatenate([hero[:, None, :], opps], axis=1).reshape(-1, 7)
    # Flat order is (iteration, player), not (player, iteration).
    scores = score_batch(stacked).reshape(mc, 1 + len(opp_holes))
    hero_scores = scores[:, 0]
    best = scores[:, 1:].max(axis=1)
    wins = np.count_nonzero(hero_scores > best)
    ties = np.count_nonzero(hero_scores == best)
    return float((wins + 0.5 * ties) / mc)


def calc_equity(hand, board, num_opponents, rng, mc_iterations, known=()) -> float:
    """Uninformed Monte Carlo equity vs ``num_opponents`` random hands.

    ``known`` cards are removed from the pool *always* (they are in a hand and
    cannot be on the board), but no opponent is conditioned on them. This is
    the k = 0 arm, the folded-target treatment and the placebo posterior; the
    conditional live-target layout lives in :mod:`pokervoi.belief`.
    """
    hand = np.asarray(hand, dtype=np.int32)
    board = np.asarray(board, dtype=np.int32)
    pool = cards_left(hand, board, known)
    m = 5 - len(board)
    k_draw = 2 * num_opponents + m
    if k_draw > len(pool):
        raise ValueError("not enough cards in the pool")
    drawn = deal_permutations(rng, pool, mc_iterations, k_draw)
    opp_holes = [drawn[:, 2 * j : 2 * j + 2] for j in range(num_opponents)]
    runout = drawn[:, -m:] if m else np.empty((mc_iterations, 0), dtype=np.int32)
    return equity_from_holes(hand, board, opp_holes, runout, mc_iterations)
