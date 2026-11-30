"""Headline regressions: a 12-deal byte pin, the eta identity, the smoke anchor."""

import csv
import hashlib
import json
from collections import defaultdict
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
FULL_SUMMARIES = ROOT / "artifacts" / "summaries"
FULL_PIN = json.loads((DATA / "headline_full.json").read_text(encoding="utf-8"))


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


def test_committed_headline_matches_deals_and_pin():
    """The Phase C artifact: per-style eta is the committed deal-level mean.

    Catches: a wrong k = 1 average, a mislabelled arm, a style filter that
    reads the designated rather than the focal style, or a summary column that
    no longer regenerates from ``deals.csv``. Tolerances are explicit: 1e-8
    against the deal rows (which are written at ten significant digits) and
    1e-9 against the pin (which keeps ten significant digits of the committed
    summary).
    """
    sums = defaultdict(lambda: defaultdict(float))
    counts = defaultdict(lambda: defaultdict(int))
    with open(FULL_SUMMARIES / "deals.csv", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        index = {name: column for column, name in enumerate(next(reader))}
        for row in reader:
            if row[index["table"]] != "A" or row[index["kind"]] != "full":
                continue
            arm = row[index["arm"]]
            if arm not in ("k0", "k1a", "k1b", "k2"):
                continue
            style = row[index["focal_style"]]
            sums[style][arm] += float(row[index["net_bb"]])
            counts[style][arm] += 1

    with open(FULL_SUMMARIES / "styles.csv", encoding="utf-8", newline="") as handle:
        committed = {row["style"]: row for row in csv.DictReader(handle)}
    assert set(committed) == set(FULL_PIN["styles"]) == set(sums)

    for style, pinned in FULL_PIN["styles"].items():
        for arm in ("k0", "k1a", "k1b", "k2"):
            assert counts[style][arm] == pinned["n_deals"] == 16_200
        mean = {arm: sums[style][arm] / counts[style][arm] for arm in sums[style]}
        eta = mean["k2"] - mean["k0"]
        d10 = 0.5 * (mean["k1a"] + mean["k1b"]) - mean["k0"]
        d21 = mean["k2"] - 0.5 * (mean["k1a"] + mean["k1b"])
        row = committed[style]
        assert eta == pytest.approx(pinned["eta_bb"], abs=1e-9)
        assert eta == pytest.approx(float(row["eta_bb"]), abs=1e-8)
        assert d10 == pytest.approx(float(row["delta_1_0_bb"]), abs=1e-8)
        assert d21 == pytest.approx(float(row["delta_2_1_bb"]), abs=1e-8)
        assert eta == pytest.approx(d10 + d21, abs=1e-12)
        assert float(row["eta_ci_lo"]) < eta < float(row["eta_ci_hi"])
        assert int(row["n_deals"]) == 16_200
        assert int(row["informative"]) == 1
        assert float(row["decision_change_rate"]) >= 0.01

    pooled = FULL_PIN["pooled_k2_0"]
    with open(FULL_SUMMARIES / "contrasts.csv", encoding="utf-8", newline="") as handle:
        row = [r for r in csv.DictReader(handle)
               if r["contrast"] == "k2-0" and r["style"] == "all"][0]
    assert float(row["estimate_bb"]) == pytest.approx(pooled["estimate_bb"], abs=1e-9)
    assert float(row["ci_lo"]) == pytest.approx(pooled["ci_lo"], abs=1e-9)
    assert float(row["ci_hi"]) == pytest.approx(pooled["ci_hi"], abs=1e-9)
    assert int(row["n_deals"]) == 97_200

    gate = FULL_PIN["placebo_pooled"]
    with open(FULL_SUMMARIES / "placebo.csv", encoding="utf-8", newline="") as handle:
        row = [r for r in csv.DictReader(handle) if r["scope"] == "all"][0]
    assert float(row["estimate_bb"]) == pytest.approx(gate["estimate_bb"], abs=1e-9)
    assert float(row["margin"]) == pytest.approx(0.06)
    assert float(row["ci_lo"]) > -0.06 and float(row["ci_hi"]) < 0.06
    assert max(float(row["p_lo"]), float(row["p_hi"])) <= 0.025
    assert int(row["equivalent"]) == 1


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
