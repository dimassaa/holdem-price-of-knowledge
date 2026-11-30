"""Deal- and arm-level campaign execution.

One deal is played in every arm on every requested table. The arms share the
deck, button, focal seat, designated opponent, the two hole cards, and -- by
content-keyed oracle seeds -- the uniform keys of every identical decision
state. The k = 2 forks at streets 1-3 start from the k = 0 snapshot, which is
exact because every arm is information-identical before the reveal.

This module contains no analysis: it returns flat rows and per-deal decision
slot counts, and :mod:`pokervoi.stats` / :mod:`pokervoi.campaign` turn them
into the committed summaries.
"""

from dataclasses import dataclass, field
import time

from pokervoi.actions import BET, FOLD, RAISE, Action
from pokervoi.belief import PublicView, make_oracle, observe, set_mc_iterations, state_key
from pokervoi.config import Config
from pokervoi.design import Deal, deal_holes, make_deal
from pokervoi.game import HandResult, Seat, Snapshot, run_hand
from pokervoi.policies import for_name

ARM_ORDER = ("k0", "k1a", "k1b", "k2", "placebo")
FORK_STREETS = (1, 2, 3)
FORK_EQUIVALENTS = {1: 0.55, 2: 0.35, 3: 0.20}

DEALS_COLUMNS = (
    "deal", "block", "focal_seat", "focal_style", "button", "designated_seat",
    "designated_style", "table", "arm", "kind", "parent_arm", "snapshot_street",
    "reveal_street", "k", "hand_equivalents", "net_bb", "baseline_net_bb",
    "target_live", "showdown", "decisions", "aggressive_actions", "folds",
)


@dataclass
class ArmPlay:
    """Everything one arm produced, including the decision slots for matching."""

    arm: str
    table: str
    k: int
    reveal_street: int
    result: HandResult
    focal_slots: list[tuple[int, str]]
    target_live: int
    snapshots: dict[int, Snapshot] = field(default_factory=dict)
    baseline_net_bb: float | None = None
    n_queries: int = 0
    equity_informed: float = 0.0
    equity_control: float = 0.0


def _arm_cards(deal: Deal, arm: str, holes) -> tuple[tuple[int, ...], int, int]:
    """(known cards, target seat, seed salt) for an arm."""
    g = deal.designated_seat
    if arm == "k0":
        return (), -1, 0
    if arm == "k1a":
        return (int(holes[g][0]),), g, 0
    if arm == "k1b":
        return (int(holes[g][1]),), g, 0
    if arm == "k2":
        return (int(holes[g][0]), int(holes[g][1])), g, 0
    if arm == "placebo":
        return (int(holes[deal.focal_seat][1]),), deal.focal_seat, 1
    raise ValueError(f"unknown arm {arm!r}")


def play_arm(
    deal: Deal,
    table: str,
    arm: str,
    config: Config,
    master_seed: int,
    reveal_street: int = 0,
    *,
    capture_snapshots: bool = False,
    start_snapshot: Snapshot | None = None,
    measure_instrument: bool = False,
    decide_factory=None,
    equity_cache: dict | None = None,
) -> ArmPlay:
    """Play one arm of one deal.

    ``decide_factory(seats, focal, designated, known, target, salt, reveal_street)``
    lets the tripwire test substitute a decide callback; production leaves it
    None and the sealed oracle path is used.
    """
    holes = deal_holes(deal.deck, deal.button, len(deal.styles_a))
    styles = deal.styles_a if table == "A" else deal.styles_b
    seats = [Seat(config.initial_stack, style=style) for style in styles]
    for seat, hole in zip(seats, holes):
        seat.hole = hole.copy()

    focal = deal.focal_seat
    designated = deal.designated_seat
    known, target, salt = _arm_cards(deal, arm, holes)
    slots: list[tuple[int, str]] = []
    target_live = {"value": 0, "done": False}
    snapshots: dict[int, Snapshot] = {}
    queries = [0]
    instrument = {"done": False, "informed": 0.0, "control": 0.0}

    policies = [for_name(style) for style in styles]

    def decide(state, idx):
        view = PublicView.of(state, idx)
        is_focal = idx == focal and state.round_idx >= reveal_street
        this_known = known if is_focal else ()
        this_target = target if is_focal else -1
        seed_key = (master_seed, deal.deal, state.round_idx, idx, salt)
        oracle = make_oracle(view, seed_key, this_known, this_target, counter=queries,
                             equity_cache=equity_cache)
        if is_focal and not target_live["done"]:
            target_live["value"] = int(not state.seats[designated].folded)
            target_live["done"] = True
            if measure_instrument and not instrument["done"]:
                hole_now = state.seats[idx].hole
                probe = make_oracle(view, seed_key, this_known, this_target)
                control_oracle = make_oracle(view, seed_key, (), -1)
                instrument["informed"] = probe.equity(hole_now, view.board, view.n_live - 1)
                instrument["control"] = control_oracle.equity(hole_now, view.board, view.n_live - 1)
                instrument["done"] = True
        action = policies[idx].act(observe(state, idx), oracle)
        if is_focal:
            key = state_key(view, state.seats[idx].hole, state.num_opponents(idx))
            slots.append((key, action.kind))
        return action

    if decide_factory is not None:
        decide = decide_factory(seats, focal, designated, known, target, salt, reveal_street)

    def on_street(state, board_index):
        if capture_snapshots and state.round_idx in FORK_STREETS:
            snapshots[state.round_idx] = state.snapshot(board_index)

    result = run_hand(
        seats,
        deal.button,
        deal.deck,
        config,
        decide,
        on_street_start=on_street,
        start_snapshot=start_snapshot,
    )
    k = 0 if arm in ("k0", "placebo") else (1 if arm in ("k1a", "k1b") else 2)
    return ArmPlay(
        arm=arm,
        table=table,
        k=k,
        reveal_street=reveal_street,
        result=result,
        focal_slots=slots,
        target_live=target_live["value"],
        snapshots=snapshots,
        n_queries=queries[0],
        equity_informed=instrument["informed"],
        equity_control=instrument["control"],
    )


