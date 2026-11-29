"""Sealed belief boundary: sampler identity, conditioning, oracle channel, seeds."""

from pathlib import Path

import numpy as np
import pytest

from pokervoi.belief import (
    EquityOracle,
    Observation,
    PublicView,
    _conditional_opponents,
    belief_equity,
    make_oracle,
    state_key,
)
from pokervoi.cards import card_id
from pokervoi.equity import calc_equity, cards_left
from pokervoi.evaluator import score_batch

SPADES, HEARTS, DIAMONDS, CLUBS = 0, 1, 2, 3


def pv(**over):
    base = dict(
        board=(),
        street=0,
        pot=3,
        to_call=2,
        own_commitment=1,
        stacks=(200,) * 6,
        live=(True,) * 6,
        seat=0,
        button=0,
        n_live=6,
        history=(),
        legal=frozenset({"fold", "call", "raise"}),
        min_raise_to=4,
        max_raise_to=9,
    )
    base.update(over)
    return PublicView(**base)


def exact_equity(hero, board, opp_holes):
    """Exact equity against an explicitly enumerated list of opponent hands."""
    mc = len(opp_holes)
    hero7 = np.empty((mc, 7), dtype=np.int32)
    hero7[:, :2] = np.asarray(hero, dtype=np.int32)
    hero7[:, 2 : 2 + len(board)] = np.asarray(board, dtype=np.int32)
    opp7 = np.empty((mc, 7), dtype=np.int32)
    opp7[:, :2] = np.asarray(opp_holes, dtype=np.int32)
    opp7[:, 2 : 2 + len(board)] = np.asarray(board, dtype=np.int32)
    hs = score_batch(hero7)
    os = score_batch(opp7)
    return float((np.count_nonzero(hs > os) + 0.5 * np.count_nonzero(hs == os)) / mc)


def test_belief_k0_identical_to_uniform():
    """The control is the ported sampler bit-for-bit, not a second code path."""
    hero = np.array([card_id(14, SPADES), card_id(14, HEARTS)], dtype=np.int32)
    for board in (
        np.empty(0, dtype=np.int32),
        np.array([card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES)], dtype=np.int32),
        np.array([card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES),
                  card_id(9, DIAMONDS), card_id(4, HEARTS)], dtype=np.int32),
    ):
        for n_opp in (1, 2, 5):
            for seed in (1, 99):
                a = belief_equity(
                    hero, board, n_opp, np.random.default_rng(seed), 400, known=(), target_live=False
                )
                b = calc_equity(hero, board, n_opp, np.random.default_rng(seed), 400, known=())
                assert a == b


def test_belief_excludes_known_cards(monkeypatch):
    seen = []
    import pokervoi.belief as belief_module

    real = belief_module.deal_permutations

    def spy(rng, pool, mc, k_draw):
        seen.append(np.array(pool))
        return real(rng, pool, mc, k_draw)

    monkeypatch.setattr(belief_module, "deal_permutations", spy)
    hero = (card_id(14, SPADES), card_id(14, HEARTS))
    board = (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES))
    known = (card_id(12, SPADES),)
    belief_equity(hero, board, 2, np.random.default_rng(1), 50, known=known, target_live=True)
    pool = seen[0]
    for dead in (*hero, *board, *known):
        assert dead not in pool
    assert len(pool) == 52 - 2 - 3 - 1


def test_belief_exact_conditional_equity():
    """Enumerate every opponent assignment containing K and compare to MC."""
    hero = (card_id(14, SPADES), card_id(14, HEARTS))
    board = (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES),
             card_id(9, DIAMONDS), card_id(4, HEARTS))
    known = (card_id(12, SPADES),)                      # k = 1, live target
    pool = cards_left(hero, board, known)
    opp_holes = [(known[0], int(c)) for c in pool]
    exact = exact_equity(hero, board, opp_holes)
    got = belief_equity(
        hero, board, 1, np.random.default_rng(20261129), 20_000, known=known, target_live=True
    )
    assert got == pytest.approx(exact, abs=0.02)

    # k = 2: one assignment, no sampling freedom left.
    known2 = (card_id(12, SPADES), card_id(11, HEARTS))
    exact2 = exact_equity(hero, board, [known2])
    got2 = belief_equity(
        hero, board, 1, np.random.default_rng(3), 400, known=known2, target_live=True
    )
    assert got2 == pytest.approx(exact2, abs=1e-12)


