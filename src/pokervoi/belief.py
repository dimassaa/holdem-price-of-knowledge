"""The sealed information boundary: Observation, oracle, conditional belief.

The treatment reaches a policy through exactly one scalar channel, the value of
``oracle.equity(hole, board, n_opp)``. ``known`` cards and the target seat live
only inside the oracle's closure; the oracle instance has ``__slots__ = ()`` so
there is no attribute to inspect, and the policy never receives engine state.

Conditional layout (spec 3.4), written out because a mis-slice is silent::

    drawn = deal_permutations(rng, pool, mc, k_draw)
    [0, 2-|K|)            opponent #0's unknown cards
    next two per seat     each remaining live opponent, in seat order
    last 5-|B|            runout, shared by every seven-card input
    k_draw = (2-|K| if target live else 0) + 2*(n_opp - [target live]) + (5-|B|)

The uninformed arm is the same code path with ``K = ()``: one sampler, one
evaluator, no second RNG policy.
"""

from dataclasses import dataclass, fields
import hashlib
import struct
from typing import Protocol

import numpy as np

from pokervoi.cards import card_id  # noqa: F401  (kept for the public surface)
from pokervoi.actions import ALLIN, BET, CALL, CHECK, FOLD, RAISE
from pokervoi.equity import (
    calc_equity,
    cards_left,
    deal_permutations,
    equity_from_holes,
)
from pokervoi.rng import subseed

OBSERVATION_FIELDS = (
    "hole",
    "board",
    "street",
    "pot",
    "to_call",
    "own_commitment",
    "stacks",
    "live",
    "seat",
    "button",
    "n_live",
    "history",
    "legal",
    "min_raise_to",
    "max_raise_to",
)

PUBLIC_FIELDS = tuple(name for name in OBSERVATION_FIELDS if name != "hole")


@dataclass(frozen=True, slots=True)
class Observation:
    """Complete input to any policy; no field can hold another seat's cards."""

    hole: tuple[int, int]
    board: tuple[int, ...]
    street: int
    pot: int
    to_call: int
    own_commitment: int
    stacks: tuple[int, ...]
    live: tuple[bool, ...]
    seat: int
    button: int
    n_live: int
    history: tuple[tuple[int, int, str, int], ...]
    legal: frozenset[str]
    min_raise_to: int
    max_raise_to: int


@dataclass(frozen=True, slots=True)
class PublicView:
    """The public half of an Observation; deliberately has no ``hole``."""

    board: tuple[int, ...]
    street: int
    pot: int
    to_call: int
    own_commitment: int
    stacks: tuple[int, ...]
    live: tuple[bool, ...]
    seat: int
    button: int
    n_live: int
    history: tuple[tuple[int, int, str, int], ...]
    legal: frozenset[str]
    min_raise_to: int
    max_raise_to: int

    @classmethod
    def of(cls, state, seat: int) -> "PublicView":
        """Project a ``GameState`` onto the public fields for ``seat``.

        The hole cards of every seat (including the actor's) are absent by
        construction: the actor supplies its own two cards to the oracle, and
        no other card is representable in this type.
        """
        from pokervoi.game import max_raise_amount  # local import: keep modules acyclic

        owed = state.to_call(seat)
        own = state.round_bets.get(seat, 0)
        stack = state.seats[seat].stack
        legal = {FOLD, ALLIN}
        if owed == 0:
            legal.add(CHECK)
            if state.can_raise():
                legal.add(BET)
        else:
            legal.add(CALL)
            if state.can_raise():
                legal.add(RAISE)
        min_raise_to = own + owed + state.last_full_raise if owed > 0 else state.config.min_bet
        max_raise_to = min(own + stack, max_raise_amount(state, seat))
        return cls(
            board=tuple(int(c) for c in state.board),
            street=state.round_idx,
            pot=state.pot + sum(state.round_bets.values()),
            to_call=owed,
            own_commitment=own,
            stacks=tuple(s.stack for s in state.seats),
            live=tuple(not s.folded for s in state.seats),
            seat=seat,
            button=state.dealer_pos,
            n_live=sum(1 for s in state.seats if not s.folded),
            history=tuple(state.history),
            legal=frozenset(legal),
            min_raise_to=min_raise_to,
            max_raise_to=max_raise_to,
        )


