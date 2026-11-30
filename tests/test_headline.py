"""Headline regressions: a 12-deal byte pin, the committed headline, the smoke anchor."""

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
from pokervoi.summary_io import read_csv_rows

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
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
    for row in read_csv_rows(FULL_SUMMARIES / "deals.csv"):
        if row["table"] != "A" or row["kind"] != "full":
            continue
        arm = row["arm"]
        if arm not in ("k0", "k1a", "k1b", "k2"):
            continue
        style = row["focal_style"]
        sums[style][arm] += float(row["net_bb"])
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


def test_placebo_tost_recomputed_from_deal_rows():
    """Gate P is recomputed from the placebo and k0 deal rows, not trusted.

    Reads ``artifacts/summaries/deals.csv[.gz]``, pairs the two arms by deal,
    and runs its own percentile bootstrap TOST (2,000 resamples) rather than
    reading the pipeline's ``placebo.csv`` verdict.  Catches a summary that
    disagrees with its source, a placebo arm replaced by the k0 rows, and a
    TOST wired to the wrong contrast.  Unmarked, so `make test` and CI run it.
    """
    from pokervoi.summary_io import open_summary

    by_deal: dict[int, dict[str, float]] = {}
    with open_summary(FULL_SUMMARIES / "deals.csv") as handle:
        for row in csv.DictReader(handle):
            if (row["table"] == "A" and row["kind"] == "full"
                    and row["arm"] in ("k0", "placebo")):
                by_deal.setdefault(int(row["deal"]), {})[row["arm"]] = float(row["net_bb"])
    deals = sorted(d for d, arms in by_deal.items() if {"k0", "placebo"} <= arms.keys())
    assert len(deals) == 97_200
    deltas = np.array([by_deal[d]["placebo"] - by_deal[d]["k0"] for d in deals])
    # A mislabelled placebo arm that reuses k0 would make every delta exactly
    # zero; the real sham reveal draws different Monte Carlo uniforms.
    assert np.count_nonzero(deltas) > 1_000 and np.abs(deltas).max() > 1.0

    margin, resamples = 0.06, 2_000
    means = np.empty(resamples, dtype=np.float64)
    rng = np.random.default_rng([20261129, 4, 2])  # same policy, own draw order
    for start in range(0, resamples, 200):
        stop = min(resamples, start + 200)
        idx = rng.integers(0, len(deltas), size=(stop - start, len(deltas)),
                           dtype=np.int32)
        means[start:stop] = deltas[idx].mean(axis=1)
    p_lo = float(np.mean(means <= -margin))
    p_hi = float(np.mean(means >= margin))
    lo, hi = np.percentile(means, [2.5, 97.5])
    assert p_lo <= 0.025 and p_hi <= 0.025, (
        f"placebo shifted beyond the {margin} equivalence margin: campaign void "
        f"(p_lo={p_lo:.4f}, p_hi={p_hi:.4f})"
    )
    assert lo > -margin and hi < margin
    assert float(deltas.mean()) == pytest.approx(0.02635202332, abs=1e-8)
    with open(FULL_SUMMARIES / "placebo.csv", encoding="utf-8", newline="") as handle:
        pooled = [r for r in csv.DictReader(handle) if r["scope"] == "all"][0]
    assert float(pooled["estimate_bb"]) == pytest.approx(float(deltas.mean()), abs=1e-8)
    assert float(pooled["margin"]) == pytest.approx(margin)
