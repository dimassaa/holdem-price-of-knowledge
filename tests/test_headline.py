"""Headline regressions: a 12-deal byte pin, the eta identity, the smoke anchor."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from pokervoi.campaign import DEALS_COLUMNS, build_summaries, write_csv
from pokervoi.config import Config
from pokervoi.design import Design
from pokervoi.runner import run_campaign

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
REFERENCE = DATA / "reference"
HEADLINE = json.loads((DATA / "headline.json").read_text(encoding="utf-8"))
SMOKE = json.loads((DATA / "smoke_reference.json").read_text(encoding="utf-8"))


def _twelve_deals():
    rows, decisions = run_campaign(1, 1, Config(), 20261129, tables=("A",),
                                   with_forks=True, deal_ids=range(12))
    return rows, decisions


def test_twelve_deals_bytes(tmp_path):
    """Catches any change to the deck, seeds, arm order or float formatting.

    Names the caught change: a shifted reveal column, a reordered arm, a
    different state key, or a formatting change all alter this digest.
    """
    rows, _ = _twelve_deals()
    path = tmp_path / "deals.csv"
    write_csv(path, DEALS_COLUMNS, rows)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == HEADLINE["sha256_deals_12"]


def test_headline_eta_per_style_pinned():
    """eta must equal the direct arm difference and the committed pin.

    Catches: an aggregation that averages the k = 1 arms wrongly (eta would
    no longer equal d10 + d21) or a summary that reads a different arm.
    """
    import csv

    with open(REFERENCE / "summaries" / "deals.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    net = {}
    for row in rows:
        if row["kind"] == "full":
            net.setdefault(row["arm"], {})[int(row["deal"])] = float(row["net_bb"])
    # Filter deals by the style recorded on the full rows.
    style_of = {}
    for row in rows:
        style_of[int(row["deal"])] = row["focal_style"]
    for style, pinned in HEADLINE["styles"].items():
        deals = sorted(d for d in net["k2"] if style_of.get(d) == style)
        eta = float(np.mean([net["k2"][d] - net["k0"][d] for d in deals]))
        d10 = float(np.mean([0.5 * ((net["k1a"][d] - net["k0"][d])
                                   + (net["k1b"][d] - net["k0"][d])) for d in deals]))
        d21 = float(np.mean([net["k2"][d] - 0.5 * (net["k1a"][d] + net["k1b"][d])
                             for d in deals]))
        assert eta == pytest.approx(pinned["eta_bb"], abs=1e-8)
        assert d10 == pytest.approx(pinned["delta_1_0_bb"], abs=1e-8)
        assert d21 == pytest.approx(pinned["delta_2_1_bb"], abs=1e-8)
        assert eta == pytest.approx(d10 + d21, abs=1e-12)


def test_smoke_delta_within_reference_ci():
    """A 180-deal A run must land inside the 1,800-deal MC-40 reference CI.

    Also recomputes the estimate naively from the deal rows, so a summary that
    disagrees with its own source fails here.
    """
    config = Config(mc_iterations=SMOKE["mc_iterations"])
    rows, decisions = run_campaign(5, 1, config, 20261129, tables=("A",), with_forks=False)
    k2 = {r["deal"]: r["net_bb"] for r in rows if r["arm"] == "k2"}
    k0 = {r["deal"]: r["net_bb"] for r in rows if r["arm"] == "k0"}
    common = sorted(set(k2) & set(k0))
    naive = float(np.mean([k2[d] - k0[d] for d in common]))
    assert SMOKE["ci99_lo"] <= naive <= SMOKE["ci99_hi"]
    bundle = build_summaries(rows, decisions, 20261129, Design(n_blocks=5, tables=("A",)),
                             resamples=300)
    pooled = [r for r in bundle.contrasts if r["contrast"] == "k2-0" and r["style"] == "all"][0]
    assert pooled["estimate_bb"] == pytest.approx(naive, abs=1e-9)
    assert abs(naive) < 0.6, "smoke CI excluding this band would signal a bug (spec 4.6)"


@pytest.mark.slow
def test_placebo_tost_within_margin():
    """Gate P on the committed full campaign: TOST at alpha 0.025, m = 0.06.

    Deselected by `make test`; it is a campaign gate, not a unit test. Runs
    after `make full`, when artifacts/summaries/placebo.csv exists.
    """
    import csv

    path = ROOT / "artifacts" / "summaries" / "placebo.csv"
    if not path.is_file():
        pytest.skip("full campaign not run yet")
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    pooled = [r for r in rows if r["scope"] == "all"][0]
    assert float(pooled["margin"]) == pytest.approx(0.06)
    assert max(float(pooled["p_lo"]), float(pooled["p_hi"])) <= 0.025, (
        "placebo shifted beyond the 0.06 equivalence margin: campaign void"
    )
