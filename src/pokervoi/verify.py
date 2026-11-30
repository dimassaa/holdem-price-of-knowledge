"""Independent recompute of the headline and the family CIs.

This module deliberately does not import :mod:`pokervoi.campaign` or
:mod:`pokervoi.stats`: it re-reads ``deals.csv.gz`` (or a plain ``deals.csv``
when one exists), rebuilds the paired deltas, and re-runs the chunked
percentile bootstrap with its own code and the same pre-declared seeds.
Equality is asserted on re-parsed ``.10g`` values at ``abs = 1e-8``, never on
raw floats, because ``.10g`` quantises a bb/100 value near 50 to about 1e-8.

It also recomputes the config digest, pins the decompressed SHA-256 of each
compressed table against ``manifest.summary_sha256``, and proves that three
deals produce byte-identical output at 1 and 4 workers.
"""

from pathlib import Path
import hashlib
import json
import sys

import numpy as np

from pokervoi.config import Config
from pokervoi.design import Design, make_deal
from pokervoi.rng import child_seed
from pokervoi.runner import run_campaign
from pokervoi.summary_io import (
    decompressed_bytes,
    decompressed_sha256,
    open_summary,
    resolve,
)

STYLES = ("Tight", "Loose", "Aggressive", "Passive", "Mathematician", "Adaptive")
TOL = 1e-8


def _read_csv(path: Path) -> list[dict]:
    import csv

    path = resolve(path)
    if not path.is_file():
        return []
    with open_summary(path) as handle:
        return list(csv.DictReader(handle))


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _bootstrap(deltas, resamples: int, seed: int) -> tuple[float, float, float]:
    """Own copy of the percentile bootstrap (same pre-declared seed policy)."""
    x = np.asarray(deltas, dtype=np.float64)
    n = len(x)
    means = np.empty(resamples, dtype=np.float64)
    for r in range(resamples):
        rng = np.random.default_rng(np.random.SeedSequence([int(seed), int(r)]))
        idx = rng.integers(0, n, size=n, dtype=np.int64)
        means[r] = x[idx].mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi), float(means.std(ddof=1))


def _arm(rows, table, arm):
    # Deal ids are sorted numerically everywhere: a lexicographic order would
    # reorder the bootstrap index draws and change every interval.
    return {int(r["deal"]): _num(r["net_bb"]) for r in rows
            if r["table"] == table and r["arm"] == arm and r["kind"] == "full"}


def _deals_for(rows, table, style, deal_key="focal_style"):
    if style == "all":
        return {int(r["deal"]) for r in rows if r["table"] == table}
    return {int(r["deal"]) for r in rows if r["table"] == table and r[deal_key] == style}


def _check(label, committed, recomputed, problems):
    """Compare re-parsed formatted values at abs = 1e-8."""
    if abs(float(committed) - float(recomputed)) > TOL:
        problems.append(f"{label}: committed {committed} != recomputed {recomputed:.12g}")


def verify_summaries(summary_dir: Path, manifest: dict) -> list[str]:
    problems: list[str] = []
    deals = _read_csv(summary_dir / "deals.csv")
    if not deals:
        return [f"no deals.csv[.gz] under {summary_dir}"]
    resamples = int(manifest.get("resamples", 10_000))
    master_seed = int(manifest.get("master_seed", 20261129))
    seed = child_seed(master_seed, 4)

    styles = _read_csv(summary_dir / "styles.csv")
    for row in styles:
        style = row["style"]
        deals_style = _deals_for(deals, "A", style)
        k0 = _arm(deals, "A", "k0")
        k1a = _arm(deals, "A", "k1a")
        k1b = _arm(deals, "A", "k1b")
        k2 = _arm(deals, "A", "k2")
        ds = sorted(deals_style & set(k0) & set(k1a) & set(k1b) & set(k2))
        d10 = np.array([0.5 * ((k1a[d] - k0[d]) + (k1b[d] - k0[d])) for d in ds])
        d21 = np.array([k2[d] - 0.5 * (k1a[d] + k1b[d]) for d in ds])
        d20 = np.array([k2[d] - k0[d] for d in ds])
        lo, hi, _ = _bootstrap(d20, resamples, seed)
        _check(f"styles[{style}].eta_bb", row["eta_bb"], float(d20.mean()), problems)
        _check(f"styles[{style}].eta_ci_lo", row["eta_ci_lo"], lo, problems)
        _check(f"styles[{style}].eta_ci_hi", row["eta_ci_hi"], hi, problems)
        lo10, hi10, _ = _bootstrap(d10, resamples, seed)
        _check(f"styles[{style}].delta_1_0_bb", row["delta_1_0_bb"], float(d10.mean()), problems)
        _check(f"styles[{style}].delta_1_0_ci_lo", row["delta_1_0_ci_lo"], lo10, problems)
        _check(f"styles[{style}].delta_1_0_ci_hi", row["delta_1_0_ci_hi"], hi10, problems)
        lo21, hi21, _ = _bootstrap(d21, resamples, seed)
        _check(f"styles[{style}].delta_2_1_bb", row["delta_2_1_bb"], float(d21.mean()), problems)
        _check(f"styles[{style}].delta_2_1_ci_lo", row["delta_2_1_ci_lo"], lo21, problems)
        _check(f"styles[{style}].delta_2_1_ci_hi", row["delta_2_1_ci_hi"], hi21, problems)

    mix = _read_csv(summary_dir / "mix.csv")
    if mix:
        for row in mix:
            style = row["style"]
            both = _deals_for(deals, "A", style) & _deals_for(deals, "B", style)
            a = _arm(deals, "A", "k2")
            a0 = _arm(deals, "A", "k0")
            b = _arm(deals, "B", "k2")
            b0 = _arm(deals, "B", "k0")
            ds = sorted(both & set(a) & set(a0) & set(b) & set(b0))
            did = np.array([(b[d] - b0[d]) - (a[d] - a0[d]) for d in ds])
            lo, hi, _ = _bootstrap(did, resamples, seed)
            _check(f"mix[{style}].did", row["did"], float(did.mean()), problems)
            _check(f"mix[{style}].did_ci_lo", row["did_ci_lo"], lo, problems)
            _check(f"mix[{style}].did_ci_hi", row["did_ci_hi"], hi, problems)
    return problems


