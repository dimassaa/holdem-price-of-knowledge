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
    summary_checksums,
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
    """The commit that last touched the frozen preregistration, not its blob."""
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", "docs/preregistration.md"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def _git_prereg_blob() -> str:
    """The content hash of docs/preregistration.md at HEAD, for integrity."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD:docs/preregistration.md"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def _portable_path(value: str) -> str:
    """Make an absolute path inside the repository root relative to it.

    Committed manifests must not embed a machine-specific home directory; a
    path outside the root is left untouched because it has no relative form.
    """
    path = Path(value)
    if not path.is_absolute():
        return value
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return value


def _portable_interpreter() -> str:
    """The interpreter as a repository-relative path, or its bare name."""
    exe = Path(sys.executable)
    try:
        return str(exe.relative_to(ROOT))
    except ValueError:
        return exe.name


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
    run_started = time.perf_counter()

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
    commands = [" ".join([_portable_interpreter(), "scripts/run_campaign.py",
                          *(_portable_path(arg) for arg in sys.argv[1:])])]

    def log_stage(name: str, seconds: float, detail: str = "") -> None:
        print(f"[stage] {name}: {seconds:.1f}s {detail}".rstrip(), flush=True)

    def log_progress(done: int, total: int, elapsed: float) -> None:
        rate = done / elapsed if elapsed > 0 else 0.0
        eta = (total - done) / rate if rate > 0 else 0.0
        print(
            f"[campaign] deals={done}/{total} elapsed={elapsed:.1f}s "
            f"rate={rate:.2f} deals/s eta={eta / 60:.1f}min",
            flush=True,
        )

    if args.full:
        print(f"[full] calibrated campaign: blocks={n_blocks} workers={workers}", flush=True)
        cal_started = time.perf_counter()
        calibration = calibrate(config, args.seed, 1)
        log_stage(
            "calibration", time.perf_counter() - cal_started,
            f"ms_per_hand_core={calibration['seconds_per_hand_core'] * 1000:.2f} "
            f"projected={calibration['projected_minutes']:.1f}min "
            f"projected_blocks={calibration['n_blocks']}",
        )
        timings["calibration"] = calibration
        if calibration["projected_minutes"] > 40.0:
            print(
                f"refusing to start: projected {calibration['projected_minutes']:.1f} min "
                f"at {calibration['seconds_per_hand_core'] * 1000:.2f} ms/hand/core; "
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
        progress=log_progress if mode == "full" else None,
    )
    elapsed = time.perf_counter() - started
    timings["campaign_seconds"] = elapsed
    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    # Wall throughput and per-core cost are different quantities.  The first
    # answers "how long did the campaign take"; only the second is comparable
    # with the one-worker calibration or the 17.4 ms planning figure.
    seconds_per_hand_wall = elapsed / hand_equivalents
    seconds_per_hand_core = elapsed * workers / hand_equivalents
    log_stage(
        "campaign", elapsed,
        f"deals={len({row['deal'] for row in rows})} rows={len(rows)} "
        f"rate={len({row['deal'] for row in rows}) / elapsed:.2f} deals/s "
        f"wall_ms_per_hand={seconds_per_hand_wall * 1000:.2f} "
        f"core_ms_per_hand={seconds_per_hand_core * 1000:.2f}",
    )

    started_sessions = time.perf_counter()
    if args.full and not args.no_sessions:
        sessions = run_sessions(40, 500, workers, args.seed, config)
        write_csv(out / "summaries" / "sessions.csv", SESSIONS_COLUMNS, sessions)
    else:
        write_csv(out / "summaries" / "sessions.csv", SESSIONS_COLUMNS, [])
    timings["sessions_seconds"] = time.perf_counter() - started_sessions
    log_stage("sessions", timings["sessions_seconds"])

    started_writes = time.perf_counter()
    # The per-deal tables are gzip-only so the committed checkout stays small;
    # write_csv pins level and mtime, making the blob reproducible.
    write_csv(out / "summaries" / "deals.csv.gz", DEALS_COLUMNS, rows)
    write_csv(out / "summaries" / "decisions.csv.gz", DECISIONS_COLUMNS, decision_rows)
    timings["write_seconds"] = time.perf_counter() - started_writes
    log_stage("write_rows", timings["write_seconds"], f"rows={len(rows)}")

    resamples = args.resamples or (2000 if args.smoke else design.bootstrap_resamples)
    started_analysis = time.perf_counter()
    bundle = build_summaries(rows, decision_rows, args.seed, design, resamples)
    timings["summaries_seconds"] = time.perf_counter() - started_analysis
    log_stage("summaries", timings["summaries_seconds"])
    if args.full:
        started_audit = time.perf_counter()
        bundle.audit = audit_mc(config, args.seed, n_blocks * 36)
        timings["audit_seconds"] = time.perf_counter() - started_audit
        log_stage("audit_mc", timings["audit_seconds"])
        started_ablation = time.perf_counter()
        ablate = ablation(config, args.seed)
        timings["ablation_seconds"] = time.perf_counter() - started_ablation
        log_stage("ablation", timings["ablation_seconds"])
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
    started_bundle = time.perf_counter()
    write_bundle(bundle, out / "summaries")
    timings["write_bundle_seconds"] = time.perf_counter() - started_bundle
    log_stage("write_bundle", timings["write_bundle_seconds"])

    payload = manifest_payload(
        config, design, args.seed, mode, commands, timings,
        prereg_commit=_git_prereg_commit(),
        prereg_blob=_git_prereg_blob(),
        extra={
            "git_sha": _git_sha(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "rows": len(rows),
            "hand_equivalents": hand_equivalents,
            "seconds_per_hand_wall": seconds_per_hand_wall if hand_equivalents else None,
            "seconds_per_hand_core": seconds_per_hand_core if hand_equivalents else None,
            "resamples": resamples,
            "smoke": bool(args.smoke),
            "workers": workers,
            # Traceability survives compression: the manifest pins the
            # decompressed bytes, not the gzip container that carries them.
            "summary_compression": {"format": "gzip", "mtime": 0, "level": 9},
            "summary_sha256": summary_checksums(out / "summaries"),
            "preflop_table_sha256": (ROOT / "artifacts" / "preflop_equity.npz.sha256")
            .read_text(encoding="utf-8").strip()
            if (ROOT / "artifacts" / "preflop_equity.npz.sha256").is_file() else "",
        },
    )
    write_manifest(out / "manifest.json", payload)

    if not args.no_report:
        from pokervoi.report import build_report

        started_report = time.perf_counter()
        top_level = Path("reports") if mode == "full" else None
        build_report(out, include_browser=True, report_dir=top_level)
        timings["report_seconds"] = time.perf_counter() - started_report
        log_stage("report", timings["report_seconds"])
        # The report reads the manifest for its mode banner and digest, so the
        # first write must precede it. Rewrite now that the report is timed;
        # otherwise the field is appended after serialization and lost.
        write_manifest(out / "manifest.json", payload)

    deals_played = len({row["deal"] for row in rows})
    print(
        f"{mode}: deals={deals_played} rows={len(rows)} "
        f"wall_seconds_per_hand={payload['seconds_per_hand_wall']:.5f} "
        f"core_seconds_per_hand={payload['seconds_per_hand_core']:.5f} out={out}"
    )
    print(f"[stage] total: {time.perf_counter() - run_started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
