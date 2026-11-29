"""The hand and betting engine.

Ported from ``poker/game.py`` at the pinned upstream commit, with three
deliberate additions required by the experiment:

* ``snapshot()`` / ``restore()`` -- exact state capture at a street boundary,
  used to fork the ``k = 2`` reveals at streets 1-3 from the ``k = 0`` arm;
* a ``decide`` callback -- the engine never imports a policy, so scripted
  tests and the sealed production path share one betting implementation;
* ``PublicView.of`` -- the only state a policy can ever see.

All pot math lives here. Policies emit Actions and nothing else.
"""

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from pokervoi.actions import ALLIN, BET, CALL, CHECK, FOLD, RAISE, Action
from pokervoi.config import Config
from pokervoi.evaluator import hand_score


@dataclass
class Seat:
    """Mutable seat inside one hand. ``hole`` is replaceable for the tripwire."""

    stack: int
    hole: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.int32))
    folded: bool = False
    all_in: bool = False
    contributed: int = 0
    style: str = ""


@dataclass
class GameState:
    seats: list[Seat]
    dealer_pos: int
    config: Config
    board: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.int32))
    round_idx: int = 0
    pot: int = 0
    round_bets: dict[int, int] = field(default_factory=dict)
    aggro_count: int = 0
    history: list[tuple[int, int, str, int]] = field(default_factory=list)
    preflop_raise_by: int = -1
    last_full_raise: int = 0

    # ---- queries ---------------------------------------------------------
    def to_call(self, idx: int) -> int:
        """Chips this seat must add to match the highest wager this street."""
        open_bet = max(self.round_bets.values(), default=0)
        return max(0, open_bet - self.round_bets.get(idx, 0))

    def num_opponents(self, idx: int) -> int:
        """Non-folded seats other than ``idx`` (all-in seats still count)."""
        return sum(1 for i, s in enumerate(self.seats) if i != idx and not s.folded)

    def live_indices(self) -> list[int]:
        return [i for i, s in enumerate(self.seats) if not s.folded]

    def can_raise(self) -> bool:
        """Aggression cap: at most ``max_aggressions`` bet/raise events."""
        return self.aggro_count < self.config.max_aggressions

    # ---- capture / restore ----------------------------------------------
    def snapshot(self, board_index: int) -> "Snapshot":
        """Deep-copy every mutable field. ``board_index`` resumes deck dealing."""
        return Snapshot(
            stacks=tuple(s.stack for s in self.seats),
            holes=tuple(np.array(s.hole, copy=True) for s in self.seats),
            folded=tuple(s.folded for s in self.seats),
            all_in=tuple(s.all_in for s in self.seats),
            contributed=tuple(s.contributed for s in self.seats),
            board=np.array(self.board, copy=True),
            round_idx=self.round_idx,
            pot=self.pot,
            round_bets=tuple(sorted(self.round_bets.items())),
            aggro_count=self.aggro_count,
            history=tuple(self.history),
            preflop_raise_by=self.preflop_raise_by,
            last_full_raise=self.last_full_raise,
            board_index=board_index,
        )

    def restore(self, snap: "Snapshot") -> None:
        """Mutate this state and its seats back to ``snap`` exactly."""
        for seat, stack, hole, folded, all_in, contributed in zip(
            self.seats, snap.stacks, snap.holes, snap.folded, snap.all_in, snap.contributed
        ):
            seat.stack = stack
            seat.hole = np.array(hole, copy=True)
            seat.folded = folded
            seat.all_in = all_in
            seat.contributed = contributed
        self.board = np.array(snap.board, copy=True)
        self.round_idx = snap.round_idx
        self.pot = snap.pot
        self.round_bets = dict(snap.round_bets)
        self.aggro_count = snap.aggro_count
        self.history = list(snap.history)
        self.preflop_raise_by = snap.preflop_raise_by
        self.last_full_raise = snap.last_full_raise


@dataclass(frozen=True)
class Snapshot:
    """Immutable street-boundary state; see :meth:`GameState.snapshot`."""

    stacks: tuple[int, ...]
    holes: tuple[np.ndarray, ...]
    folded: tuple[bool, ...]
    all_in: tuple[bool, ...]
    contributed: tuple[int, ...]
    board: np.ndarray
    round_idx: int
    pot: int
    round_bets: tuple[tuple[int, int], ...]
    aggro_count: int
    history: tuple[tuple[int, int, str, int], ...]
    preflop_raise_by: int
    last_full_raise: int
    board_index: int


def starting_bets(state: GameState) -> None:
    """Post the blinds: button = SB, next seat = BB, capped at stack."""
    n = len(state.seats)
    sb_idx = state.dealer_pos
    bb_idx = (state.dealer_pos + 1) % n
    state.round_bets = {}
    state.preflop_raise_by = -1
    state.last_full_raise = state.config.bb
    for idx, amount in ((sb_idx, state.config.sb), (bb_idx, state.config.bb)):
        paid = min(state.seats[idx].stack, amount)
        state.seats[idx].stack -= paid
        state.seats[idx].contributed += paid
        state.round_bets[idx] = paid
    state.pot = 0