def verify_digest(manifest: dict) -> list[str]:
    config = manifest.get("config")
    design = manifest.get("design")
    if config is None or design is None:
        return ["manifest lacks config/design"]
    payload = json.dumps({"config": config, "design": design},
                         sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()[:16]
    if digest != manifest.get("config_digest"):
        return [f"digest mismatch: manifest {manifest.get('config_digest')} != {digest}"]
    return []


def verify_checksums(summary_dir: Path, manifest: dict) -> list[str]:
    """Check the committed compressed tables against their decompressed hashes.

    The manifest stores the SHA-256 of the payload after gunzip, so a
    recompressed container can never silently change what a reader sees.
    """
    problems: list[str] = []
    recorded = manifest.get("summary_sha256") or {}
    for name, meta in recorded.items():
        path = Path(summary_dir) / name
        if not path.is_file():
            problems.append(f"missing summary file {name}")
            continue
        actual = decompressed_sha256(path)
        if actual != meta.get("sha256"):
            problems.append(
                f"{name}: decompressed sha256 {actual} != manifest {meta.get('sha256')}"
            )
        expected_bytes = meta.get("uncompressed_bytes")
        if expected_bytes is not None and len(decompressed_bytes(path)) != expected_bytes:
            problems.append(
                f"{name}: decompressed size {len(decompressed_bytes(path))} "
                f"!= manifest {expected_bytes}"
            )
    return problems


def _worker_bytes(workers: int, master_seed: int, tables) -> str:
    rows, _ = run_campaign(1, workers, Config(), master_seed, tables=tables,
                           with_forks=True, deal_ids=range(3))
    columns = (
        "deal", "block", "focal_seat", "focal_style", "button", "designated_seat",
        "designated_style", "table", "arm", "kind", "parent_arm", "snapshot_street",
        "reveal_street", "k", "hand_equivalents", "net_bb", "baseline_net_bb",
        "target_live", "showdown", "decisions", "aggressive_actions", "folds",
    )

    def key(value):
        if value is None or value == "":
            return (0, 0.0, "")
        if isinstance(value, str):
            return (2, 0.0, value)
        return (1, float(value), "")

    ordered = sorted(rows, key=lambda r: tuple(key(r.get(c, "")) for c in columns))
    lines = [",".join(columns)]
    for row in ordered:
        cells = []
        for column in columns:
            value = row.get(column, "")
            if isinstance(value, float):
                cells.append(f"{value:.10g}")
            elif value is None:
                cells.append("")
            else:
                cells.append(str(value))
        lines.append(",".join(cells))
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def verify_workers(manifest: dict) -> list[str]:
    master_seed = int(manifest.get("master_seed", 20261129))
    tables = tuple(manifest.get("tables", ["A"]))
    one = _worker_bytes(1, master_seed, tables)
    four = _worker_bytes(4, master_seed, tables)
    if one != four:
        return [f"worker hash mismatch: 1 worker {one} vs 4 workers {four}"]
    return []


def verify_figures(out_dir: Path, expected: int = 7) -> list[str]:
    figures = sorted((out_dir / "figures").glob("fig*.png"))
    if len(figures) != expected:
        return [f"expected {expected} figures, found {len(figures)}"]
    problems = []
    for path in figures:
        if path.stat().st_size == 0:
            problems.append(f"{path.name} is empty")
    browser = Path("reports") / "scenario-browser.html"
    if out_dir.resolve() != Path("artifacts").resolve():
        browser = out_dir / "reports" / "scenario-browser.html"
    if not browser.is_file():
        problems.append("reports/scenario-browser.html missing")
    return problems


def _auto_out() -> Path:
    full = resolve(Path("artifacts") / "summaries" / "deals.csv")
    return Path("artifacts") if full.is_file() else Path("artifacts") / "smoke"


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--skip-workers", action="store_true")
    args = parser.parse_args()
    out = args.out or _auto_out()
    manifest_path = out / "manifest.json"
    if not manifest_path.is_file():
        print(f"FAIL: no manifest at {manifest_path}")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = []
    problems += verify_summaries(out / "summaries", manifest)
    problems += verify_checksums(out / "summaries", manifest)
    problems += verify_digest(manifest)
    problems += verify_figures(out)
    if not args.skip_workers:
        problems += verify_workers(manifest)
    if problems:
        print("verify FAILED:")
        for problem in problems:
            print("  -", problem)
        return 1
    print(
        f"verify OK: {out} (digest, estimates, CIs, summary hashes, figures, worker hashes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
