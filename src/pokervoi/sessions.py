"""The secondary estimand: 500-hand sessions with stacks persisting.

Upstream's survival question. A seat whose stack falls below the big blind is
frozen and reports its frozen stack (not zero); a session ends early when
fewer than two seats remain. This arm is descriptive and never the headline:
40 pairs give a session-level standard error near 12 bb on a delta of unknown
sign.

Each pair plays the same deal sequence twice, once with k = 0 and once with
k = 2 from preflop. Deals are seeded ``subseed(master_seed, 5, pair, hand)``.
"""

from dataclasses import dataclass

import numpy as np

from pokervoi.belief import PublicView, make_oracle, observe
from pokervoi.config import Config
from pokervoi.design import deal_holes
from pokervoi.game import Seat, run_hand
from pokervoi.policies import STYLE_ORDER, for_name
from pokervoi.rng import generator

SESSIONS_COLUMNS = ("pair", "arm", "net_bb", "hands_played", "frozen_stack", "ruined",
                    "ended_early")


@dataclass
class _Persistent:
    stacks: list[float]
    ruined: list[bool]


def _deck(master_seed: int, pair: int, hand: int, n: int):
    """The pair's deck for one hand; a shuffle, not an iid draw."""
    rng = generator(master_seed, 5, pair, hand)
    deck = np.arange(52, dtype=np.int32)
    rng.shuffle(deck)
    return deck


def _play_session_hand(active, persistent, dealer, deck, config, master_seed, pair, hand, k):
    """One hand of a session; returns the per-seat net in chips."""
    seats = [Seat(persistent.stacks[g], style=STYLE_ORDER[g]) for g in active]
    holes = deal_holes(deck, dealer, len(active))
    for seat, hole in zip(seats, holes):
        seat.hole = hole.copy()
    focal = 0
    focal_pos = active.index(focal) if focal in active else -1
    designated_pos = (focal_pos + 1) % len(active) if focal_pos >= 0 else -1
    known = ()
    target = -1
    if k == 2 and focal_pos >= 0 and designated_pos >= 0:
        target = designated_pos
        known = (int(holes[target][0]), int(holes[target][1]))
    policies = [for_name(s.style) for s in seats]

    def decide(state, idx):
        is_focal = idx == focal_pos and k > 0
        oracle = make_oracle(
            PublicView.of(state, idx),
            (master_seed, pair * 100_000 + hand, state.round_idx, idx, 0),
            known if is_focal else (),
            target if is_focal else -1,
        )
        return policies[idx].act(observe(state, idx), oracle)

    result = run_hand(seats, dealer, deck, config, decide)
    for pos, g in enumerate(active):
        persistent.stacks[g] = result.stacks_after[pos]
    return result.net


def run_session(pair: int, hands: int, master_seed: int, config: Config, k: int) -> dict:
    """Play one arm of one session and return its committed row."""
    persistent = _Persistent(stacks=[config.initial_stack] * 6, ruined=[False] * 6)
    active = list(range(6))
    played = 0
    for hand in range(hands):
        if len(active) < 2:
            break
        dealer = hand % len(active)
        deck = _deck(master_seed, pair, hand, len(active))
        _play_session_hand(active, persistent, dealer, deck, config, master_seed, pair, hand, k)
        played += 1
        frozen = [g for g in active if persistent.stacks[g] < config.bb]
        for g in frozen:
            persistent.ruined[g] = True
        active = [g for g in active if g not in frozen]
    ended_early = played < hands
    focal_stack = persistent.stacks[0]
    return {
        "pair": pair,
        "arm": "k2" if k == 2 else "k0",
        "net_bb": (focal_stack - config.initial_stack) / config.bb,
        "hands_played": played,
        "frozen_stack": focal_stack if persistent.ruined[0] else "",
        "ruined": int(persistent.ruined[0]),
        "ended_early": int(ended_early),
    }


def run_sessions(pairs: int = 40, hands: int = 500, workers: int = 1,
                 master_seed: int = 20261129, config: Config | None = None) -> list[dict]:
    """Run ``pairs`` independent session pairs; deterministic under workers."""
    config = config or Config()
    tasks = [(pair, hands, master_seed, config) for pair in range(pairs)]
    if workers <= 1:
        blocks = [_pair_rows(task) for task in tasks]
    else:
        import multiprocessing as mp

        with mp.Pool(processes=workers) as pool:
            blocks = pool.map(_pair_rows, tasks)
    rows = [row for block in blocks for row in block]
    return sorted(rows, key=lambda r: (r["pair"], r["arm"]))


def _pair_rows(task):
    pair, hands, master_seed, config = task
    return [run_session(pair, hands, master_seed, config, 0),
            run_session(pair, hands, master_seed, config, 2)]