def max_raise_amount(state: GameState, player_idx: int) -> int:
    """Pot-limit maximum *total wager*: prior pot + street bets + 2 x to_call."""
    return state.pot + sum(state.round_bets.values()) + 2 * state.to_call(player_idx)


def _first_actor(state: GameState) -> int:
    """Preflop first actor is left of the BB; postflop left of the button.

    Heads-up the formula collapses to the button preflop, which is the
    upstream rule (button posts SB and acts first).
    """
    n = len(state.seats)
    if state.round_idx == 0:
        return (state.dealer_pos + 2) % n if n >= 3 else state.dealer_pos
    return (state.dealer_pos + 1) % n


def _round_finished(state: GameState) -> bool:
    open_bet = max(state.round_bets.values(), default=0)
    for idx, seat in enumerate(state.seats):
        if seat.folded or seat.all_in:
            continue
        if state.round_bets.get(idx, 0) < open_bet:
            return False
    return True


def _validate(state: GameState, idx: int, action: Action) -> None:
    kind = action.kind
    owed = state.to_call(idx)
    seat = state.seats[idx]
    if kind == CHECK and owed != 0:
        raise ValueError("check with a bet outstanding")
    if kind == BET:
        if owed != 0:
            raise ValueError("bet into a live bet")
        if not state.can_raise():
            raise ValueError("aggression cap reached")
        paid = min(action.amount, seat.stack, max_raise_amount(state, idx))
        if paid < state.config.min_bet:
            raise ValueError("bet below the minimum")
    if kind == RAISE:
        if owed == 0:
            raise ValueError("raise with no bet to raise")
        if not state.can_raise():
            raise ValueError("aggression cap reached")
        gross = min(action.amount, max_raise_amount(state, idx)) - state.round_bets.get(idx, 0)
        if gross > seat.stack:
            raise ValueError("raise above stack")
        if gross < state.last_full_raise and gross != seat.stack:
            raise ValueError("raise below the minimum increment")


def run_betting_round(state: GameState, decide: Callable[[GameState, int], Action]) -> None:
    """Execute one street, including the short-all-in reopen rule.

    The walk advances seat by seat; a seat acts again only when the open wager
    increased after its last action. A match at the current wager closes the
    street, so a player with nothing to do is never asked to act twice.
    """
    n = len(state.seats)
    idx = _first_actor(state)
    state.last_full_raise = state.config.bb
    acted_at: dict[int, int] = {}
    safety = 0
    while True:
        safety += 1
        if safety > n * 8:
            raise RuntimeError("betting round did not converge")
        open_bet = max(state.round_bets.values(), default=0)
        if len(state.live_indices()) <= 1:
            break
        if _round_finished(state) and (
            open_bet == acted_at.get(idx)
            or all(s.folded or s.all_in for s in state.seats)
        ):
            break
        seat = state.seats[idx]
        if seat.folded or seat.all_in:
            idx = (idx + 1) % n
            continue

        action = decide(state, idx)
        if not isinstance(action, Action):
            action = Action(*action)
        _validate(state, idx, action)
        kind = action.kind
        owed = state.to_call(idx)

        if kind == FOLD:
            seat.folded = True
            state.history.append((state.round_idx, idx, FOLD, 0))
        elif kind == CHECK:
            state.history.append((state.round_idx, idx, CHECK, 0))
        else:
            if kind == CALL:
                paid = min(seat.stack, owed)
            elif kind == ALLIN:
                paid = seat.stack
            elif kind == BET:
                paid = min(action.amount, seat.stack, max_raise_amount(state, idx))
            else:  # RAISE
                paid = min(action.amount, max_raise_amount(state, idx)) - state.round_bets.get(idx, 0)
            paid = min(paid, seat.stack)
            seat.stack -= paid
            seat.contributed += paid
            state.round_bets[idx] = state.round_bets.get(idx, 0) + paid
            if seat.stack == 0:
                seat.all_in = True
            if kind in (BET, RAISE):
                state.aggro_count += 1
                if paid >= state.last_full_raise:
                    state.last_full_raise = paid
                if state.round_idx == 0:
                    state.preflop_raise_by = idx
            state.history.append((state.round_idx, idx, kind, paid))

        acted_at[idx] = open_bet if kind in (FOLD, CHECK) else max(state.round_bets.values())
        idx = (idx + 1) % n

    state.pot += sum(state.round_bets.values())
    state.round_bets = {}


@dataclass
class SidePot:
    """A pot layer and the seats eligible to win it."""

    amount: int
    eligible: tuple[int, ...]


def build_side_pots(seats: list[Seat]) -> list[SidePot]:
    """Layered side pots from total contributions (folded money included).

    Level widths count every contributor; eligibility excludes folded seats.
    A layer nobody live covers is dead money and rolls into the layer below,
    so the amounts always sum to total contributions.
    """
    contrib = [s.contributed for s in seats]
    levels = sorted({c for c in contrib if c > 0})
    pots: list[SidePot] = []
    prev = 0
    dead = 0
    for level in levels:
        width = level - prev
        layer = width * sum(1 for c in contrib if c >= level)
        eligible = tuple(
            i for i, c in enumerate(contrib) if c >= level and not seats[i].folded
        )
        if eligible:
            pots.append(SidePot(amount=layer + dead, eligible=eligible))
            dead = 0
        else:
            dead += layer
        prev = level
    if dead and pots:
        pots[-1] = SidePot(amount=pots[-1].amount + dead, eligible=pots[-1].eligible)
    elif dead:
        pots = [SidePot(amount=dead, eligible=tuple())]
    return pots or [SidePot(0, tuple())]


