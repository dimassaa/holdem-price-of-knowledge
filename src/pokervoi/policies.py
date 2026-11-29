"""The six fixed, non-deceptive policies, ported from upstream ``player.py``.

The rules are verbatim; only the call signature changed. A policy receives an
immutable :class:`pokervoi.belief.Observation` and a sealed
:class:`pokervoi.belief.EquityOracle`, and returns an Action. It cannot see the
engine, another seat's hole cards, the reveal set, the target seat, or an RNG.

Imports are limited to ``numpy`` and ``pokervoi.{actions,cards,ranges}`` on
purpose: ``test_policies_source_scan`` enforces that list, so a future edit
that reaches for engine state fails the build instead of leaking the
treatment.
"""

import numpy as np

from pokervoi.actions import BET, CALL, CHECK, FOLD, RAISE, Action
from pokervoi.cards import card_id  # noqa: F401  (public surface parity)
from pokervoi.ranges import (
    BIG_BLIND,
    LOOSE_RANGE,
    RAISE_RANGES,
    RANGES,
    STEAL_RANGE,
    TIGHT_PREMIUM,
    TIGHT_RANGE,
    bet_size,
    can_raise,
    preflop_aggressor,
    raise_size,
    relative_position,
    required_equity,
    start_hand_type,
)


class Strategy:
    """Marker base class; the engine only needs ``act``."""

    name = "base"

    def act(self, obs, oracle) -> Action:
        raise NotImplementedError


class TightStrategy(Strategy):
    """Premium-only starting hands; strong-equity or made-hand postflop."""

    name = "Tight"
    _FLOORS = {1: 0.60, 2: 0.70, 3: 0.75}

    def act(self, obs, oracle) -> Action:
        stack = obs.stacks[obs.seat]
        if obs.street == 0:
            pos = relative_position(obs)
            htype = start_hand_type(obs.hole)
            action_range = TIGHT_RANGE if pos != "early" else TIGHT_PREMIUM
            if htype not in action_range:
                return Action(FOLD, 0)
            if htype in TIGHT_PREMIUM or obs.to_call == 0:
                if obs.to_call > 0 and obs.to_call <= stack:
                    return Action(CALL, obs.to_call)
                return Action(CHECK, 0) if obs.to_call == 0 else Action(FOLD, 0)
            return Action(CALL, obs.to_call) if obs.to_call <= stack else Action(FOLD, 0)

        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        req = required_equity(oracle, obs, self._FLOORS[obs.street], style_factor=1.15)
        if equity < req:
            return Action(FOLD, 0)
        if obs.to_call == 0:
            if equity >= 0.75 and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.6))
            return Action(CHECK, 0)
        return Action(CALL, min(stack, obs.to_call))


class LooseStrategy(Strategy):
    """Wide range, many calls, minimal raising; bets only made hands."""

    name = "Loose"
    _FLOORS = {1: 0.35, 2: 0.40, 3: 0.50}

    def act(self, obs, oracle) -> Action:
        stack = obs.stacks[obs.seat]
        if obs.street == 0:
            htype = start_hand_type(obs.hole)
            if htype not in LOOSE_RANGE:
                return Action(FOLD, 0)
            if htype in RAISE_RANGES["Loose"] and can_raise(obs) and obs.to_call > 0:
                return Action(RAISE, raise_size(obs, max(BIG_BLIND, 4 * BIG_BLIND)))
            return Action(CALL, obs.to_call) if obs.to_call <= stack else Action(FOLD, 0)

        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        req = required_equity(oracle, obs, self._FLOORS[obs.street], style_factor=0.9)
        if obs.to_call == 0:
            if equity >= 0.5 and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.5))
            return Action(CHECK, 0)
        if equity >= req:
            return Action(CALL, min(stack, obs.to_call))
        return Action(FOLD, 0)


class PassiveStrategy(Strategy):
    """Tight-folding preflop, check/call postflop, raises only set+."""

    name = "Passive"
    _FLOORS = {1: 0.40, 2: 0.45, 3: 0.55}

    def act(self, obs, oracle) -> Action:
        stack = obs.stacks[obs.seat]
        if obs.street == 0:
            htype = start_hand_type(obs.hole)
            if htype not in RANGES["Passive"]:
                return Action(FOLD, 0)
            if htype in RAISE_RANGES["Passive"] and can_raise(obs) and obs.to_call > 0:
                return Action(RAISE, raise_size(obs, max(BIG_BLIND, 4 * BIG_BLIND)))
            return Action(CALL, obs.to_call) if obs.to_call <= stack else Action(FOLD, 0)

        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        req = required_equity(oracle, obs, self._FLOORS[obs.street], style_factor=1.0)
        if obs.to_call == 0:
            if equity >= 0.95 and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.5))
            return Action(CHECK, 0)
        if equity >= req * 0.95:
            return Action(CALL, min(stack, obs.to_call))
        return Action(FOLD, 0)