def test_belief_target_folded_keeps_cards_out_of_pool(monkeypatch):
    seen = []
    import pokervoi.belief as belief_module

    real = belief_module.deal_permutations

    def spy(rng, pool, mc, k_draw):
        seen.append(np.array(pool))
        return real(rng, pool, mc, k_draw)

    monkeypatch.setattr(belief_module, "deal_permutations", spy)
    hero = (card_id(14, SPADES), card_id(14, HEARTS))
    board = (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES),
             card_id(9, DIAMONDS), card_id(4, HEARTS))
    known = (card_id(12, SPADES), card_id(11, HEARTS))
    target_live = False                                   # the designated seat folded
    got = belief_equity(
        hero, board, 1, np.random.default_rng(5), 20_000, known=known, target_live=target_live
    )
    pool = seen[0]
    assert all(c not in pool for c in known)
    assert len(pool) == 52 - 2 - 5 - 2
    opp_holes = [(int(a), int(b)) for i, a in enumerate(pool) for b in pool[i + 1 :]]
    exact = exact_equity(hero, board, opp_holes)
    assert got == pytest.approx(exact, abs=0.02)


def test_belief_column_layout_k1_live():
    """A one-column shift is silent in an equity average, so pin the layout."""
    drawn = np.arange(4 * 7, dtype=np.int32).reshape(4, 7)
    known = (51,)
    holes = _conditional_opponents(drawn, known, n_opp=3, target_live=True)
    assert len(holes) == 3
    assert np.array_equal(holes[0][:, 0], np.full(4, 51, dtype=np.int32))
    assert np.array_equal(holes[0][:, 1], drawn[:, 0])
    assert np.array_equal(holes[1], drawn[:, 1:3])
    assert np.array_equal(holes[2], drawn[:, 3:5])


def test_oracle_has_no_attribute_channel():
    hole = (card_id(14, SPADES), card_id(14, HEARTS))
    known = (card_id(12, SPADES),)
    seed_key = (424242, 7, 0, 0, 1)
    oracle = make_oracle(pv(), seed_key, known=known, target=1)
    assert EquityOracle.__slots__ == ()
    assert type(oracle).__slots__ == ()
    with pytest.raises(TypeError):
        vars(oracle)
    text = repr(oracle)
    assert "424242" not in text
    assert str(known[0]) not in text
    assert "known" not in text and "target" not in text


def test_placebo_posterior_equals_k0():
    hole = (card_id(14, SPADES), card_id(14, HEARTS))
    seed_key = (12345, 3, 0, 0, 0)          # salt forced equal on both sides
    placebo = make_oracle(pv(live=(False, True) + (True,) * 4), seed_key, known=(hole[1],), target=0)
    control = make_oracle(pv(live=(False, True) + (True,) * 4), seed_key, known=(), target=-1)
    for board in (
        (),
        (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES)),
        (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES),
         card_id(9, DIAMONDS), card_id(4, HEARTS)),
    ):
        for n_opp in (1, 2, 4):
            assert placebo.equity(hole, board, n_opp) == control.equity(hole, board, n_opp)


def test_seed_key_is_state_not_ordinal():
    hole = (card_id(14, SPADES), card_id(14, HEARTS))
    board = (card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES))
    a = state_key(pv(board=board[:-1]), hole, 2)
    b = state_key(pv(board=board[:-1]), hole, 2)
    c = state_key(pv(board=board[:-1], pot=99), hole, 2)
    assert a == b and a != c

    root = Path(__file__).resolve().parents[1] / "src" / "pokervoi"
    for name in ("belief.py", "equity.py", "rng.py"):
        assert "decision_ordinal" not in (root / name).read_text(encoding="utf-8")

    oracle = make_oracle(pv(board=board), (9, 1, 1, 0, 0), known=(), target=-1)
    assert oracle.equity(hole, board, 2) == oracle.equity(hole, board, 2)


def test_observation_is_closed():
    from pokervoi.belief import OBSERVATION_FIELDS

    assert Observation.__slots__ == OBSERVATION_FIELDS
    assert set(OBSERVATION_FIELDS) == {
        "hole", "board", "street", "pot", "to_call", "own_commitment", "stacks",
        "live", "seat", "button", "n_live", "history", "legal", "min_raise_to",
        "max_raise_to",
    }
    annotations = Observation.__annotations__
    assert annotations["hole"] == tuple[int, int]
    assert annotations["board"] == tuple[int, ...]
    assert "np.ndarray" not in str(annotations)
    assert not hasattr(Observation, "__dict__") or "hole" not in Observation.__dict__.get("__dict__", {})
