"""Pilot, block sizing and the audit threshold.

The sizing rule is frozen in the preregistration before the campaign: the
declared 2,700 blocks are rescaled by the ratio of measured cost to the
reference cost (17.4 ms per played hand, 11.20 hand-equivalents per deal).
Because blocks scale inversely with cost, the projected compute is constant;
the returned projection is reported so a slow machine fails loudly instead
of silently truncating n.

The pilot runs on table A only, seven arms: k0, k1a, k1b, k2 at the preflop
and the k = 2 forks at streets 1-3. It owns only its variances; its 2,160
deals are far too few to carry evidential weight.
"""

from dataclasses import dataclass
import json
import math

import numpy as np

from pokervoi.belief import set_mc_iterations
from pokervoi.config import Config
from pokervoi.design import make_deal
from pokervoi.runner import play_arm
from pokervoi.stats import slot_counts

# Reference machine numbers fixed by the spec's budget arithmetic.
B_REFERENCE = 2700
REF_HAND_SECONDS = 0.0174
REF_HE_A = 6.10
REF_HE_B = 5.10
CORES = 12
OVERHEAD = 1.4
BUDGET_MINUTES = 45.0
KILL_SIGMA = 6.5
N_PER_STYLE = 16_200
N_PER_STYLE_FALLBACK = 4_050
Z_HOLM_A = 2.865260      # z(1 - 0.05 / (2 * 12)), Holm's smallest threshold
Z_POWER = 0.841621       # z(0.80)
OPTIMISTIC_SIGMA = 3.8

PILOT_COLUMNS = (
    "deal", "arm", "reveal_street", "table", "focal_style", "designated_style",
    "target_live", "net_bb", "n_queries", "equity_informed", "equity_control",
)


@dataclass(frozen=True)
class Sizing:
    """Result of applying the frozen sizing rule to a measured cost."""

    n_blocks: int
    underpowered: bool
    resolution_bb: float
    fallback_resolution_bb: float
    optimistic_resolution_bb: float
    projected_minutes: float
    cost_per_hand: float


def _mde(sigma: float, n: int) -> float:
    return (Z_HOLM_A + Z_POWER) * sigma / math.sqrt(n)


def size_blocks(sigma_hat: float, cost_per_hand: float, table_b_premium: float = 0.0) -> Sizing:
    """Rescale the declared block count by measured cost; flag low power.

    ``table_b_premium`` is the measured table-B cost increase as a fraction
    (0.20 means +20 %); it enters the per-deal cost as
    ``6.10 + (1 + premium) * 5.10`` hand-equivalents.
    """
    if sigma_hat <= 0 or cost_per_hand <= 0:
        raise ValueError("sigma and cost must be positive")
    he_per_deal = REF_HE_A + (1.0 + table_b_premium) * REF_HE_B
    exact = B_REFERENCE * (REF_HE_A + REF_HE_B) * REF_HAND_SECONDS / (he_per_deal * cost_per_hand)
    blocks = int(math.floor(exact + 1e-9))   # floor, with a float-noise guard
    campaign = blocks * 36.0 * he_per_deal * cost_per_hand
    budgeted = campaign * 1.04 + 756.0          # 1 % audit at 4x + session/analysis reserve
    projected = budgeted * OVERHEAD / CORES / 60.0
    return Sizing(
        n_blocks=blocks,
        underpowered=sigma_hat >= KILL_SIGMA,
        resolution_bb=_mde(sigma_hat, N_PER_STYLE),
        fallback_resolution_bb=_mde(sigma_hat, N_PER_STYLE_FALLBACK),
        optimistic_resolution_bb=_mde(OPTIMISTIC_SIGMA, N_PER_STYLE),
        projected_minutes=projected,
        cost_per_hand=cost_per_hand,
    )


def audit_threshold(pilot_agreement: float) -> float:
    """The audited MC pass threshold: min(0.99, pilot - 1 pp), floor 0.90."""
    return max(0.90, min(0.99, float(pilot_agreement) - 0.01))


def _pilot_rows(n_deals: int, master_seed: int, config: Config) -> list[dict]:
    rows: list[dict] = []
    set_mc_iterations(config.mc_iterations)
    for deal_id in range(n_deals):
        deal = make_deal(deal_id, master_seed)
        plays = {}
        for arm in ("k0", "k1a", "k1b", "k2"):
            plays[arm] = play_arm(
                deal, "A", arm, config, master_seed,
                capture_snapshots=(arm == "k0"), measure_instrument=True,
            )
        for street, snapshot in sorted(plays["k0"].snapshots.items()):
            plays[f"k2_t{street}"] = play_arm(
                deal, "A", "k2", config, master_seed,
                reveal_street=street, start_snapshot=snapshot, measure_instrument=True,
            )
        focal = deal.focal_seat
        for arm, play in plays.items():
            reveal_street = 0 if arm in ("k0", "k1a", "k1b", "k2") else int(arm.split("_t")[1])
            baseline = 0.0
            if arm.startswith("k2_t"):
                snap = plays["k0"].snapshots[reveal_street]
                baseline = (plays["k0"].result.stacks_after[focal] - snap.stacks[focal]) / 2.0
            net = (play.result.stacks_after[focal] - play.result.stacks_before[focal]) / 2.0 - baseline
            rows.append({
                "deal": deal_id,
                "arm": arm,
                "reveal_street": reveal_street,
                "table": "A",
                "focal_style": deal.focal_style,
                "designated_style": deal.designated_style_a,
                "target_live": play.target_live,
                "net_bb": net,
                "n_queries": play.n_queries,
                "equity_informed": play.equity_informed,
                "equity_control": play.equity_control,
            })
    return rows