class EquityOracle:
    """Sealed equity channel. Instances hold no state and expose no attributes.

    ``known`` and ``target`` are captured by the method closure in
    :func:`make_oracle`; the class also has no instance dict, so ``vars()``
    raises and no attribute name can be used as a side channel.
    """

    __slots__ = ()

    def equity(self, hole, board, n_opp: int) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def pot_odds(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError


class Policy(Protocol):
    """The only interface the engine uses to ask for a decision."""

    def act(self, obs: Observation, oracle: EquityOracle): ...


def canonical_bytes(public: PublicView, hole, n_opp: int) -> bytes:
    """Canonical byte encoding of a decision state.

    Order is fixed and every value is length-prefixed or fixed-width, so two
    logically equal states always hash equal and no two different states can
    collide by concatenation.
    """
    live_bitmap = 0
    for i, alive in enumerate(public.live):
        if alive:
            live_bitmap |= 1 << i
    return b"".join(
        [
            struct.pack(">B", len(public.board)),
            bytes(sorted(int(c) for c in public.board)),
            struct.pack(">ii", int(public.pot), int(public.to_call)),
            struct.pack(">I", live_bitmap),
            bytes(sorted(int(c) for c in hole)),
            struct.pack(">I", int(n_opp)),
        ]
    )


def state_key(public: PublicView, hole, n_opp: int) -> int:
    """Content hash of a decision state, used as an equity seed component.

    Keys on state *content*, never on a decision ordinal: an ordinal advances
    only when a decision is taken, so it decorrelates the arms' Monte Carlo
    noise exactly where the effect is measured.
    """
    digest = hashlib.blake2b(canonical_bytes(public, hole, n_opp), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def _conditional_opponents(drawn: np.ndarray, known: tuple[int, ...], n_opp: int, target_live: bool):
    """Split a drawn permutation matrix into opponent holes, conditioning #0.

    Column layout is the contract; see the module docstring. ``known`` must be
    disjoint from the pool (the caller guarantees it).
    """
    k = len(known)
    if target_live and k:
        n0_unknown = 2 - k
        target_hole = np.empty((drawn.shape[0], 2), dtype=np.int32)
        target_hole[:, :k] = np.asarray(known, dtype=np.int32)
        target_hole[:, k:] = drawn[:, :n0_unknown]
        offset = n0_unknown
        holes = [target_hole]
        for _ in range(n_opp - 1):
            holes.append(drawn[:, offset : offset + 2])
            offset += 2
        return holes
    return [drawn[:, 2 * j : 2 * j + 2] for j in range(n_opp)]


def belief_equity(
    hand,
    board,
    n_opp: int,
    rng: np.random.Generator,
    mc: int,
    known: tuple[int, ...] = (),
    target_live: bool = False,
) -> float:
    """Monte Carlo equity under the treatment belief.

    With ``known`` empty this is exactly :func:`pokervoi.equity.calc_equity`
    (same pool, same column layout, same sampler). With ``known`` non-empty and
    ``target_live`` true, opponent #0 is conditioned to hold those cards.
    """
    hand = np.asarray(hand, dtype=np.int32)
    board = np.asarray(board, dtype=np.int32)
    k = len(known)
    if k > 2:
        raise ValueError("at most two revealed cards")
    if k and target_live and n_opp < 1:
        raise ValueError("a live target needs at least one opponent")
    known = tuple(int(c) for c in known)
    pool = cards_left(hand, board, known)
    m = 5 - len(board)
    n0_unknown = 2 - k if (target_live and k) else 0
    k_draw = n0_unknown + 2 * (n_opp - (1 if (target_live and k) else 0)) + m
    if k_draw > len(pool):
        raise ValueError("not enough cards in the pool")
    drawn = deal_permutations(rng, pool, mc, k_draw)
    holes = _conditional_opponents(drawn, known, n_opp, target_live)
    runout = drawn[:, -m:] if m else np.empty((mc, 0), dtype=np.int32)
    return equity_from_holes(hand, board, holes, runout, mc)


def make_oracle(
    public: PublicView,
    seed_key: tuple[int, int, int, int, int],
    known: tuple[int, ...] = (),
    target: int = -1,
    counter: list | None = None,
    equity_cache: dict | None = None,
) -> EquityOracle:
    """Return a sealed oracle for one decision.

    ``seed_key`` is ``(master_seed, deal, street, seat, salt)``; the salt is 0
    for the primary arms and 1 for the placebo. The per-call state hash adds
    the board, pot, to_call, live bitmap, own hole and opponent count, so
    identical states get identical uniform keys in every arm.

    ``equity_cache`` optionally memoizes ``equity`` results for one deal. The
    cache key is the complete RNG input (seed key, revealed set, target-live
    flag, state hash), so a hit returns the exact bytes the Monte Carlo would
    have produced; it never changes a decision, only how often the same
    deterministic query is recomputed across arms. Callers must pass a fresh
    dict per deal (and per MC budget) so results cannot leak across budgets.
    """
    master_seed, deal, street, seat, salt = seed_key
    known = tuple(int(c) for c in known)

    class _SealedOracle(EquityOracle):
        __slots__ = ()

        def equity(self, hole, board, n_opp: int) -> float:
            if counter is not None:
                counter[0] += 1
            key = state_key(public, hole, n_opp)
            # A placebo reveal is a card the focal seat already holds: the
            # posterior must equal k = 0 exactly, so it is never conditioned.
            # A reveal of a folded target also draws unconditioned opponents.
            target_live = (
                known != ()
                and target >= 0
                and target != seat
                and 0 <= target < len(public.live)
                and public.live[target]
            )
            cache_key = (seed_key, known, target_live, key)
            if equity_cache is not None:
                cached = equity_cache.get(cache_key)
                if cached is not None:
                    return cached
            rng = np.random.default_rng(subseed(master_seed, 3, deal, street, seat, key, salt))
            value = belief_equity(
                hole, board, n_opp, rng, _MC_ITERATIONS[0], known=known, target_live=target_live
            )
            if equity_cache is not None:
                equity_cache[cache_key] = value
            return value

        def pot_odds(self) -> float:
            denom = public.pot + public.to_call
            return 0.0 if denom == 0 else public.to_call / denom

        def __repr__(self) -> str:
            return "<EquityOracle sealed>"

    return _SealedOracle()


# The MC budget is a module constant read by the oracle closure. Tests that
# need a cheap oracle substitute a smaller value explicitly; production always
# uses 400 (Config.mc_iterations).
_MC_ITERATIONS = [400]


def set_mc_iterations(n: int) -> None:
    """Override the oracle Monte Carlo budget (tests and the audit path only)."""
    if n < 1:
        raise ValueError("mc iterations must be positive")
    _MC_ITERATIONS[0] = int(n)


def get_mc_iterations() -> int:
    """Current oracle Monte Carlo budget."""
    return _MC_ITERATIONS[0]


def observation_field_names() -> tuple[str, ...]:
    """Field names of :class:`Observation`, in declaration order."""
    return tuple(f.name for f in fields(Observation))


def observe(state, seat: int) -> Observation:
    """Build the complete policy input for ``seat`` from the engine state.

    This is the single place where a hole card enters an Observation, and it is
    always the acting seat's own two cards. Everything else comes from
    :meth:`PublicView.of`, which cannot represent a hole card at all.
    """
    view = PublicView.of(state, seat)
    public = {name: getattr(view, name) for name in PUBLIC_FIELDS}
    return Observation(hole=tuple(int(c) for c in state.seats[seat].hole), **public)
