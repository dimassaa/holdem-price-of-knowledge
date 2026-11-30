"""Turn arm rows into the committed summaries, and write them byte-stably.

Every number a figure or the report shows is computed here from the deal-level
rows; nothing is hard-coded. Floats are written with ``f"{x:.10g}"`` and rows
are sorted by their key tuple, which is what makes the bytes independent of
worker count and of rerun order.
"""

from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np

from pokervoi.design import Design, config_digest
from pokervoi.pilot import PILOT_COLUMNS
from pokervoi.rng import child_seed
from pokervoi.stats import (
    BootstrapCI,
    bootstrap_means,
    holm,
    paired_bootstrap_ci,
    sign_flip_p,
    slot_counts,
    tost_equivalence,
    wilson,
)
from pokervoi.summary_io import (
    decompressed_bytes,
    decompressed_sha256,
    resolve,
    write_gzip_bytes,
)

# These two tables carry every deal, so they are committed gzip-only; the
# derived tables stay plain CSV because their sizes are small and reviewers
# read them directly.
LARGE_TABLES = ("deals.csv", "decisions.csv")

STYLES = ("Tight", "Loose", "Aggressive", "Passive", "Mathematician", "Adaptive")
PLACEBO_MARGIN = 0.06
INFORMATIVE_RATE = 0.01
NOISE_FLOOR = 0.06

DEALS_COLUMNS = (
    "deal", "block", "focal_seat", "focal_style", "button", "designated_seat",
    "designated_style", "table", "arm", "kind", "parent_arm", "snapshot_street",
    "reveal_street", "k", "hand_equivalents", "net_bb", "baseline_net_bb",
    "target_live", "showdown", "decisions", "aggressive_actions", "folds",
)
DECISIONS_COLUMNS = ("deal", "table", "arm_pair", "comparable_slots", "changed_slots")
CONTRASTS_COLUMNS = (
    "contrast", "table", "street", "style", "estimate_bb", "estimate_bb100", "se",
    "ci_lo", "ci_hi", "holm_p", "n_deals", "family", "informative",
)
STYLES_COLUMNS = (
    "style", "eta_bb", "eta_ci_lo", "eta_ci_hi", "delta_1_0_bb", "delta_1_0_ci_lo",
    "delta_1_0_ci_hi", "delta_2_1_bb", "delta_2_1_ci_lo", "delta_2_1_ci_hi",
    "decision_change_rate", "rate_ci_lo", "rate_ci_hi", "informative", "n_deals",
)
STREETS_COLUMNS = (
    "street", "style", "population", "n_deals", "estimate_bb", "se", "ci_lo", "ci_hi",
)
PLACEBO_COLUMNS = (
    "scope", "estimate_bb", "se", "ci_lo", "ci_hi", "rate", "rate_ci_lo", "rate_ci_hi",
    "p_lo", "p_hi", "margin", "equivalent", "n_deals",
)
MIX_COLUMNS = (
    "style", "eta_a", "eta_a_ci_lo", "eta_a_ci_hi", "eta_b", "eta_b_ci_lo",
    "eta_b_ci_hi", "did", "did_ci_lo", "did_ci_hi", "se", "holm_p", "n_deals",
    "informative",
)
ROBUSTNESS_COLUMNS = ("check", "style", "value", "ci_lo", "ci_hi", "agree", "detail")


def fmt(value) -> str:
    """Canonical scalar formatting for every committed CSV."""
    if value is None or value == "":
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "1" if value else "0"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.10g}"
    return str(value)