def _focal_counts(result: HandResult, focal: int) -> tuple[int, int, int]:
    """(decisions, aggressive actions, folds) for the focal seat."""
    mine = [action for action in result.actions if action[1] == focal]
    aggressive = sum(1 for action in mine if action[2] in (BET, RAISE, "all-in"))
    folds = sum(1 for action in mine if action[2] == FOLD)
    return len(mine), aggressive, folds


def _slot_change(a: ArmPlay, b: ArmPlay) -> tuple[int, int]:
    """(comparable, changed) focal slots between two arms, matched by content."""
    b_actions: dict[int, str] = {}
    for key, kind in b.focal_slots:
        b_actions.setdefault(key, kind)
    comparable = changed = 0
    seen: set[int] = set()
    for key, kind in a.focal_slots:
        if key in seen or key not in b_actions:
            continue
        seen.add(key)
        comparable += 1
        changed += int(b_actions[key] != kind)
    return comparable, changed


def _row(deal: Deal, table: str, play: ArmPlay, kind: str, *, snapshot_street=None,
         baseline_net_bb=None) -> dict:
    focal = deal.focal_seat
    decisions, aggressive, folds = _focal_counts(play.result, focal)
    net = (play.result.stacks_after[focal] - play.result.stacks_before[focal]) / 2.0
    return {
        "deal": deal.deal,
        "block": deal.block,
        "focal_seat": focal,
        "focal_style": deal.styles_a[focal],
        "button": deal.button,
        "designated_seat": deal.designated_seat,
        "designated_style": (deal.styles_a if table == "A" else deal.styles_b)[deal.designated_seat],
        "table": table,
        "arm": play.arm if kind == "full" else f"k2_t{snapshot_street}",
        "kind": kind,
        "parent_arm": "" if kind == "full" else "k0",
        "snapshot_street": "" if kind == "full" else snapshot_street,
        "reveal_street": play.reveal_street,
        "k": play.k,
        "hand_equivalents": 1.0 if kind == "full" else FORK_EQUIVALENTS[snapshot_street],
        "net_bb": net,
        "baseline_net_bb": "" if baseline_net_bb is None else baseline_net_bb,
        "target_live": play.target_live,
        "showdown": int(play.result.showdown),
        "decisions": decisions,
        "aggressive_actions": aggressive,
        "folds": folds,
    }