def _contrast_sds(rows: list[dict]) -> dict[str, float]:
    """Per-deal contrast sd for the four single-card comparisons."""
    by_deal: dict[int, dict[str, float]] = {}
    for row in rows:
        by_deal.setdefault(row["deal"], {})[row["arm"]] = row["net_bb"]
    contrasts = {
        "delta_2_0": lambda a: a["k2"] - a["k0"],
        "delta_1a_0": lambda a: a["k1a"] - a["k0"],
        "delta_1b_0": lambda a: a["k1b"] - a["k0"],
        "delta_2_1": lambda a: a["k2"] - 0.5 * (a["k1a"] + a["k1b"]),
    }
    out = {}
    for name, fn in contrasts.items():
        values = [fn(arms) for arms in by_deal.values()
                  if all(key in arms for key in ("k0", "k1a", "k1b", "k2"))]
        out[name] = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    return out


def run_pilot(n_deals: int = 2160, master_seed: int = 20261129,
              config: Config | None = None, audit_fraction: float = 0.10) -> tuple[list[dict], dict]:
    """Run the pilot and its internal MC-fidelity audit.

    Returns ``(rows, meta)``. ``meta`` carries the measured contrast sds, the
    pilot agreement at 400 vs 1,600 iterations, and the derived audit
    threshold -- the three numbers the preregistration freezes.
    """
    config = config or Config()
    rows = _pilot_rows(n_deals, master_seed, config)

    audit_n = max(1, int(n_deals * audit_fraction))
    comparable = changed = 0
    for deal_id in range(audit_n):
        deal = make_deal(deal_id, master_seed)
        for arm in ("k0", "k1a", "k1b", "k2"):
            fast = play_arm(deal, "A", arm, config, master_seed)
            set_mc_iterations(1600)
            try:
                slow = play_arm(deal, "A", arm, config, master_seed)
            finally:
                set_mc_iterations(config.mc_iterations)
            c, d = slot_counts(slow.focal_slots, fast.focal_slots)
            comparable += c
            changed += d
    agreement = (comparable - changed) / comparable if comparable else 0.0
    sds = _contrast_sds(rows)
    sigma_max = max(sds.values())
    meta = {
        "n_deals": n_deals,
        "rows": len(rows),
        "sigma": sds,
        "sigma_max": sigma_max,
        "sigma_spec_reference": 4.64,
        "sigma_reference_deviation": sigma_max / 4.64 - 1.0,
        "pilot_agreement": agreement,
        "auditable_slots": comparable,
        "audit_threshold": audit_threshold(agreement),
        "audit_deals": audit_n,
        "master_seed": master_seed,
        "mc_iterations": config.mc_iterations,
    }
    return rows, meta


def write_pilot(rows: list[dict], meta: dict, out_dir) -> None:
    """Write ``pilot.csv`` and ``pilot.json`` with fixed float formatting."""
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "pilot.csv", "w", encoding="utf-8", newline="\n") as handle:
        handle.write(",".join(PILOT_COLUMNS) + "\n")
        for row in sorted(rows, key=lambda r: (r["deal"], r["arm"])):
            values = []
            for name in PILOT_COLUMNS:
                value = row[name]
                values.append(f"{value:.10g}" if isinstance(value, float) else str(value))
            handle.write(",".join(values) + "\n")
    with open(out / "pilot.json", "w", encoding="utf-8") as handle:
        json.dump(meta, handle, indent=2, sort_keys=True)
        handle.write("\n")


def load_pilot(path) -> list[dict]:
    """Read ``pilot.csv`` back for the slow regression test."""
    import csv

    rows = []
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append({
                "deal": int(row["deal"]),
                "arm": row["arm"],
                "reveal_street": int(row["reveal_street"]),
                "table": row["table"],
                "focal_style": row["focal_style"],
                "designated_style": row["designated_style"],
                "target_live": int(row["target_live"]),
                "net_bb": float(row["net_bb"]),
                "n_queries": int(row["n_queries"]),
                "equity_informed": float(row["equity_informed"]),
                "equity_control": float(row["equity_control"]),
            })
    return rows


def sigma_from_rows(rows: list[dict]) -> float:
    """Largest of the four measured contrast sds (the planning sigma)."""
    return max(_contrast_sds(rows).values())