def write_csv(path: Path, columns, rows) -> None:
    """Write rows sorted by their full key tuple with fixed float formatting.

    A ``.gz`` suffix writes deterministic gzip (fixed level and mtime) rather
    than a plain file; the decompressed bytes are identical either way.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = tuple(columns)

    def sort_key(value):
        if value is None or value == "":
            return (0, 0.0)
        if isinstance(value, str):
            return (2, 0.0, value)
        return (1, float(value), "")

    ordered = sorted(rows, key=lambda r: tuple(sort_key(r.get(c, "")) for c in keys))
    lines = [",".join(keys)]
    lines.extend(",".join(fmt(row.get(column, "")) for column in keys) for row in ordered)
    text = "\n".join(lines) + "\n"
    if path.suffix == ".gz":
        write_gzip_bytes(path, text.encode("utf-8"))
        return
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _full(rows, table):
    return [r for r in rows if r["kind"] == "full" and r["table"] == table]


def _arm_map(rows, table, arm):
    return {r["deal"]: r["net_bb"] for r in _full(rows, table) if r["arm"] == arm}


def _deals_of_style(rows, table, style):
    if style == "all":
        return {r["deal"] for r in _full(rows, table)}
    return {r["deal"] for r in _full(rows, table) if r["focal_style"] == style}


def _paired(a_map, b_map, deals):
    ds = sorted(deals & a_map.keys() & b_map.keys())
    return ds, np.array([a_map[d] - b_map[d] for d in ds], dtype=np.float64)


def _k1_deltas(rows, table, deals):
    k0 = _arm_map(rows, table, "k0")
    k1a = _arm_map(rows, table, "k1a")
    k1b = _arm_map(rows, table, "k1b")
    ds = sorted(deals & k0.keys() & k1a.keys() & k1b.keys())
    return ds, np.array([0.5 * ((k1a[d] - k0[d]) + (k1b[d] - k0[d])) for d in ds])


def _k21_deltas(rows, table, deals):
    k2 = _arm_map(rows, table, "k2")
    k1a = _arm_map(rows, table, "k1a")
    k1b = _arm_map(rows, table, "k1b")
    ds = sorted(deals & k2.keys() & k1a.keys() & k1b.keys())
    return ds, np.array([k2[d] - 0.5 * (k1a[d] + k1b[d]) for d in ds])


def _rate_for(decision_rows, style_of, style, table, pair, seed, resamples):
    """Decision-change rate and deal-clustered bootstrap interval."""
    per_deal = []
    for row in decision_rows:
        if row["table"] != table or row["arm_pair"] != pair:
            continue
        if style != "all" and style_of.get(row["deal"]) != style:
            continue
        per_deal.append((row["comparable_slots"], row["changed_slots"]))
    total = sum(c for c, _ in per_deal)
    changed = sum(d for _, d in per_deal)
    rate = changed / total if total else 0.0
    if total == 0:
        return 0.0, 0.0, 0.0
    comp = np.array([c for c, _ in per_deal], dtype=np.float64)
    chg = np.array([d for _, d in per_deal], dtype=np.float64)
    rates = np.empty(resamples, dtype=np.float64)
    for r in range(resamples):
        rng = np.random.default_rng(np.random.SeedSequence([seed, r]))
        idx = rng.integers(0, len(comp), size=len(comp))
        denom = comp[idx].sum()
        rates[r] = chg[idx].sum() / denom if denom else 0.0
    lo, hi = np.percentile(rates, [2.5, 97.5])
    return rate, float(lo), float(hi)


@dataclass
class SummaryBundle:
    deals: list
    decisions: list
    contrasts: list
    styles: list
    streets: list
    placebo: list
    mix: list
    robustness: list
    audit: dict

    def tables(self):
        return {
            "deals.csv": (DEALS_COLUMNS, self.deals),
            "decisions.csv": (DECISIONS_COLUMNS, self.decisions),
            "contrasts.csv": (CONTRASTS_COLUMNS, self.contrasts),
            "styles.csv": (STYLES_COLUMNS, self.styles),
            "streets.csv": (STREETS_COLUMNS, self.streets),
            "placebo.csv": (PLACEBO_COLUMNS, self.placebo),
            "mix.csv": (MIX_COLUMNS, self.mix),
            "robustness.csv": (ROBUSTNESS_COLUMNS, self.robustness),
        }


def build_summaries(rows, decision_rows, master_seed: int, design: Design | None = None,
                    resamples: int | None = None) -> SummaryBundle:
    """Compute every summary table from deal rows; no file access."""
    design = design or Design()
    resamples = resamples or design.bootstrap_resamples
    seed_ci = child_seed(master_seed, 4)
    seed_perm = child_seed(master_seed, 4, 1)
    seed_tost = child_seed(master_seed, 4, 2)
    style_of = {}
    for row in rows:
        style_of[row["deal"]] = row["focal_style"]

    contrasts: list[dict] = []
    styles: list[dict] = []
    mix: list[dict] = []
    placebo: list[dict] = []

    # ---- family A: per-style k1-0 and k2-1, Holm m = 12 -------------------
    family_a = []
    for style in STYLES:
        deals = _deals_of_style(rows, "A", style)
        _, d10 = _k1_deltas(rows, "A", deals)
        _, d21 = _k21_deltas(rows, "A", deals)
        p10 = sign_flip_p(d10, 10_000, seed_perm)
        p21 = sign_flip_p(d21, 10_000, seed_perm)
        family_a.append((style, p10, p21, d10, d21, deals))
    adjusted = holm([p for _, p10, p21, *_ in family_a for p in (p10, p21)])

    for i, (style, p10, p21, d10, d21, deals) in enumerate(family_a):
        k2 = _arm_map(rows, "A", "k2")
        k0 = _arm_map(rows, "A", "k0")
        _, d20 = _paired(k2, k0, deals)
        rate, rate_lo, rate_hi = _rate_for(
            decision_rows, style_of, style, "A", "k2-0", seed_ci, resamples
        )
        ci10 = paired_bootstrap_ci(d10, resamples, seed_ci)
        ci21 = paired_bootstrap_ci(d21, resamples, seed_ci)
        ci20 = paired_bootstrap_ci(d20, resamples, seed_ci)
        eta = float(d20.mean())
        informative = int(rate >= INFORMATIVE_RATE and abs(eta) > NOISE_FLOOR)
        styles.append({
            "style": style,
            "eta_bb": eta, "eta_ci_lo": ci20.lo, "eta_ci_hi": ci20.hi,
            "delta_1_0_bb": float(d10.mean()),
            "delta_1_0_ci_lo": ci10.lo, "delta_1_0_ci_hi": ci10.hi,
            "delta_2_1_bb": float(d21.mean()),
            "delta_2_1_ci_lo": ci21.lo, "delta_2_1_ci_hi": ci21.hi,
            "decision_change_rate": rate, "rate_ci_lo": rate_lo, "rate_ci_hi": rate_hi,
            "informative": informative, "n_deals": len(deals),
        })
        for contrast, estimate, ci, p_holm in (
            ("k1-0", float(d10.mean()), ci10, adjusted[2 * i]),
            ("k2-1", float(d21.mean()), ci21, adjusted[2 * i + 1]),
        ):
            contrasts.append({
                "contrast": contrast, "table": "A", "street": 0, "style": style,
                "estimate_bb": estimate, "estimate_bb100": estimate * 100,
                "se": ci.se, "ci_lo": ci.lo, "ci_hi": ci.hi, "holm_p": p_holm,
                "n_deals": len(deals), "family": "A", "informative": informative,
            })
        contrasts.append({
            "contrast": "k2-0", "table": "A", "street": 0, "style": style,
            "estimate_bb": eta, "estimate_bb100": eta * 100, "se": ci20.se,
            "ci_lo": ci20.lo, "ci_hi": ci20.hi, "holm_p": "", "n_deals": len(deals),
            "family": "descriptive", "informative": informative,
        })

    # ---- pooled descriptive row -----------------------------------------
    all_deals = _deals_of_style(rows, "A", "all")
    k2 = _arm_map(rows, "A", "k2")
    k0 = _arm_map(rows, "A", "k0")
    _, d20 = _paired(k2, k0, all_deals)
    ci20 = paired_bootstrap_ci(d20, resamples, seed_ci)
    contrasts.append({
        "contrast": "k2-0", "table": "A", "street": 0, "style": "all",
        "estimate_bb": float(d20.mean()), "estimate_bb100": float(d20.mean()) * 100,
        "se": ci20.se, "ci_lo": ci20.lo, "ci_hi": ci20.hi, "holm_p": "",
        "n_deals": len(all_deals), "family": "descriptive", "informative": 0,
    })

    # ---- placebo: pooled gate + per-style diagnostic ---------------------
    placebo_deals = all_deals
    for scope in ("all",) + STYLES:
        if scope == "all":
            deals = placebo_deals
        else:
            deals = _deals_of_style(rows, "A", scope)
        p_map = _arm_map(rows, "A", "placebo")
        if not p_map:
            continue
        _, d = _paired(p_map, k0, deals)
        rate, rate_lo, rate_hi = _rate_for(
            decision_rows, style_of, scope, "A", "placebo-0", seed_ci, resamples
        )
        tost = tost_equivalence(d, PLACEBO_MARGIN, 0.025, resamples, seed_tost)
        placebo.append({
            "scope": scope, "estimate_bb": float(d.mean()), "se": tost.ci.se,
            "ci_lo": tost.ci.lo, "ci_hi": tost.ci.hi, "rate": rate,
            "rate_ci_lo": rate_lo, "rate_ci_hi": rate_hi, "p_lo": tost.p_lo,
            "p_hi": tost.p_hi, "margin": PLACEBO_MARGIN,
            "equivalent": int(tost.equivalent), "n_deals": len(d),
        })
        if scope == "all":
            contrasts.append({
                "contrast": "placebo-0", "table": "A", "street": 0, "style": "all",
                "estimate_bb": float(d.mean()), "estimate_bb100": float(d.mean()) * 100,
                "se": tost.ci.se, "ci_lo": tost.ci.lo, "ci_hi": tost.ci.hi,
                "holm_p": "", "n_deals": len(d), "family": "G", "informative": 0,
            })

    # ---- family C: DiD between tables -----------------------------------
    has_table_b = any(r["table"] == "B" for r in rows)
    family_c = []
    for style in (STYLES if has_table_b else ()):
        deals_a = _deals_of_style(rows, "A", style)
        deals_b = _deals_of_style(rows, "B", style)
        both = deals_a & deals_b
        _, d20a = _paired(_arm_map(rows, "A", "k2"), _arm_map(rows, "A", "k0"), both)
        _, d20b = _paired(_arm_map(rows, "B", "k2"), _arm_map(rows, "B", "k0"), both)
        did = d20b - d20a
        p = sign_flip_p(did, 10_000, seed_perm)
        family_c.append((style, did, d20a, d20b, both, p))
    adjusted_c = holm([p for *_, p in family_c])
    for i, (style, did, d20a, d20b, both, _p) in enumerate(family_c):
        ci_did = paired_bootstrap_ci(did, resamples, seed_ci)
        ci_a = paired_bootstrap_ci(d20a, resamples, seed_ci)
        ci_b = paired_bootstrap_ci(d20b, resamples, seed_ci)
        informative = 0
        for row in styles:
            if row["style"] == style:
                informative = row["informative"]
        mix.append({
            "style": style,
            "eta_a": float(d20a.mean()), "eta_a_ci_lo": ci_a.lo, "eta_a_ci_hi": ci_a.hi,
            "eta_b": float(d20b.mean()), "eta_b_ci_lo": ci_b.lo, "eta_b_ci_hi": ci_b.hi,
            "did": float(did.mean()), "did_ci_lo": ci_did.lo, "did_ci_hi": ci_did.hi,
            "se": ci_did.se, "holm_p": adjusted_c[i], "n_deals": len(both),
            "informative": informative,
        })
        contrasts.append({
            "contrast": "did", "table": "DiD", "street": 0, "style": style,
            "estimate_bb": float(did.mean()), "estimate_bb100": float(did.mean()) * 100,
            "se": ci_did.se, "ci_lo": ci_did.lo, "ci_hi": ci_did.hi,
            "holm_p": adjusted_c[i], "n_deals": len(both), "family": "C",
            "informative": informative,
        })

    # ---- exploratory street profile (Mathematician, common population) ---
    streets = _build_streets(rows, style_of, master_seed, resamples, seed_ci)

    robustness = _build_robustness(rows, styles, style_of, master_seed)

    return SummaryBundle(
        deals=rows,
        decisions=decision_rows,
        contrasts=contrasts,
        styles=styles,
        streets=streets,
        placebo=placebo,
        mix=mix,
        robustness=robustness,
        audit={},
    )


def _fork_map(rows, street):
    return {
        r["deal"]: r["net_bb"] - r["baseline_net_bb"]
        for r in rows
        if r["table"] == "A" and r["kind"] == "fork" and r["snapshot_street"] == street
    }


def _build_streets(rows, style_of, master_seed, resamples, seed_ci):
    k2 = _arm_map(rows, "A", "k2")
    k0 = _arm_map(rows, "A", "k0")
    forks = {t: _fork_map(rows, t) for t in (1, 2, 3)}
    common = set(k0) & set(k2)
    for t in (1, 2, 3):
        common &= set(forks[t])
    common = {d for d in common if style_of.get(d) == "Mathematician"}
    out = []
    if not common:
        return out
    deals = sorted(common)
    matrix = np.column_stack([
        np.array([k2[d] - k0[d] for d in deals]),
        np.array([forks[1][d] for d in deals]),
        np.array([forks[2][d] for d in deals]),
        np.array([forks[3][d] for d in deals]),
    ])
    for t in range(4):
        ci = paired_bootstrap_ci(matrix[:, t], resamples, seed_ci)
        out.append({
            "street": t, "style": "Mathematician", "population": "common",
            "n_deals": len(deals), "estimate_bb": float(matrix[:, t].mean()),
            "se": ci.se, "ci_lo": ci.lo, "ci_hi": ci.hi,
        })
    # Slope S of the four-point profile, bootstrapped over deals.
    slopes = np.empty(resamples, dtype=np.float64)
    x = np.arange(4, dtype=np.float64)
    x_centered = x - x.mean()
    denom = float((x_centered**2).sum())
    for r in range(resamples):
        rng = np.random.default_rng(np.random.SeedSequence([seed_ci, 999_000 + r]))
        idx = rng.integers(0, len(deals), size=len(deals))
        means = matrix[idx].mean(axis=0)
        slopes[r] = float((x_centered * (means - means.mean())).sum() / denom)
    lo, hi = np.percentile(slopes, [2.5, 97.5])
    out.append({
        "street": "slope", "style": "Mathematician", "population": "common",
        "n_deals": len(deals), "estimate_bb": float(slopes.mean()),
        "se": float(slopes.std(ddof=1)), "ci_lo": float(lo), "ci_hi": float(hi),
    })
    # Nested secondary row: t = 0 over every Mathematician deal, not comparable.
    every = sorted(d for d in set(k0) & set(k2) if style_of.get(d) == "Mathematician")
    nested = np.array([k2[d] - k0[d] for d in every])
    ci = paired_bootstrap_ci(nested, resamples, seed_ci)
    out.append({
        "street": 0, "style": "Mathematician", "population": "nested",
        "n_deals": len(every), "estimate_bb": float(nested.mean()),
        "se": ci.se, "ci_lo": ci.lo, "ci_hi": ci.hi,
    })
    return out


def _build_robustness(rows, styles, style_of, master_seed):
    """R1 seed split, R2 hurdle identity, R6/R7 placeholders for the full run."""
    out = []
    for style_row in styles:
        style = style_row["style"]
        deals = _deals_of_style(rows, "A", style)
        k2 = _arm_map(rows, "A", "k2")
        k0 = _arm_map(rows, "A", "k0")
        ds, d20 = _paired(k2, k0, deals)
        ci = BootstrapCI(style_row["eta_ci_lo"], style_row["eta_ci_hi"], 0.0)
        full = float(d20.mean())
        for half, want in (("even", 0), ("odd", 1)):
            sub = [d for d in ds if (d // 36) % 2 == want]
            if not sub:
                continue
            est = float(np.mean([k2[d] - k0[d] for d in sub]))
            out.append({
                "check": "R1", "style": style, "value": est,
                "ci_lo": ci.lo, "ci_hi": ci.hi,
                "agree": int(ci.lo <= est <= ci.hi), "detail": f"{half}_blocks_full={full:.6g}",
            })
        non_zero = float(np.mean(d20 != 0))
        if non_zero > 0:
            effect = float(d20[d20 != 0].mean())
            identity = int(np.sign(full) == np.sign(non_zero * effect) or full == 0)
            out.append({
                "check": "R2", "style": style, "value": effect,
                "ci_lo": 0.0, "ci_hi": non_zero, "agree": identity,
                "detail": f"P(nonzero)={non_zero:.6g}",
            })
    out.append({
        "check": "R3", "style": "all", "value": "", "ci_lo": "", "ci_hi": "",
        "agree": "not_run", "detail": "requires the 1,600-iteration audit (full mode)",
    })
    out.append({
        "check": "R4", "style": "all", "value": "", "ci_lo": "", "ci_hi": "",
        "agree": "not_run", "detail": "mis-specified-belief upper bound deferred; see IMPROVEMENTS.md",
    })
    out.append({
        "check": "R5", "style": "all", "value": "", "ci_lo": "", "ci_hi": "",
        "agree": "not_run", "detail": "requires the 200-iteration audit (full mode)",
    })
    out.append({
        "check": "R6", "style": "all", "value": "", "ci_lo": "", "ci_hi": "",
        "agree": "not_run", "detail": "semi-bluff ablation runs in full mode",
    })
    out.append({
        "check": "R7", "style": "all", "value": "", "ci_lo": "", "ci_hi": "",
        "agree": "not_run", "detail": "target_live split runs in full mode",
    })
    return out


def write_bundle(bundle: SummaryBundle, out_dir, include_pilot: bool = False) -> None:
    """Write every summary CSV into ``out_dir``."""
    out = Path(out_dir)
    for name, (columns, rows) in bundle.tables().items():
        target = out / (name + ".gz") if name in LARGE_TABLES else out / name
        write_csv(target, columns, rows)
    with open(out / "audit.json", "w", encoding="utf-8") as handle:
        json.dump(bundle.audit or {"status": "not_run"}, handle, indent=2, sort_keys=True)
        handle.write("\n")
    if include_pilot:
        for name in ("pilot.csv", "pilot.json"):
            source = Path("artifacts/summaries") / name
            if source.is_file():
                (out / name).write_bytes(source.read_bytes())


def manifest_payload(config, design: Design, master_seed: int, mode: str, commands,
                     timings, prereg_commit: str = "", prereg_blob: str = "",
                     extra: dict | None = None) -> dict:
    """The manifest fields the spec fixes."""
    payload = {
        "config_digest": config_digest(config, design),
        "master_seed": master_seed,
        "mode": mode,
        # The commit and the content hash are separate: the commit pins
        # provenance, the blob lets a reader verify the frozen bytes even if
        # history is rewritten.
        "prereg_commit": prereg_commit,
        "prereg_blob": prereg_blob,
        "n_blocks": design.n_blocks,
        "tables": list(design.tables),
        "config": config.as_dict(),
        "design": design.as_dict(),
        "commands": commands,
        "timings": timings,
    }
    if extra:
        payload.update(extra)
    return payload


def summary_checksums(summary_dir) -> dict:
    """Record each large table's decompressed SHA-256 and payload size.

    Compression must not cost traceability: the manifest pins the bytes a
    reader sees, not the gzip container that happens to hold them.
    """
    out = {}
    for name in LARGE_TABLES:
        path = resolve(Path(summary_dir) / name)
        if not path.is_file():
            continue
        out[path.name] = {
            "sha256": decompressed_sha256(path),
            "uncompressed_bytes": len(decompressed_bytes(path)),
        }
    return out


def write_manifest(path: Path, payload: dict) -> None:
    """Write JSON with sorted keys so the bytes are stable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def calibrate(config, master_seed: int, workers: int = 1) -> dict:
    """Measure cost/hand on both tables over 180 deals and re-price the blocks.

    The measurement includes the fork plays because the campaign runs them;
    excluding them under-prices the run by roughly a tenth.  ``size_blocks``
    budgets core-seconds, so it receives the per-core cost: wall time times the
    worker count, divided by hand-equivalents.  The wall throughput is recorded
    separately and is not a substitute for that figure.
    """
    import time

    from pokervoi.pilot import size_blocks
    from pokervoi.runner import run_campaign as _run

    started = time.perf_counter()
    rows, _ = _run(5, workers, config, master_seed, tables=("A", "B"), with_forks=True)
    elapsed = time.perf_counter() - started
    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    seconds_per_hand_wall = elapsed / hand_equivalents
    seconds_per_hand_core = elapsed * workers / hand_equivalents
    sizing = size_blocks(4.64, seconds_per_hand_core)
    return {
        "seconds_per_hand_core": seconds_per_hand_core,
        "seconds_per_hand_wall": seconds_per_hand_wall,
        "workers": workers,
        "hand_equivalents": hand_equivalents,
        "elapsed_seconds": elapsed,
        "n_blocks": sizing.n_blocks,
        "projected_minutes": sizing.projected_minutes,
        "underpowered": sizing.underpowered,
        "resolution_bb": sizing.resolution_bb,
    }