class AggressiveStrategy(Strategy):
    """Frequent aggression, continuation bets, equity raises postflop.

    The c-bet-with-air branch is a disclosed, deterministic semi-bluff, not a
    randomized bluff; it is ablated in the robustness battery (R6).
    """

    name = "Aggressive"
    _FLOORS = {1: 0.45, 2: 0.50, 3: 0.55}

    def act(self, obs, oracle) -> Action:
        stack = obs.stacks[obs.seat]
        if obs.street == 0:
            htype = start_hand_type(obs.hole)
            if htype not in RANGES["Aggressive"]:
                return Action(FOLD, 0)
            steal = (not _ABLATE_SEMI_BLUFFS[0]) and relative_position(obs) == "late" and htype in STEAL_RANGE
            raise_now = (htype in RAISE_RANGES["Aggressive"] or steal) and can_raise(obs)
            if raise_now and obs.to_call > 0:
                base = (4 if steal else 3) * BIG_BLIND
                return Action(RAISE, raise_size(obs, max(BIG_BLIND, base)))
            return Action(CALL, obs.to_call) if obs.to_call <= stack else Action(FOLD, 0)

        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        if obs.to_call == 0:
            if (not _ABLATE_SEMI_BLUFFS[0]) and preflop_aggressor(obs) == obs.seat and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.66))
            if equity >= 0.5 and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.6))
            return Action(CHECK, 0)
        req = required_equity(oracle, obs, self._FLOORS[obs.street], style_factor=1.05)
        if equity >= req * 1.2 and can_raise(obs):
            return Action(RAISE, raise_size(obs, bet_size(obs, 0.66)))
        if equity >= req:
            return Action(CALL, min(stack, obs.to_call))
        return Action(FOLD, 0)


class MathematicianStrategy(Strategy):
    """Strict EV line: equity against pot odds, with a raise surplus."""

    name = "Mathematician"
    _FLOORS = {1: 0.45, 2: 0.50, 3: 0.55}
    _BET_THRESHOLD = 0.60
    _RAISE_SURPLUS = 1.15
    _FOLD_EQUITY = 0.20

    def _ev_action(self, obs, oracle, entry_floor: float) -> Action:
        stack = obs.stacks[obs.seat]
        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        if equity < entry_floor:
            return Action(FOLD, 0)
        if obs.to_call == 0:
            if equity >= self._BET_THRESHOLD and can_raise(obs) and stack >= 2:
                return Action(BET, bet_size(obs, 0.6))
            return Action(CHECK, 0)
        pot_odds = oracle.pot_odds()
        if equity >= self._RAISE_SURPLUS * pot_odds and can_raise(obs):
            return Action(RAISE, raise_size(obs, bet_size(obs, 0.66)))
        if equity >= pot_odds:
            return Action(CALL, min(stack, obs.to_call))
        return Action(FOLD, 0)

    def act(self, obs, oracle) -> Action:
        if obs.street == 0:
            return self._ev_action(obs, oracle, self._FOLD_EQUITY)
        return self._ev_action(obs, oracle, 0.0)


class AdaptiveStrategy(Strategy):
    """The adaptive style with its window reset every deal (spec 12.7).

    A deal must be an independent unit, so the window is empty at every first
    decision and the neutral cold-start read (top-20% play, top-15% raise,
    fold bias 0.5) is used. Its adaptivity is therefore unexercised; H5's
    expectation for it is weak, which the article states.
    """

    name = "Adaptive"
    _FLOORS = {1: 0.45, 2: 0.50, 3: 0.55}
    _FOLD_BIAS = 0.5

    def act(self, obs, oracle) -> Action:
        stack = obs.stacks[obs.seat]
        if obs.street == 0:
            htype = start_hand_type(obs.hole)
            if htype not in RANGES["Adaptive"]:
                return Action(FOLD, 0)
            steal = (not _ABLATE_SEMI_BLUFFS[0]) and relative_position(obs) == "late"
            raise_now = (htype in RAISE_RANGES["Adaptive"] or steal) and can_raise(obs)
            if raise_now and obs.to_call > 0:
                base = (4 if steal else 3) * BIG_BLIND
                return Action(RAISE, raise_size(obs, max(BIG_BLIND, base)))
            return Action(CALL, obs.to_call) if obs.to_call <= stack else Action(FOLD, 0)

        equity = oracle.equity(obs.hole, obs.board, obs.n_live - 1)
        if obs.to_call == 0:
            if not can_raise(obs) or stack < 2:
                return Action(CHECK, 0)
            if preflop_aggressor(obs) == obs.seat:
                if equity >= max(0.45, 0.60 - 0.25 * self._FOLD_BIAS):
                    return Action(BET, bet_size(obs, 0.66))
                return Action(CHECK, 0)
            if equity >= 0.5:
                return Action(BET, bet_size(obs, 0.6))
            return Action(CHECK, 0)
        req = required_equity(oracle, obs, self._FLOORS[obs.street], style_factor=1.05)
        if equity >= req * 1.2 and can_raise(obs):
            return Action(RAISE, raise_size(obs, bet_size(obs, 0.66)))
        if equity >= req:
            return Action(CALL, min(stack, obs.to_call))
        return Action(FOLD, 0)


STRATEGIES = {
    "Tight": TightStrategy,
    "Loose": LooseStrategy,
    "Aggressive": AggressiveStrategy,
    "Passive": PassiveStrategy,
    "Mathematician": MathematicianStrategy,
    "Adaptive": AdaptiveStrategy,
}

STYLE_ORDER = ("Tight", "Loose", "Aggressive", "Passive", "Mathematician", "Adaptive")

# R6's ablation switch. Module state is the one global in the policy layer;
# it exists only so the robustness run can remove the two inherited
# semi-bluff branches without a second policy module.
_ABLATE_SEMI_BLUFFS = [False]


def set_ablate_semi_bluffs(flag: bool) -> None:
    """Disable the Aggressive c-bet-with-air and Adaptive steal branches."""
    _ABLATE_SEMI_BLUFFS[0] = bool(flag)


def ablate_semi_bluffs() -> bool:
    """Whether the semi-bluff branches are currently disabled."""
    return _ABLATE_SEMI_BLUFFS[0]


def for_name(name: str) -> Strategy:
    """Instantiate a policy by its table name."""
    return STRATEGIES[name]()
