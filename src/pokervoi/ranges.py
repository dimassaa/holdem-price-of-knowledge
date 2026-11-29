"""Preflop ranges and the small arithmetic helpers policies need.

The ranges are the upstream literals plus the table-wired top-X% sets built
from the committed 169x5 equity table. Everything here is a pure function of
public numbers: ranges, pot odds, bet sizing. Policies import only from this
module, ``actions`` and ``cards``, which is what the AST leakage gate checks.
"""

import numpy as np

from pokervoi.config import Config
from pokervoi.preflop import hand_type_index, load_table, start_hand_type

MIN_BET = Config().min_bet
BIG_BLIND = Config().bb


def combo_weight(hand_type: int) -> int:
    """Distinct combos of a 169-class: pair 6, suited 4, offsuit 12."""
    for hi in range(2, 15):
        for lo in range(2, hi + 1):
            for suited in (0, 1):
                if hand_type_index(hi, lo, suited) != hand_type:
                    continue
                if hi == lo:
                    return 6
                return 4 if suited == 1 else 12
    raise AssertionError(f"unreachable hand type {hand_type}")


def _type_set(pairs=(), suited=(), offsuit=()):
    """Build a frozenset of 169-class indices from readable rank lists."""
    out = set()
    for rank in pairs:
        out.add(hand_type_index(rank, rank, 0))
    for hi, lo in suited:
        a, b = max(hi, lo), min(hi, lo)
        out.add(hand_type_index(a, b, 1))
    for hi, lo in offsuit:
        a, b = max(hi, lo), min(hi, lo)
        out.add(hand_type_index(a, b, 0))
    return frozenset(out)


def ranked_types(table: np.ndarray, fraction: float) -> frozenset[int]:
    """Hand types covering ``fraction`` of the 1326 combos, best equity first."""
    order = np.argsort(-np.asarray(table)[:, 0], kind="stable")
    out: set[int] = set()
    weight = 0.0
    target = 1326 * fraction
    for idx in order:
        out.add(int(idx))
        weight += combo_weight(int(idx))
        if weight >= target:
            break
    return frozenset(out)


TIGHT_RANGE = _type_set(
    pairs=(14, 13, 12, 11, 10, 9, 8, 7, 6, 5),
    suited=((14, 9), (14, 10), (14, 11), (14, 12), (14, 13),
            (13, 12), (13, 11), (12, 11), (12, 10),
            (11, 10), (10, 9), (9, 8)),
    offsuit=((14, 13), (14, 12), (14, 11), (14, 10),
             (13, 12), (13, 11), (12, 11)),
)
TIGHT_PREMIUM = _type_set(
    pairs=(14, 13, 12, 11),
    suited=((14, 13),),
    offsuit=((14, 13),),
)
LOOSE_RANGE = _type_set(
    pairs=tuple(range(2, 15)),
    suited=(*((h, lo) for h in range(12, 15) for lo in range(2, h)),
            *((lo, lo + 2) for lo in range(2, 13)),
            *((lo, lo + 3) for lo in range(2, 12)),
            (9, 8), (8, 7), (10, 9), (11, 10)),
    offsuit=(*((h, lo) for h in range(10, 15) for lo in range(2, h)
               if h - lo in (1, 2, 3, 4)),),
)

_TABLE = load_table()
TOP10 = ranked_types(_TABLE, 0.10)
TOP15 = ranked_types(_TABLE, 0.15)
TOP20 = ranked_types(_TABLE, 0.20)
TOP25 = ranked_types(_TABLE, 0.25)
TOP30 = ranked_types(_TABLE, 0.30)

_QQ_AK = _type_set(pairs=(14, 13, 12), suited=((14, 13),), offsuit=((14, 13),))
_STEAL_CONNECTORS = _type_set(suited=((12, 11), (11, 10), (10, 9), (9, 8),
                                      (8, 7), (7, 6), (6, 5)))

# The locked strategy -> play-range contract. Tight and Loose keep their
# audited literals; the rest are the table-wired top-X% sets.
RANGES = {
    "Tight": TIGHT_RANGE,
    "Loose": LOOSE_RANGE,
    "Aggressive": TOP30,
    "Passive": TOP25,
    "Mathematician": TOP25,
    "Adaptive": TOP20,
}

RAISE_RANGES = {
    "Tight": TIGHT_PREMIUM,
    "Loose": TOP10,
    "Aggressive": TOP20,
    "Passive": _QQ_AK,
    "Mathematician": TOP25,
    "Adaptive": TOP15,
}

STEAL_RANGE = TOP20 | _STEAL_CONNECTORS


def relative_position(obs) -> str:
    """Seat zone by clockwise distance from the button (upstream mapping)."""
    n = len(obs.stacks)
    dist = (obs.seat - obs.button) % n
    if dist == 0:
        return "late"
    if dist in (1, 2):
        return "blinds"
    if dist in (3, 4):
        return "early"
    return "middle"


def preflop_aggressor(obs) -> int:
    """Seat of the last preflop *raise*, or -1.

    Derived from the public action history: the observation has no private
    aggressor field, and history is exactly the public fact a real opponent
    could see.
    """
    for street, seat, kind, _amount in reversed(obs.history):
        if street == 0 and kind == "raise":
            return seat
    return -1


def can_raise(obs) -> bool:
    """True when the aggression cap still allows a bet or raise."""
    return "bet" in obs.legal or "raise" in obs.legal


def required_equity(oracle, obs, street_floor: float, style_factor: float = 1.0) -> float:
    """Multiway continues on pot odds x style factor; heads-up on the floor.

    This is upstream's approved rule (poker/player.py:160-169): the street
    floors are heads-up thresholds, not multiway ones.
    """
    n_opp = obs.n_live - 1
    if n_opp > 1:
        return oracle.pot_odds() * style_factor
    return max(oracle.pot_odds(), street_floor)


def bet_size(obs, fraction: float) -> int:
    """A legal pot-fraction total wager, floored at one chip and capped."""
    raw = max(1.0, fraction * obs.pot)
    size = int(round(raw))
    return min(obs.max_raise_to, max(MIN_BET, size))


def raise_size(obs, desired: int) -> int:
    """A raise total that clears the street increment and the stack cap."""
    legal_min = obs.min_raise_to
    return min(max(int(desired), legal_min), obs.own_commitment + obs.stacks[obs.seat])
