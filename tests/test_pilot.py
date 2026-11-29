"""Sizing rule, audit threshold, and the committed pilot regression."""

import json
from pathlib import Path

import pytest

from pokervoi.pilot import (
    audit_threshold,
    load_pilot,
    sigma_from_rows,
    size_blocks,
)

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "artifacts" / "summaries" / "pilot.csv"
PILOT_META = ROOT / "artifacts" / "summaries" / "pilot.json"


def test_size_blocks_matches_rule():
    base = size_blocks(4.64, 0.0174)
    assert base.n_blocks == 2700
    assert not base.underpowered
    assert base.resolution_bb == pytest.approx(0.135, abs=0.001)
    assert base.fallback_resolution_bb == pytest.approx(0.270, abs=0.002)

    slow = size_blocks(6.5, 0.0174)
    assert slow.n_blocks == 2700 and slow.underpowered

    assert size_blocks(4.64, 0.0191).n_blocks == 2459
    assert size_blocks(4.64, 0.0174, table_b_premium=0.20).n_blocks == 2474


def test_size_blocks_never_exceeds_budget():
    for cost in (0.003, 0.005, 0.010, 0.0174, 0.025, 0.040):
        for premium in (0.0, 0.20):
            sizing = size_blocks(4.64, cost, table_b_premium=premium)
            assert sizing.projected_minutes <= 45.0, (cost, premium, sizing)
    assert size_blocks(4.64, 0.0174).projected_minutes == pytest.approx(39.8, abs=0.2)


def test_audit_threshold_rule():
    assert audit_threshold(0.995) == pytest.approx(0.985)
    assert audit_threshold(0.95) == pytest.approx(0.94)
    assert audit_threshold(0.90) == pytest.approx(0.90)
    assert audit_threshold(0.70) == pytest.approx(0.90)


def test_pilot_csv_schema_and_arms():
    assert PILOT.is_file(), "committed pilot.csv is required"
    rows = load_pilot(PILOT)
    assert {row["table"] for row in rows} == {"A"}
    counts = {}
    for row in rows:
        counts[row["arm"]] = counts.get(row["arm"], 0) + 1
        assert row["focal_style"] in {"Tight", "Loose", "Aggressive", "Passive",
                                      "Mathematician", "Adaptive"}
        assert 0 <= row["target_live"] <= 1
        assert row["n_queries"] >= 0
        assert -200 <= row["net_bb"] <= 200
        assert 0.0 <= row["equity_informed"] <= 1.0
        assert 0.0 <= row["equity_control"] <= 1.0
    for arm in ("k0", "k1a", "k1b", "k2"):
        assert counts[arm] == 2160
    for arm in ("k2_t1", "k2_t2", "k2_t3"):
        assert 0 < counts.get(arm, 0) <= 2160


@pytest.mark.slow
def test_pilot_sigma_within_25pct():
    """The committed pilot reproduces its frozen planning sigma within 25 %."""
    assert PILOT.is_file() and PILOT_META.is_file()
    meta = json.loads(PILOT_META.read_text(encoding="utf-8"))
    measured = sigma_from_rows(load_pilot(PILOT))
    assert measured == pytest.approx(meta["sigma_max"], rel=0.25)
    assert meta["audit_threshold"] == pytest.approx(audit_threshold(meta["pilot_agreement"]))
