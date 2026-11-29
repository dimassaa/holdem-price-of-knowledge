"""Betting engine rules: pot limit, side pots, conservation, legality, snapshots."""

import numpy as np
import pytest

from pokervoi.actions import ALLIN, BET, CALL, CHECK, FOLD, RAISE, Action
from pokervoi.belief import PublicView
from pokervoi.cards import card_id
from pokervoi.config import Config
from pokervoi.game import (
    GameState,
    Seat,
    build_side_pots,
    max_raise_amount,
    pay_out,
    run_hand,
    starting_bets,
)


def seats(stacks=(200, 200, 200, 200, 200, 200)):
    return [Seat(stack=s) for s in stacks]


def deal(seats_, seed=0):
    rng = np.random.default_rng(seed)
    deck = np.arange(52, dtype=np.int32)
    rng.shuffle(deck)
    for i, seat in enumerate(seats_):
        seat.hole = deck[2 * i : 2 * i + 2].copy()
    return deck


def test_pot_limit_max_raise():
    state = GameState(seats=seats(), dealer_pos=0, config=Config())
    starting_bets(state)
    assert state.round_bets == {0: 1, 1: 2}
    assert state.to_call(2) == 2
    assert max_raise_amount(state, 2) == 0 + 3 + 2 * 2 == 7


def test_side_pot_layers_four_way():
    s = seats((0, 0, 0, 0))
    for seat, contrib, folded in zip(s, (50, 100, 200, 200), (False, False, False, True)):
        seat.contributed = contrib
        seat.folded = folded
    pots = build_side_pots(s)
    assert [(p.amount, p.eligible) for p in pots] == [
        (200, (0, 1, 2)),
        (150, (1, 2)),
        (200, (2,)),
    ]
    state = GameState(seats=s, dealer_pos=0, config=Config())
    pay_out(state, {0: 300, 1: 100, 2: 200})
    before = [50, 100, 200, 200]
    assert [seat.stack - b for seat, b in zip(s, before)] == pytest.approx([150, -100, 150, -200])


def test_showdown_ties_split_as_floats():
    s = seats((0, 0))
    s[0].contributed = s[1].contributed = 10
    state = GameState(seats=s, dealer_pos=0, config=Config())
    pay_out(state, {0: 123, 1: 123})
    assert s[0].stack == s[1].stack == pytest.approx(10.0)


def test_chip_conservation_1000_hands():
    rng = np.random.default_rng(20261129)
    total = 6 * 200
    for hand in range(1000):
        s = seats()
        deck = deal(s, seed=hand)
        for seat in s:
            seat.folded = seat.all_in = False
            seat.contributed = 0

        def decide(state, idx, _rng=rng):
            owed = state.to_call(idx)
            role = _rng.random()
            if owed == 0:
                if state.can_raise() and role < 0.15:
                    return Action(BET, int(_rng.integers(2, 8)))
                if role < 0.25:
                    return Action(ALLIN, 0)
                return Action(CHECK, 0)
            if role < 0.2:
                return Action(FOLD, 0)
            if role < 0.3:
                return Action(CALL, owed)
            if role < 0.4:
                return Action(ALLIN, 0)
            if not state.can_raise():
                return Action(CALL, owed)
            lo = state.round_bets.get(idx, 0) + owed + state.last_full_raise
            hi = min(state.seats[idx].stack + state.round_bets.get(idx, 0),
                     max_raise_amount(state, idx))
            if hi < lo:
                return Action(CALL, owed)
            return Action(RAISE, int(_rng.integers(lo, hi + 1)))

        result = run_hand(s, hand % 6, deck, Config(), decide)
        assert sum(seat.stack for seat in s) == pytest.approx(total)
        assert result.pot_total == sum(seat.contributed for seat in s)


def test_illegal_action_rejected():
    def run(script):
        s = seats()
        deck = deal(s)
        return run_hand(s, 0, deck, Config(), actions_override=script)

    # Check while owing the big blind: seat 2 is the preflop first actor.
    with pytest.raises(ValueError):
        run({0: {2: (CHECK, 0)}})

    # Bet below the minimum: postflop first actor (seat 1) bets 1.
    with pytest.raises(ValueError):
        run({0: {i: (CALL, 2) for i in (2, 3, 4, 5)} | {0: (CALL, 1), 1: (CHECK, 0)},
             1: {1: (BET, 1)}})

    # Raise with nothing to raise: everyone checks the flop, then the turn
    # opener tries to raise.
    with pytest.raises(ValueError):
        run({0: {i: (CALL, 2) for i in (2, 3, 4, 5)} | {0: (CALL, 1), 1: (CHECK, 0)},
             1: {i: (CHECK, 0) for i in range(6)},
             2: {1: (RAISE, 6)}})


def test_public_view_has_no_hidden_fields():
    s = seats()
    deck = deal(s)
    state = GameState(seats=s, dealer_pos=0, config=Config())
    starting_bets(state)
    view = PublicView.of(state, 2)
    assert "hole" not in type(view).__slots__
    assert not hasattr(view, "hole")
    assert view.pot == 3 and view.to_call == 2 and view.seat == 2
    assert "raise" in view.legal and view.min_raise_to == 0 + 2 + 2


def test_snapshot_restore_roundtrip():
    s = seats()
    deck = deal(s, seed=4)
    snapshots = {}
    script = {
        0: {i: (CALL, 2) for i in range(6)},
        1: {i: (CHECK, 0) for i in range(6)},
        2: {i: (CHECK, 0) for i in range(6)},
        3: {i: (CHECK, 0) for i in range(6)},
    }
    script[0][0] = (CALL, 1)
    run_hand(
        s, 0, deck, Config(), actions_override=script,
        on_street_start=lambda st, bi: snapshots.__setitem__(st.round_idx, st.snapshot(bi)),
    )
    full = [seat.stack for seat in s]
    snap = snapshots[1]

    fresh = seats()
    deal(fresh, seed=4)
    for seat in fresh:
        seat.stack = snap.stacks[fresh.index(seat)]
    # Replay from the captured flop snapshot and compare with the full run.
    run_hand(fresh, 0, deck, Config(), actions_override=script, start_snapshot=snap)
    assert [seat.stack for seat in fresh] == pytest.approx(full)


def test_engine_short_handed_blinds_and_order():
    s = seats((200, 200))
    deck = deal(s)
    result = run_hand(s, 0, deck, Config(), actions_override={0: {0: (FOLD, 0)}})
    assert result.net == pytest.approx([-1, 1])
    assert not result.showdown


def test_lone_survivor_takes_pot_without_showdown():
    s = seats()
    deck = deal(s)
    script = {0: {i: (FOLD, 0) for i in (0, 2, 3, 4, 5)}}
    result = run_hand(s, 0, deck, Config(), actions_override=script)
    assert not result.showdown
    assert result.winners == (1,)
    assert sum(result.net) == 0