def run_deal(deal: Deal, config: Config, master_seed: int, tables=("A", "B"),
             with_forks: bool = True, with_placebo: bool = True) -> tuple[list[dict], list[dict]]:
    """Play every arm of one deal; return (summary rows, decision rows)."""
    rows: list[dict] = []
    decision_rows: list[dict] = []
    # One cache per deal: the arms replay shared public states, and the oracle
    # is a deterministic function of the state, so recomputing is pure waste.
    equity_cache: dict = {}
    for table in tables:
        plays: dict[str, ArmPlay] = {}
        arms = [arm for arm in ARM_ORDER if arm != "placebo" or (with_placebo and table == "A")]
        for arm in arms:
            plays[arm] = play_arm(
                deal, table, arm, config, master_seed,
                capture_snapshots=(arm == "k0" and with_forks),
                equity_cache=equity_cache,
            )
            rows.append(_row(deal, table, plays[arm], "full"))

        if with_forks:
            k0 = plays["k0"]
            for street, snap in sorted(k0.snapshots.items()):
                fork = play_arm(
                    deal, table, "k2", config, master_seed,
                    reveal_street=street, start_snapshot=snap,
                    equity_cache=equity_cache,
                )
                fork_baseline = (
                    k0.result.stacks_after[deal.focal_seat]
                    - snap.stacks[deal.focal_seat]
                ) / 2.0
                rows.append(
                    _row(deal, table, fork, "fork", snapshot_street=street,
                         baseline_net_bb=fork_baseline)
                )

        pairs = [("k1-0", ["k1a", "k1b"], plays["k0"]), ("k2-0", ["k2"], plays["k0"])]
        if "placebo" in plays:
            pairs.append(("placebo-0", ["placebo"], plays["k0"]))
        for pair_name, arm_names, control in pairs:
            comparable = changed = 0
            for arm_name in arm_names:
                c, d = _slot_change(plays[arm_name], control)
                comparable += c
                changed += d
            decision_rows.append({
                "deal": deal.deal, "table": table, "arm_pair": pair_name,
                "comparable_slots": comparable, "changed_slots": changed,
            })
    return rows, decision_rows


def _run_ids_task(task):
    """Pool entry point for one chunk; returns its deal count for progress."""
    ids, config, master_seed, tables, with_forks, with_placebo = task
    rows, decisions = _run_ids(ids, config, master_seed, tables, with_forks, with_placebo)
    return len(ids), rows, decisions


def run_campaign(
    n_blocks: int,
    workers: int,
    config: Config | None = None,
    master_seed: int = 20261129,
    tables=("A", "B"),
    *,
    with_forks: bool = True,
    with_placebo: bool = True,
    deal_ids: range | None = None,
    progress=None,
) -> tuple[list[dict], list[dict]]:
    """Run every deal of the campaign and return rows in deterministic order.

    Workers only change wall-clock time: every deal is independently seeded and
    rows are sorted by (deal, table, arm) before being returned, so the
    committed bytes are worker-count invariant.

    ``progress(done_deals, total_deals, elapsed_seconds)`` fires once per
    completed chunk in both the serial and the pooled path. It is the driver's
    only visibility into a multi-thousand-block run, so callers can print the
    live deals/s and extrapolate the remaining wall clock.
    """
    config = config or Config()
    set_mc_iterations(config.mc_iterations)
    ids = list(deal_ids) if deal_ids is not None else list(range(n_blocks * 36))
    chunks = [ids[i : i + 36] for i in range(0, len(ids), 36)]
    started = time.perf_counter()
    done = 0

    if workers <= 1:
        blocks = []
        for chunk in chunks:
            result = _run_ids(chunk, config, master_seed, tables, with_forks, with_placebo)
            blocks.append((len(chunk), *result))
            done += len(chunk)
            if progress is not None:
                progress(done, len(ids), time.perf_counter() - started)
    else:
        import multiprocessing as mp

        tasks = [
            (chunk, config, master_seed, tables, with_forks, with_placebo)
            for chunk in chunks
        ]
        blocks = []
        # Unordered completion is fine: rows are sorted below, so the bytes do
        # not depend on which worker returns first. It is the only way to see
        # per-chunk progress while the pool is still running.
        with mp.Pool(processes=workers) as pool:
            for size, block_rows, block_decisions in pool.imap_unordered(_run_ids_task, tasks):
                blocks.append((size, block_rows, block_decisions))
                done += size
                if progress is not None:
                    progress(done, len(ids), time.perf_counter() - started)
    rows = [row for _, block, _ in blocks for row in block]
    decisions = [row for _, _, block in blocks for row in block]
    rows.sort(key=lambda r: (r["deal"], r["table"], r["arm"]))
    decisions.sort(key=lambda r: (r["deal"], r["table"], r["arm_pair"]))
    return rows, decisions


def _run_ids(ids, config, master_seed, tables, with_forks, with_placebo):
    rows: list[dict] = []
    decisions: list[dict] = []
    for deal_id in ids:
        deal = make_deal(deal_id, master_seed)
        r, d = run_deal(deal, config, master_seed, tables, with_forks, with_placebo)
        rows.extend(r)
        decisions.extend(d)
    return rows, decisions


def run_full(n_blocks: int, workers: int, **kwargs):
    """Campaign entry point used by ``make full``."""
    return run_campaign(n_blocks, workers, **kwargs)
