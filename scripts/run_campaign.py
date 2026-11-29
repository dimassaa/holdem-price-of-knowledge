#!/usr/bin/env python
"""Campaign driver: smoke, full, or an explicit block range.

``--smoke`` runs the spec's 180-deal table-A smoke (no forks, no sessions) into
``artifacts/smoke``. ``--full`` calibrates cost on both tables, recomputes the
preregistered block count, refuses to start above 40 projected minutes, then
runs the campaign with sessions, the MC audit, the ablation and every summary.

The CI path is ``--blocks 5 --workers 1 --tables A --out artifacts/ci``.
"""

import argparse
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.campaign import (  # noqa: E402
    DECISIONS_COLUMNS,
    DEALS_COLUMNS,
    ablation,
    audit_mc,
    build_summaries,
    calibrate,
    manifest_payload,
    r7_rows,
    write_bundle,
    write_csv,
    write_manifest,
)
from pokervoi.config import Config  # noqa: E402
from pokervoi.design import Design  # noqa: E402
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


def _git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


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
        tables = tuple((args.tables or "A").split(","))
        out = args.out or Path("artifacts/ci")
        mode = "custom"
    workers = args.workers
    config = Config()
    design = Design(n_blocks=n_blocks, master_seed=args.seed, tables=tables, placebo=True)
    timings = {}
    commands = [" ".join([sys.executable, "scripts/run_campaign.py", *sys.argv[1:]])]

    if args.full:
        calibration = calibrate(config, args.seed, workers)
        timings["calibration"] = calibration
        if calibration["projected_minutes"] > 40.0:
            print(
                f"refusing to start: projected {calibration['projected_minutes']:.1f} min "
                f"at {calibration['seconds_per_hand'] * 1000:.2f} ms/hand; "
                f"recomputed B={calibration['n_blocks']}",
                file=sys.stderr,
            )
            return 2
        # The stopping rule froze 2,700 blocks. A fast machine may not buy
        # extra looks: only a budget reduction is permitted, never an increase.
        chosen = min(2700, calibration["n_blocks"])
        timings["calibration"]["n_blocks_chosen"] = chosen
        design = Design(n_blocks=chosen, master_seed=args.seed,
                        tables=tables, placebo=True)

    started = time.perf_counter()
    rows, decision_rows = run_campaign(
        n_blocks, workers, config, args.seed, tables=tables, with_forks=not args.smoke,
    )
    elapsed = time.perf_counter() - started
    timings["campaign_seconds"] = elapsed

    if args.full and not args.no_sessions:
        started_sessions = time.perf_counter()
        sessions = run_sessions(40, 500, workers, args.seed, config)
        timings["sessions_seconds"] = time.perf_counter() - started_sessions
        write_csv(out / "summaries" / "sessions.csv", SESSIONS_COLUMNS, sessions)
    else:
        write_csv(out / "summaries" / "sessions.csv", SESSIONS_COLUMNS, [])

    write_csv(out / "summaries" / "deals.csv", DEALS_COLUMNS, rows)
    write_csv(out / "summaries" / "decisions.csv", DECISIONS_COLUMNS, decision_rows)

    resamples = args.resamples or (2000 if args.smoke else design.bootstrap_resamples)
    started_analysis = time.perf_counter()
    bundle = build_summaries(rows, decision_rows, args.seed, design, resamples)
    if args.full:
        bundle.audit = audit_mc(config, args.seed, n_blocks * 36)
        ablate = ablation(config, args.seed)
        bundle.robustness = [r for r in bundle.robustness
                             if r["check"] not in ("R3", "R5", "R6")]
        bundle.robustness.append({
            "check": "R3", "style": "all",
            "value": bundle.audit["delta_2_0_1600"],
            "ci_lo": bundle.audit["delta_2_0_400"], "ci_hi": "",
            "agree": int(abs(bundle.audit["delta_2_0_1600"]
                             - bundle.audit["delta_2_0_400"])
                         <= 0.5 * bundle.audit["se_400"]),
            "detail": "1600 vs 400 iterations on the 1 % audit",
        })
        bundle.robustness.append({
            "check": "R5", "style": "all", "value": bundle.audit["agreement_200"],
            "ci_lo": "", "ci_hi": "",
            "agree": int(bundle.audit["agreement_200"] >= 0.99),
            "detail": "200-iteration slot agreement",
        })
        bundle.robustness.append({
            "check": "R6", "style": "all",
            "value": ablate["delta_with"] - ablate["delta_without"],
            "ci_lo": "", "ci_hi": "", "agree": "descriptive",
            "detail": f"with={ablate['delta_with']:.6g} without={ablate['delta_without']:.6g}",
        })
        bundle.robustness.extend(r7_rows(rows, bundle.styles))
    timings["analysis_seconds"] = time.perf_counter() - started_analysis
    write_bundle(bundle, out / "summaries")

    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    payload = manifest_payload(
        config, design, args.seed, mode, commands, timings,
        prereg_commit=_git_prereg_commit(),
        extra={
            "git_sha": _git_sha(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "rows": len(rows),
            "hand_equivalents": hand_equivalents,
            "seconds_per_hand": elapsed / hand_equivalents if hand_equivalents else None,
            "resamples": resamples,
            "smoke": bool(args.smoke),
            "preflop_table_sha256": (ROOT / "artifacts" / "preflop_equity.npz.sha256")
            .read_text(encoding="utf-8").strip()
            if (ROOT / "artifacts" / "preflop_equity.npz.sha256").is_file() else "",
        },
    )
    write_manifest(out / "manifest.json", payload)

    if not args.no_report:
        from pokervoi.report import build_report

        top_level = Path("reports") if mode == "full" else None
        build_report(out, include_browser=True, report_dir=top_level)

    deals_played = len({row["deal"] for row in rows})
    print(
        f"{mode}: deals={deals_played} rows={len(rows)} "
        f"seconds_per_hand={payload['seconds_per_hand']:.5f} out={out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
