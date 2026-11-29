"""Evaluator contract: exact fixtures, a committed 5,000-hand oracle, monotonicity."""

from pathlib import Path

import numpy as np
import pytest

from pokervoi.cards import card_id, rank_of, suit_of
from pokervoi.evaluator import (
    CATEGORY_NAMES,
    evaluate_5_reference,
    hand_score,
    score_5,
    score_5_reference,
    score_batch,
)

DATA = Path(__file__).resolve().parent / "data"

SPADES, HEARTS, DIAMONDS, CLUBS = 0, 1, 2, 3


def hand(*rank_suit):
    return np.array([card_id(r, s) for r, s in rank_suit], dtype=np.int32)


def test_card_id_rank_suit_roundtrip():
    for rank in range(2, 15):
        for suit in range(4):
            cid = card_id(rank, suit)
            assert 0 <= cid < 52
            assert rank_of(cid) == rank
            assert suit_of(cid) == suit


@pytest.mark.parametrize(
    "cards,expected",
    [
        (hand((14, SPADES), (13, SPADES), (12, SPADES), (11, SPADES), (10, SPADES)), 3313076),
        (hand((7, SPADES), (7, HEARTS), (7, DIAMONDS), (7, CLUBS), (2, SPADES)), 2741856),
        (hand((14, SPADES), (14, HEARTS), (13, DIAMONDS), (13, CLUBS), (12, SPADES)), 1111175),
        (hand((5, SPADES), (4, HEARTS), (3, DIAMONDS), (2, CLUBS), (14, HEARTS)), 1570855),
        (hand((14, SPADES), (14, HEARTS), (14, DIAMONDS), (5, SPADES), (5, HEARTS)), 2577081),
        (hand((14, SPADES), (13, SPADES), (9, SPADES), (5, SPADES), (3, SPADES)), 2224587),
        (hand((2, SPADES), (2, HEARTS), (14, DIAMONDS), (13, CLUBS), (9, SPADES)), 399607),
    ],
)
def test_evaluator_fixtures(cards, expected):
    assert score_5(cards) == expected
    assert score_5_reference(cards) == expected
    assert evaluate_5_reference(cards)[0] == expected // 13**5


def test_seven_card_fixture_board_plays():
    board = hand((14, SPADES), (13, SPADES), (12, SPADES), (11, SPADES), (10, SPADES))
    seven = np.concatenate([board, hand((2, CLUBS), (3, DIAMONDS))])
    assert hand_score(seven) == 3313076
    assert score_batch(seven[None, :])[0] == 3313076


def test_reference_paths_agree_on_random_five_card_hands():
    rng = np.random.default_rng(20261129)
    for _ in range(2000):
        cards = rng.choice(52, size=5, replace=False).astype(np.int32)
        assert score_5(cards) == score_5_reference(cards)


def test_evaluator_matches_bruteforce_5000():
    data = np.load(DATA / "oracle_5000.npz")
    hands, scores = data["hands"], data["scores"]
    assert hands.shape == (5000, 7)
    got = score_batch(hands)
    assert np.array_equal(got, scores)
    # Every category is represented, so one missing branch cannot hide.
    seen = np.unique(scores // 13**5)
    assert list(seen) == list(range(9)), seen


def test_evaluator_is_monotone():
    """Score ordering must follow category and then kicker strength."""
    weak = hand((2, SPADES), (5, HEARTS), (7, DIAMONDS), (9, CLUBS), (11, SPADES))
    strong_pair = hand((14, SPADES), (14, HEARTS), (5, DIAMONDS), (7, CLUBS), (9, SPADES))
    two_pair = hand((14, SPADES), (14, HEARTS), (13, DIAMONDS), (13, CLUBS), (9, SPADES))
    trips = hand((14, SPADES), (14, HEARTS), (14, DIAMONDS), (13, CLUBS), (9, SPADES))
    straight = hand((9, SPADES), (8, HEARTS), (7, DIAMONDS), (6, CLUBS), (5, SPADES))
    flush = hand((14, SPADES), (9, SPADES), (7, SPADES), (5, SPADES), (3, SPADES))
    boat = hand((14, SPADES), (14, HEARTS), (14, DIAMONDS), (13, CLUBS), (13, SPADES))
    quads = hand((14, SPADES), (14, HEARTS), (14, DIAMONDS), (14, CLUBS), (13, SPADES))
    straight_flush = hand((9, SPADES), (8, SPADES), (7, SPADES), (6, SPADES), (5, SPADES))
    ladder = [weak, strong_pair, two_pair, trips, straight, flush, boat, quads, straight_flush]
    scores = [score_5(c) for c in ladder]
    assert scores == sorted(scores)
    assert [s // 13**5 for s in scores] == list(range(9))
    assert CATEGORY_NAMES[0] == "high card" and CATEGORY_NAMES[8] == "straight flush"


@pytest.mark.slow
def test_evaluator_matches_bruteforce_200k():
    """200,000 random 7-card hands against a fresh brute-force computation."""
    rng = np.random.default_rng(7)
    hands = np.empty((200_000, 7), dtype=np.int32)
    for i in range(len(hands)):
        hands[i] = rng.choice(52, size=7, replace=False)
    scores = np.array([hand_score(h) for h in hands], dtype=np.int64)
    assert np.array_equal(score_batch(hands), scores)