def _winner_indices(scores: dict[int, int], eligible: tuple[int, ...]) -> tuple[int, ...]:
    best = max(scores[i] for i in eligible)
    return tuple(i for i in eligible if scores[i] == best)


def pay_out(state: GameState, scores: dict[int, int]) -> None:
    """Distribute every layer to its best eligible hand; ties split as floats."""
    for pot in build_side_pots(state.seats):
        if not pot.eligible:
            continue
        winners = _winner_indices(scores, pot.eligible)
        share = pot.amount / len(winners)
        for winner in winners:
            state.seats[winner].stack += share


@dataclass
class HandResult:
    """Immutable record of one complete hand."""

    dealer_pos: int
    board: np.ndarray
    stacks_before: list[int]
    stacks_after: list[int]
    net: list[float]
    pot_total: int
    actions: list[tuple[int, int, str, int]]
    showdown: bool
    winners: tuple[int, ...]


def _deal_board(state: GameState, deck: np.ndarray, board_index: int) -> int:
    """Deal the board up to the current street's length; return the new cursor."""
    target = {0: 0, 1: 3, 2: 4, 3: 5}[state.round_idx]
    missing = target - len(state.board)
    if missing:
        state.board = np.concatenate([state.board, deck[board_index : board_index + missing]])
        board_index += missing
    return board_index


def run_hand(
    seats: list[Seat],
    dealer_pos: int,
    deck: np.ndarray,
    config: Config,
    decide: Callable[[GameState, int], Action] | None = None,
    *,
    actions_override: dict[int, dict[int, tuple[str, int]]] | None = None,
    on_street_start: Callable[[GameState, int], None] | None = None,
    start_snapshot: Snapshot | None = None,
) -> HandResult:
    """Play one hand from the preflop deal or from a captured snapshot.

    ``decide`` receives the state and the acting seat; ``actions_override``
    scripts a street for rule tests. ``on_street_start`` fires after the
    street's board cards are dealt and before its first action -- the moment
    the spec fixes for a reveal and for the ``k = 0`` forks.
    """
    if decide is None and actions_override is None:
        raise ValueError("run_hand needs a decide callback or an action script")

    if start_snapshot is None:
        state = GameState(seats=seats, dealer_pos=dealer_pos, config=config)
        board_index = 2 * len(seats)          # holes are dealt by the caller
    else:
        state = GameState(seats=seats, dealer_pos=dealer_pos, config=config)
        state.restore(start_snapshot)
        board_index = start_snapshot.board_index

    before = [s.stack for s in seats]
    first_street = state.round_idx

    for street in range(first_street, 4):
        state.round_idx = street
        if street == 0:
            starting_bets(state)
        elif start_snapshot is not None and street == first_street:
            pass                              # snapshot already carries the street state
        else:
            state.round_bets = {}

        if len(state.live_indices()) <= 1:
            break
        board_index = _deal_board(state, deck, board_index)
        if on_street_start is not None:
            on_street_start(state, board_index)

        actable = [i for i, s in enumerate(state.seats) if not s.folded and not s.all_in]
        if len(actable) <= 1:
            continue

        if actions_override is not None:
            script = actions_override.get(street)
            if script is None:
                raise KeyError(f"no scripted actions for street {street}")
            decide_street = lambda st, i, _script=script: Action(*_script[i])  # noqa: E731
        else:
            decide_street = decide
        run_betting_round(state, decide_street)

    survivors = state.live_indices()
    showdown = False
    winners: tuple[int, ...] = ()
    if len(survivors) == 1:
        winner = survivors[0]
        state.seats[winner].stack += state.pot + sum(state.round_bets.values())
        winners = (winner,)
    elif len(survivors) == 0:
        winner = (state.dealer_pos + 1) % len(state.seats)
        state.seats[winner].stack += state.pot + sum(state.round_bets.values())
        winners = (winner,)
    else:
        while len(state.board) < 5:
            state.board = np.concatenate([state.board, deck[board_index : board_index + 1]])
            board_index += 1
        scores = {
            i: hand_score(np.concatenate([s.hole, state.board]))
            for i, s in enumerate(state.seats)
            if not s.folded
        }
        pay_out(state, scores)
        best = max(scores.values())
        winners = tuple(i for i, score in scores.items() if score == best)
        showdown = True

    return HandResult(
        dealer_pos=dealer_pos,
        board=state.board,
        stacks_before=before,
        stacks_after=[s.stack for s in seats],
        net=[s.stack - b for s, b in zip(seats, before)],
        pot_total=sum(s.contributed for s in seats),
        actions=list(state.history),
        showdown=showdown,
        winners=winners,
    )