def audit_mc(config, master_seed: int, n_deals: int, iterations=(1600, 200)) -> dict:
    """MC-fidelity audit on ~1 % of deals against the 400-iteration base."""
    from pokervoi.belief import set_mc_iterations
    from pokervoi.design import make_deal
    from pokervoi.runner import play_arm

    ids = [d for d in range(n_deals) if d % 100 == 0]
    totals = {str(it): [0, 0] for it in iterations}
    d400, d_slow = [], []
    threshold = 0.99
    pilot_meta = Path("artifacts") / "summaries" / "pilot.json"
    if pilot_meta.is_file():
        from pokervoi.pilot import audit_threshold
        threshold = audit_threshold(json.loads(pilot_meta.read_text(encoding="utf-8"))["pilot_agreement"])
    for deal_id in ids:
        deal = make_deal(deal_id, master_seed)
        # Equity is deterministic for a fixed MC budget, so cache hits across
        # arms (and the repeated 1,600-iteration pair below) return the same
        # bits. A separate cache per budget is mandatory: results from 400
        # iterations must never be reused at 1,600.
        caches: dict[int, dict] = {}
        fast = {}
        for arm in ("k0", "k1a", "k1b", "k2"):
            set_mc_iterations(400)
            fast[arm] = play_arm(deal, "A", arm, config, master_seed,
                                 equity_cache=caches.setdefault(400, {}))
        for arm in ("k0", "k1a", "k1b", "k2"):
            for it in iterations:
                set_mc_iterations(it)
                slow = play_arm(deal, "A", arm, config, master_seed,
                                equity_cache=caches.setdefault(it, {}))
                c, d = slot_counts(slow.focal_slots, fast[arm].focal_slots)
                totals[str(it)][0] += c
                totals[str(it)][1] += d
        focal = deal.focal_seat
        d400.append(fast["k2"].result.stacks_after[focal] - fast["k0"].result.stacks_after[focal])
        primary_cache = caches.setdefault(iterations[0], {})
        set_mc_iterations(iterations[0])
        slow2 = play_arm(deal, "A", "k2", config, master_seed, equity_cache=primary_cache)
        slow0 = play_arm(deal, "A", "k0", config, master_seed, equity_cache=primary_cache)
        d_slow.append(slow2.result.stacks_after[focal] - slow0.result.stacks_after[focal])
    set_mc_iterations(config.mc_iterations)
    agreement = {key: (comp - chg) / comp if comp else 0.0
                 for key, (comp, chg) in totals.items()}
    primary = str(iterations[0])
    return {
        "status": "run",
        "deals": len(ids),
        f"agreement_{primary}": agreement[primary],
        **{f"agreement_{key}": value for key, value in agreement.items()},
        "threshold": threshold,
        "pass": bool(agreement[primary] >= threshold),
        "delta_2_0_400": float(np.mean(d400)) if d400 else 0.0,
        "se_400": float(np.std(d400, ddof=1) / math.sqrt(len(d400))) if len(d400) > 1 else 0.0,
        f"delta_2_0_{primary}": float(np.mean(d_slow)) if d_slow else 0.0,
    }


