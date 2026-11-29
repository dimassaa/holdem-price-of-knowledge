"""Policy rules, the range contract, and the three leakage gates."""

import ast
from pathlib import Path

import numpy as np
import pytest

from pokervoi.actions import BET, CALL, CHECK, FOLD, RAISE
from pokervoi.belief import (
    OBSERVATION_FIELDS,
    Observation,
    PublicView,
    make_oracle,
    observe,
    set_mc_iterations,
)
from pokervoi.cards import card_id
from pokervoi.config import Config
from pokervoi.game import Seat, run_hand
from pokervoi.policies import STYLE_ORDER, for_name
from pokervoi.preflop import load_table
from pokervoi.ranges import RANGES, RAISE_RANGES, ranked_types, start_hand_type
from pokervoi.rng import generator

ROOT = Path(__file__).resolve().parents[1]
SPADES, HEARTS, DIAMONDS, CLUBS = 0, 1, 2, 3


class StubOracle:
    def __init__(self, equity, odds):
        self.equity_value = equity
        self.odds = odds

    def equity(self, hole, board, n_opp):
        return self.equity_value

    def pot_odds(self):
        return self.odds


def obs(**over):
    base = dict(
        hole=(card_id(14, SPADES), card_id(14, HEARTS)),
        board=(),
        street=0,
        pot=3,
        to_call=2,
        own_commitment=0,
        stacks=(200,) * 6,
        live=(True,) * 6,
        seat=0,
        button=0,
        n_live=6,
        history=(),
        legal=frozenset({"fold", "call", "raise"}),
        min_raise_to=4,
        max_raise_to=7,
    )
    base.update(over)
    return Observation(**base)


def test_policy_ranges_match_table():
    table = load_table()
    assert table.shape == (169, 5)
    assert RANGES["Aggressive"] == ranked_types(table, 0.30)
    assert RANGES["Passive"] == ranked_types(table, 0.25)
    assert RANGES["Mathematician"] == ranked_types(table, 0.25)
    assert RANGES["Adaptive"] == ranked_types(table, 0.20)
    assert RAISE_RANGES["Aggressive"] == ranked_types(table, 0.20)
    assert RAISE_RANGES["Adaptive"] == ranked_types(table, 0.15)
    assert RAISE_RANGES["Loose"] == ranked_types(table, 0.10)
    for name in STYLE_ORDER:
        assert isinstance(RANGES[name], frozenset)
        assert all(isinstance(t, int) and 0 <= t <= 168 for t in RANGES[name])


def test_mathematician_pot_odds_rule():
    math = for_name("Mathematician")
    # Preflop entry floor: 0.15 equity never enters.
    assert math.act(obs(), StubOracle(0.15, 0.4)).kind == FOLD
    # Above pot odds but below the 1.15x raise surplus: call.
    assert math.act(obs(), StubOracle(0.41, 0.4)).kind == CALL
    # Above the surplus: raise.
    assert math.act(obs(), StubOracle(0.47, 0.4)).kind == RAISE


def test_tight_folds_below_floor():
    tight = for_name("Tight")
    heads_up = dict(n_live=2, board=(card_id(13, DIAMONDS), card_id(7, CLUBS), card_id(2, SPADES)),
                    street=1, pot=15, to_call=5, own_commitment=0, min_raise_to=10, max_raise_to=25)
    assert tight.act(obs(**heads_up), StubOracle(0.59, 0.25)).kind == FOLD
    assert tight.act(obs(**heads_up), StubOracle(0.61, 0.25)).kind == CALL


def test_tight_preflop_never_raises_into_posted_blinds():
    """Ported upstream quirk: preflop the open bet is 2, so the raise is dead."""
    tight = for_name("Tight")
    premium = (card_id(14, SPADES), card_id(14, HEARTS))
    action = tight.act(obs(hole=premium), StubOracle(0.9, 0.4))
    assert action.kind in (CALL, CHECK)


def test_policies_source_scan():
    """Only Observation fields on ``obs``; imports only from the allowed set."""
    path = ROOT / "src" / "pokervoi" / "policies.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    allowed_modules = {"numpy", "pokervoi.actions", "pokervoi.cards", "pokervoi.ranges"}
    forbidden_attrs = {"known", "target", "reveal", "state", "players", "seats",
                       "brain", "dealer_pos", "round_bets", "contributed"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name in allowed_modules, alias.name
        elif isinstance(node, ast.ImportFrom):
            assert node.module in allowed_modules, node.module
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "obs":
                assert node.attr in OBSERVATION_FIELDS, f"obs.{node.attr} not allowed"
            else:
                assert node.attr not in forbidden_attrs, f"forbidden attribute .{node.attr}"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in {"getattr", "eval", "exec", "__import__"}, node.func.id


class Bomb:
    """Any access to hidden cards raises; restored before showdown."""

    __slots__ = ()

    def __getitem__(self, key):
        raise AssertionError("tripwire: hidden hole card indexed")

    def __iter__(self):
        raise AssertionError("tripwire: hidden hole card iterated")

    def __len__(self):
        raise AssertionError("tripwire: hidden hole card measured")

    def __array__(self, *args, **kwargs):
        raise AssertionError("tripwire: hidden hole card converted to array")

    def __getattr__(self, name):
        raise AssertionError(f"tripwire: hidden hole card attribute {name}")

    def __repr__(self):
        return "<Bomb>"


def _play(seed: int, n_deals: int, tripwire: bool, mc: int = 40):
    set_mc_iterations(mc)
    out = []
    policies = [for_name(name) for name in STYLE_ORDER]
    for deal in range(n_deals):
        seats = [Seat(200, style=name) for name in STYLE_ORDER]
        rng = generator(seed, 1, deal)
        deck = np.arange(52, dtype=np.int32)
        rng.shuffle(deck)
        for i, seat in enumerate(seats):
            seat.hole = deck[2 * i : 2 * i + 2].copy()

        def decide(state, idx):
            saved = None
            if tripwire:
                saved = [(j, state.seats[j].hole) for j in range(len(state.seats)) if j != idx]
                for j, _ in saved:
                    state.seats[j].hole = Bomb()
            try:
                observation = observe(state, idx)
                oracle = make_oracle(
                    PublicView.of(state, idx),
                    (seed, deal, state.round_idx, idx, 0),
                    (),
                    -1,
                )
                return policies[idx].act(observation, oracle)
            finally:
                if saved is not None:
                    for j, hole in saved:
                        state.seats[j].hole = hole

        result = run_hand(seats, deal % 6, deck, Config(mc_iterations=mc), decide)
        out.append(tuple(round(float(x), 12) for x in result.net))
    return out


def test_tripwire_no_hidden_access():
    """200 deals with every non-acting hole bombed match the clean run exactly."""
    clean = _play(777, 200, tripwire=False)
    bombed = _play(777, 200, tripwire=True)
    assert bombed == clean
