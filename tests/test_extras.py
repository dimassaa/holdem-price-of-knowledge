"""Session arm, MC audit and semi-bluff ablation, at test scale."""

import math

from pokervoi.campaign import ablation, audit_mc, calibrate
from pokervoi.config import Config
from pokervoi.sessions import run_sessions


def test_sessions_rows_and_worker_determinism():
    one = run_sessions(2, 20, workers=1, master_seed=20261129)
    two = run_sessions(2, 20, workers=2, master_seed=20261129)
    assert one == two
    assert len(one) == 4
    assert {row["arm"] for row in one} == {"k0", "k2"}
    for row in one:
        assert 0 <= row["hands_played"] <= 20
        assert -100 <= row["net_bb"] <= 400
        assert row["ended_early"] in (0, 1)
        assert row["ruined"] in (0, 1)


def test_audit_mc_small_runs_and_uses_pilot_threshold():
    out = audit_mc(Config(mc_iterations=40), 20261129, n_deals=200)
    assert out["status"] == "run" and out["deals"] == 2
    assert 0.0 <= out["agreement_1600"] <= 1.0
    assert 0.0 <= out["agreement_200"] <= 1.0
    assert out["threshold"] == 0.99 or out["threshold"] > 0.90
    assert "delta_2_0_1600" in out and "delta_2_0_400" in out


def test_ablation_small_runs():
    out = ablation(Config(mc_iterations=40), 20261129, deals=6)
    assert out["deals"] == 6
    assert math.isfinite(out["delta_with"])
    assert -100 <= out["delta_with"] <= 100
    assert -100 <= out["delta_without"] <= 100


def test_calibration_projects_within_budget():
    out = calibrate(Config(mc_iterations=40), 20261129, workers=1)
    assert out["hand_equivalents"] > 0
    assert out["seconds_per_hand_core"] > 0
    assert out["seconds_per_hand_wall"] == out["seconds_per_hand_core"]
    assert 0 < out["n_blocks"] < 100_000
    assert out["projected_minutes"] <= 45.0
