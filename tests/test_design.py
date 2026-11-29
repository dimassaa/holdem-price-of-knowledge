"""Design balance, fork identity, and the H4 preflop-invariance gate."""

import numpy as np
import pytest

from pokervoi.config import Config
from pokervoi.design import deal_holes, deal_schedule, make_deal
from pokervoi.runner import play_arm, run_deal

MC = 40          # cheap oracle for the structural tests; production is 400
CONFIG = Config(mc_iterations=MC)
SEED = 20261129


def test_seat_button_balance_over_36_deals():
    deals = deal_schedule(36, SEED)
    pairs = {(d.focal_seat, d.button) for d in deals}
    assert len(pairs) == 36
    positions = {(d.focal_seat - d.button) % 6 for d in deals}
    assert positions == set(range(6))
    # Focal position depends on the block only, so style and position are
    # orthogonal across the block: each seat is focal exactly six times.
    assert sorted(d.focal_seat for d in deals) == sorted(list(range(6)) * 6)


def test_designated_opponent_uniform_over_5000():
    offsets = np.zeros(6, dtype=np.int64)
    for deal_id in range(5000):
        deal = make_deal(deal_id, SEED)
        assert deal.designated_seat != deal.focal_seat
        offsets[(deal.designated_seat - deal.focal_seat - 1) % 6] += 1
    # Seat g never equals f, so offset 5 is structurally impossible; the five
    # real cells must be uniform. df = 4, 1 % critical value 13.277 (no scipy).
    assert offsets[5] == 0
    counts = offsets[:5].astype(float)
    chi2 = float(((counts - 1000.0) ** 2 / 1000.0).sum())
    assert chi2 < 13.277, (chi2, counts)


def test_deck_layout_two_cards_clockwise_then_board():
    deck = np.arange(52, dtype=np.int32)
    holes = deal_holes(deck, button=2, n=6)
    assert [int(h[0]) for h in holes] == [8, 10, 0, 2, 4, 6]
    assert [int(h[1]) for h in holes] == [9, 11, 1, 3, 5, 7]
    # The board continues on the same cursor: 12..16 are the flop/turn/river.
    assert list(deck[12:17]) == [12, 13, 14, 15, 16]


def test_fork_prefix_identity():
    deal = make_deal(7, SEED)
    k0 = play_arm(deal, "A", "k0", CONFIG, SEED, capture_snapshots=True)
    assert set(k0.snapshots) <= {1, 2, 3}
    snap = k0.snapshots[1]
    fork = play_arm(deal, "A", "k2", CONFIG, SEED, reveal_street=1, start_snapshot=snap)
    # The fork starts exactly where the control was: same stacks, same board,
    # and its history prefix is the control's pre-flop history.
    assert list(fork.result.stacks_before) == list(snap.stacks)
    assert list(snap.board) == list(fork.result.board[: len(snap.board)])
    assert list(fork.result.actions[: len(snap.history)]) == list(snap.history)
    # A fresh control run reproduces the same snapshot bytes.
    again = play_arm(deal, "A", "k0", CONFIG, SEED, capture_snapshots=True)
    assert list(again.snapshots[1].board) == list(snap.board)
    assert list(again.snapshots[1].stacks) == list(snap.stacks)
    assert tuple(again.snapshots[1].history) == tuple(snap.history)


def test_preflop_invariance_of_blind_policies():
    """H4: the five equity-blind styles never change a preflop action."""
    checked = 0
    for deal_id in range(12):
        deal = make_deal(deal_id, SEED)
        if deal.focal_style == "Mathematician":
            continue                          # the only equity reader preflop
        k0 = play_arm(deal, "A", "k0", CONFIG, SEED)
        k2 = play_arm(deal, "A", "k2", CONFIG, SEED)
        blind = lambda action: action[0] == 0 and deal.styles_a[action[1]] != "Mathematician"
        assert [a for a in k0.result.actions if blind(a)] == [
            a for a in k2.result.actions if blind(a)
        ]
        checked += 1
    assert checked >= 8


def test_preflop_blind_styles_delta0_equals_delta1():
    """The flop fork and the preflop reveal are identical for blind styles."""
    checked = 0
    for deal_id in range(36):
        deal = make_deal(deal_id, SEED)
        if deal.focal_style == "Mathematician":
            continue
        k0 = play_arm(deal, "A", "k0", CONFIG, SEED, capture_snapshots=True)
        if 1 not in k0.snapshots:
            continue                      # hand ended preflop: no flop fork exists
        k2 = play_arm(deal, "A", "k2", CONFIG, SEED)
        snap = k0.snapshots[1]
        fork = play_arm(deal, "A", "k2", CONFIG, SEED, reveal_street=1, start_snapshot=snap)
        focal = deal.focal_seat
        delta0 = (k2.result.stacks_after[focal] - k0.result.stacks_after[focal]) / 2.0
        baseline = (k0.result.stacks_after[focal] - snap.stacks[focal]) / 2.0
        delta1 = (fork.result.stacks_after[focal] - snap.stacks[focal]) / 2.0 - baseline
        assert delta1 == pytest.approx(delta0, abs=1e-12)
        checked += 1
    assert checked >= 10


def test_run_deal_row_shape_and_hand_equivalents():
    # Nine full plays always happen. A fork exists only for a street the k = 0
    # arm actually reached, so a preflop-ending deal has fewer than six forks.
    # This is the one place where the spec's "15 rows and 11.20 he per deal"
    # cannot hold: it assumes every hand reaches the river. The writer asserts
    # the real invariant instead of inventing phantom forks.
    full_rows = fork_rows = he = 0.0
    for deal_id in range(20):
        deal = make_deal(deal_id, SEED)
        rows, _ = run_deal(deal, CONFIG, SEED, tables=("A", "B"))
        full = [r for r in rows if r["kind"] == "full"]
        forks = [r for r in rows if r["kind"] == "fork"]
        assert len(full) == 9
        assert len(forks) <= 6
        assert sum(r["hand_equivalents"] for r in rows) == pytest.approx(
            9 + sum(r["hand_equivalents"] for r in forks)
        )
        full_rows += len(full)
        fork_rows += len(forks)
        he += sum(r["hand_equivalents"] for r in rows)
    assert full_rows == 180 and fork_rows > 0 and he < 20 * 11.20
    assert {row["kind"] for row in rows} == {"full", "fork"}
    # Decision rows: k1-0 and k2-0 on both tables, placebo-0 on table A only.
    deal = make_deal(5, SEED)
    rows, decision_rows = run_deal(deal, CONFIG, SEED, tables=("A", "B"))
    assert len(decision_rows) == 5
    assert {r["arm_pair"] for r in decision_rows} == {"k1-0", "k2-0", "placebo-0"}
    for row in rows:
        assert set(row) == {
            "deal", "block", "focal_seat", "focal_style", "button", "designated_seat",
            "designated_style", "table", "arm", "kind", "parent_arm", "snapshot_street",
            "reveal_street", "k", "hand_equivalents", "net_bb", "baseline_net_bb",
            "target_live", "showdown", "decisions", "aggressive_actions", "folds",
        }
        if row["kind"] == "full":
            assert row["baseline_net_bb"] == ""
        else:
            assert row["parent_arm"] == "k0"
