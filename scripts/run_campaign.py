#!/usr/bin/env python
"""Campaign driver: smoke, full, or an explicit block range.

``--smoke`` runs the spec's 180-deal table-A smoke (no forks, no sessions) into
``artifacts/smoke``. ``--full`` calibrates cost on both tables, recomputes the
preregistered block count, refuses to start above 40 projected minutes, then
runs the campaign with sessions, the MC audit, the ablation and every summary.

The CI path is ``--blocks 5 --workers 1 --tables A --out artifacts/ci``.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.campaign import (  # noqa: E402
    build_summaries,
    manifest_payload,
    write_bundle,
    write_csv,
    write_manifest,
    DEALS_COLUMNS,
    DECISIONS_COLUMNS,
)
from pokervoi.config import Config  # noqa: E402
from pokervoi.design import Design, config_digest  # noqa: E402
from pokervoi.pilot import audit_threshold, size_blocks  # noqa: E402
from pokervoi.runner import run_campaign  # noqa: E402
from pokervoi.sessions import SESSIONS_COLUMNS, run_sessions  # noqa: E402

import numpy as np  # noqa: E402


def _git_prereg_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD:docs/preregistration.md"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def _calibrate(config: Config, master_seed: int, workers: int) -> dict:
    """Measure ms/hand on both tables over 180 deals and re-price the blocks."""
    started = time.perf_counter()
    rows, _ = run_campaign(5, workers, config, master_seed, tables=("A", "B"),
                           with_forks=False)
    elapsed = time.perf_counter() - started
    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    seconds_per_hand = elapsed / hand_equivalents
    sizing = size_blocks(4.64, seconds_per_hand)
    return {
        "seconds_per_hand": seconds_per_hand,
        "hand_equivalents": hand_equivalents,
        "elapsed_seconds": elapsed,
        "n_blocks": sizing.n_blocks,
        "projected_minutes": sizing.projected_minutes,
        "underpowered": sizing.underpowered,
        "resolution_bb": sizing.resolution_bb,
    }


def _audit(config: Config, master_seed: int, n_deals: int, workers: int) -> dict:
    """1 % MC-fidelity audit: 1,600 and 200 iterations against the 400 base."""
    from pokervoi.belief import set_mc_iterations
    from pokervoi.design import make_deal
    from pokervoi.runner import play_arm
    from pokervoi.stats import slot_counts

    ids = [d for d in range(n_deals) if d % 100 == 0]
    totals = {"1600": [0, 0], "200": [0, 0]}
    d400, d1600 = [], []
    aggressive_change = 0
    threshold = 0.99
    pilot_meta = ROOT / "artifacts" / "summaries" / "pilot.json"
    if pilot_meta.is_file():
        threshold = audit_threshold(json.loads(pilot_meta.read_text())["pilot_agreement"])
    for deal_id in ids:
        deal = make_deal(deal_id, master_seed)
        fast = {}
        for arm in ("k0", "k1a", "k1b", "k2"):
            set_mc_iterations(400)
            fast[arm] = play_arm(deal, "A", arm, config, master_seed)
        for arm in ("k0", "k1a", "k1b", "k2"):
            for iterations in (1600, 200):
                set_mc_iterations(iterations)
                slow = play_arm(deal, "A", arm, config, master_seed)
                c, d = slot_counts(slow.focal_slots, fast[arm].focal_slots)
                totals[str(iterations)][0] += c
                totals[str(iterations)][1] += d
        focal = deal.focal_seat
        d400.append(fast["k2"].result.stacks_after[focal] - fast["k0"].result.stacks_after[focal])
        set_mc_iterations(1600)
        slow2 = play_arm(deal, "A", "k2", config, master_seed)
        slow0 = play_arm(deal, "A", "k0", config, master_seed)
        d1600.append(slow2.result.stacks_after[focal] - slow0.result.stacks_after[focal])
        aggressive_change += sum(
            1 for a, b in zip(slow2.result.actions, fast["k2"].result.actions)
            if a[2] != b[2] and a[2] in ("bet", "raise", "all-in")
        )
    set_mc_iterations(config.mc_iterations)
    agreement = {}
    for key, (comparable, changed) in totals.items():
        agreement[key] = (comparable - changed) / comparable if comparable else 0.0
    out = {
        "status": "run",
        "deals": len(ids),
        "agreement_1600": agreement["1600"],
        "agreement_200": agreement["200"],
        "threshold": threshold,
        "pass": bool(agreement["1600"] >= threshold),
        "delta_2_0_400": float(np.mean(d400)) if d400 else 0.0,
        "delta_2_0_1600": float(np.mean(d1600)) if d1600 else 0.0,
        "aggressive_change": aggressive_change,
    }
    return out


def _ablation(config: Config, master_seed: int, workers: int) -> dict:
    """R6: 180 deals with and without the two inherited semi-bluff branches."""
    from pokervoi.policies import set_ablate_semi_bluffs
    from pokervoi.runner import run_deal
    from pokervoi.design import make_deal

    def delta_2_0(rows):
        k2 = {r["deal"]: r["net_bb"] for r in rows if r["arm"] == "k2"}
        k0 = {r["deal"]: r["net_bb"] for r in rows if r["arm"] == "k0"}
        common = sorted(set(k2) & set(k0))
        return float(np.mean([k2[d] - k0[d] for d in common]))

    base = []
    for deal_id in range(180):
        rows, _ = run_deal(make_deal(deal_id, master_seed), config, master_seed, tables=("A",))
        base.append(rows)
    set_ablate_semi_bluffs(True)
    try:
        ablated = []
        for deal_id in range(180):
            rows, _ = run_deal(make_deal(deal_id, master_seed), config, master_seed, tables=("A",))
            ablated.append(rows)
    finally:
        set_ablate_semi_bluffs(False)
    flat = lambda blocks: [row for block in blocks for row in block]
    return {
        "delta_with": delta_2_0(flat(base)),
        "delta_without": delta_2_0(flat(ablated)),
        "deals": 180,
    }


def _r7_rows(rows, styles):
    """Split Delta(2-0) by whether the designated seat was live at the reveal."""
    out = []
    for style_row in styles:
        style = style_row["style"]
        k2 = {(r["deal"], r["target_live"]): r["net_bb"] for r in rows
              if r["arm"] == "k2" and r["focal_style"] == style}
        k0 = {r["deal"]: r["net_bb"] for r in rows
              if r["arm"] == "k0" and r["focal_style"] == style}
        for live in (1, 0):
            vals = [v - k0[d] for (d, lv), v in k2.items() if lv == live and d in k0]
            if vals:
                out.append({
                    "check": "R7", "style": style, "value": float(np.mean(vals)),
                    "ci_lo": "", "ci_hi": "", "agree": "descriptive",
                    "detail": f"target_live={live}, n={len(vals)}",
                })
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--blocks", type=int, default=None)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--tables", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--resamples", type=int, default=None)
    parser.add_argument("--no-report", action="store_true")
    parser.add_argument("--no-sessions", action="store_true")
    parser.add_argument("--seed", type=int, default=20261129)
    args = parser.parse_args()

    if args.smoke:
        n_blocks, tables, out, mode = 5, ("A",), Path("artifacts/smoke"), "smoke"
    elif args.full:
        n_blocks, tables, out, mode = 2700, ("A", "B"), Path("artifacts"), "full"
    else:
        n_blocks = args.blocks if args.blocks is not None else 5
        tables = tuple((args.tables or "A").split(",")) if args.tables else ("A",)
        out = args.out or Path("artifacts/ci")
        mode = "custom"
    workers = args.workers
    config = Config()
    design = Design(n_blocks=n_blocks, master_seed=args.seed, tables=tables,
                    placebo=True)
    timings = {}
    commands = [" ".join([sys.executable, "scripts/run_campaign.py", *sys.argv[1:]])]

    if args.full:
        calibration = _calibrate(config, args.seed, workers)
        timings["calibration"] = calibration
        if calibration["projected_minutes"] > 40.0:
            print(
                f"refusing to start: projected {calibration['projected_minutes']:.1f} min "
                f"at {calibration['seconds_per_hand'] * 1000:.2f} ms/hand; "
                f"recomputed B={calibration['n_blocks']}",
                file=sys.stderr,
            )
            return 2
        design = Design(n_blocks=calibration["n_blocks"], master_seed=args.seed,
                        tables=tables, placebo=True)

    started = time.perf_counter()
    rows, decision_rows = run_campaign(
        n_blocks, workers, config, args.seed, tables=tables,
        with_forks=not args.smoke,
    )
    elapsed = time.perf_counter() - started
    timings["campaign_seconds"] = elapsed

    sessions = []
    if args.full and not args.no_sessions:
        started_sessions = time.perf_counter()
        sessions = run_sessions(40, 500, workers, args.seed, config)
        timings["sessions_seconds"] = time.perf_counter() - started_sessions
        write_csv(out / "summaries" / "sessions.csv", SESSIONS_COLUMNS, sessions)

    write_csv(out / "summaries" / "deals.csv", DEALS_COLUMNS, rows)
    write_csv(out / "summaries" / "decisions.csv", DECISIONS_COLUMNS, decision_rows)

    resamples = args.resamples or (2000 if args.smoke else design.bootstrap_resamples)
    started_analysis = time.perf_counter()
    bundle = build_summaries(rows, decision_rows, args.seed, design, resamples)
    if args.full:
        bundle.audit = _audit(config, args.seed, n_blocks * 36, workers)
        ablation = _ablation(config, args.seed, workers)
        bundle.robustness = [r for r in bundle.robustness if r["check"] not in ("R3", "R5", "R6")]
        bundle.robustness.append({
            "check": "R3", "style": "all", "value": bundle.audit["delta_2_0_1600"],
            "ci_lo": bundle.audit["delta_2_0_400"], "ci_hi": "",
            "agree": int(abs(bundle.audit["delta_2_0_1600"] - bundle.audit["delta_2_0_400"])
                         <= 0.5 * 0.0292),
            "detail": "1600 vs 400 iterations on the 1 % audit",
        })
        bundle.robustness.append({
            "check": "R5", "style": "all", "value": bundle.audit["agreement_200"],
            "ci_lo": "", "ci_hi": "", "agree": int(bundle.audit["agreement_200"] >= 0.99),
            "detail": "200-iteration slot agreement",
        })
        bundle.robustness.append({
            "check": "R6", "style": "all",
            "value": ablation["delta_with"] - ablation["delta_without"],
            "ci_lo": "", "ci_hi": "", "agree": "descriptive",
            "detail": f"with={ablation['delta_with']:.6g} without={ablation['delta_without']:.6g}",
        })
        bundle.robustness.extend(_r7_rows(rows, bundle.styles))
    timings["analysis_seconds"] = time.perf_counter() - started_analysis
    write_bundle(bundle, out / "summaries")

    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    payload = manifest_payload(
        config, design, args.seed, mode, commands, timings,
        prereg_commit=_git_prereg_commit(),
        extra={
            "config_digest": config_digest(config, design),
            "git_sha": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                      capture_output=True, text=True).stdout.strip(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "rows": len(rows),
            "hand_equivalents": hand_equivalents,
            "seconds_per_hand": elapsed / hand_equivalents if hand_equivalents else None,
            "resamples": resamples,
            "smoke": bool(args.smoke),
        },
    )
    write_manifest(out / "manifest.json", payload)

    if not args.no_report:
        from pokervoi.report import build_report

        build_report(out, include_browser=True)

    deals_played = len({row["deal"] for row in rows})
    print(
        f"{mode}: deals={deals_played} rows={len(rows)} "
        f"seconds_per_hand={payload['seconds_per_hand']:.5f} out={out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