def ablation(config, master_seed: int, deals: int = 180, tables=("A",)) -> dict:
    """R6: the two inherited semi-bluff branches on versus off."""
    from pokervoi.design import make_deal
    from pokervoi.policies import set_ablate_semi_bluffs
    from pokervoi.runner import run_deal

    def delta_2_0(blocks):
        flat = [row for block in blocks for row in block]
        k2 = {r["deal"]: r["net_bb"] for r in flat if r["arm"] == "k2"}
        k0 = {r["deal"]: r["net_bb"] for r in flat if r["arm"] == "k0"}
        common = sorted(set(k2) & set(k0))
        return float(np.mean([k2[d] - k0[d] for d in common])) if common else 0.0

    base = [run_deal(make_deal(d, master_seed), config, master_seed, tables=tables)[0]
            for d in range(deals)]
    set_ablate_semi_bluffs(True)
    try:
        off = [run_deal(make_deal(d, master_seed), config, master_seed, tables=tables)[0]
               for d in range(deals)]
    finally:
        set_ablate_semi_bluffs(False)
    return {"delta_with": delta_2_0(base), "delta_without": delta_2_0(off), "deals": deals}


def r7_rows(rows, styles) -> list[dict]:
    """Report Delta(2-0) split by whether the designated seat was live."""
    out = []
    for style_row in styles:
        style = style_row["style"]
        k2 = {(r["deal"], r["target_live"]): r["net_bb"] for r in rows
              if r["table"] == "A" and r["arm"] == "k2" and r["focal_style"] == style}
        k0 = {r["deal"]: r["net_bb"] for r in rows
              if r["table"] == "A" and r["arm"] == "k0" and r["focal_style"] == style}
        for live in (1, 0):
            values = [v - k0[d] for (d, flag), v in k2.items() if flag == live and d in k0]
            if values:
                out.append({
                    "check": "R7", "style": style, "value": float(np.mean(values)),
                    "ci_lo": "", "ci_hi": "", "agree": "descriptive",
                    "detail": f"target_live={live}, n={len(values)}",
                })
    return out
