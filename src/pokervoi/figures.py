"""Publication figures, generated only from committed summaries.

Okabe-Ito palette, 300 dpi, no 3-D, no dual axes, direct labels where the
figure allows it. Each figure has one message; when a smoke run has not
produced the data a full run would (forks, table B, sessions), the figure says
so in the panel instead of drawing an invented line.
"""

from pathlib import Path
import base64
import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

OKABE = {
    "black": "#000000",
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermillion": "#D55E00",
    "purple": "#CC79A7",
    "grey": "#999999",
}
DPI = 300
SAVE_KW = dict(dpi=DPI, bbox_inches="tight", metadata={"Software": None, "Creation Time": None})


def _read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return rows


def _f(row, key, default=float("nan")):
    value = row.get(key, "")
    if value in ("", None):
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _style_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=8)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontsize(8)


def _placeholder(ax, message):
    ax.set_axis_off()
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=9,
            color=OKABE["grey"], wrap=True, transform=ax.transAxes)


def _save(fig, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def fig01(summaries: Path, out: Path):
    rows = _read(summaries / "styles.csv")
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    if not rows:
        _placeholder(ax, "no per-style contrasts in this run")
        return _save(fig, out / "fig01_per_style_value.png")
    styles = [r["style"] for r in rows]
    y = np.arange(len(styles))
    series = (
        ("delta_1_0_bb", "delta_1_0_ci_lo", "delta_1_0_ci_hi", "one card", OKABE["sky"], -0.18),
        ("delta_2_1_bb", "delta_2_1_ci_lo", "delta_2_1_ci_hi", "second card", OKABE["orange"], 0.0),
        ("eta_bb", "eta_ci_lo", "eta_ci_hi", "both cards", OKABE["blue"], 0.18),
    )
    for value_key, lo_key, hi_key, label, color, offset in series:
        values = np.array([_f(r, value_key) for r in rows])
        lo = np.array([_f(r, lo_key) for r in rows])
        hi = np.array([_f(r, hi_key) for r in rows])
        ax.errorbar(values, y + offset, xerr=[values - lo, hi - values], fmt="o",
                    color=color, ms=4, lw=1.1, capsize=2, label=label)
    ax.axvline(0, color=OKABE["black"], lw=0.7)
    ax.set_yticks(y)
    ax.set_yticklabels(
        [f"{r['style']} (nc)" if _f(r, "informative") == 0 else r["style"] for r in rows]
    )
    ax.set_xlabel("bb per hand (focal seat), 95 % CI")
    ax.set_title("What one and two revealed cards are worth, per policy", fontsize=9)
    ax.text(0.01, 0.01, "(nc) = negative control: decision-change rate < 1 %",
            transform=ax.transAxes, fontsize=7, color=OKABE["grey"])
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style_axes(ax)
    _save(fig, out / "fig01_per_style_value.png")


def fig02(summaries: Path, out: Path):
    rows = [r for r in _read(summaries / "streets.csv") if r.get("population") == "common"
            and r.get("street") != "slope"]
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    if not rows:
        _placeholder(ax, "street forks are not part of the smoke run (spec 4.6);\n"
                         "a full run draws the Mathematician profile here")
        return _save(fig, out / "fig02_street_profile.png")
    rows = sorted(rows, key=lambda r: int(r["street"]))
    x = np.array([int(r["street"]) for r in rows], dtype=float)
    y = np.array([_f(r, "estimate_bb") for r in rows])
    lo = np.array([_f(r, "ci_lo") for r in rows])
    hi = np.array([_f(r, "ci_hi") for r in rows])
    ax.errorbar(x, y, yerr=[y - lo, hi - y], fmt="-o", color=OKABE["blue"],
                ms=4, lw=1.2, capsize=2)
    ax.axhline(0, color=OKABE["black"], lw=0.7)
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xticklabels(["preflop", "flop", "turn", "river"])
    ax.set_ylabel("Δ(2−0), bb/hand (95 % CI)")
    ax.set_title("Mathematician, common river-reaching population", fontsize=9)
    ax.text(0.02, 0.03, "Δ₀ ≡ Δ₁ exactly for the other five styles",
            transform=ax.transAxes, fontsize=7, color=OKABE["grey"])
    _style_axes(ax)
    _save(fig, out / "fig02_street_profile.png")


def fig03(summaries: Path, out: Path):
    rows = _read(summaries / "styles.csv")
    fig, ax = plt.subplots(figsize=(6.2, 3.4))
    if not rows:
        _placeholder(ax, "no decision-change data in this run")
        return _save(fig, out / "fig03_decision_change.png")
    styles = [r["style"] for r in rows]
    rate = np.array([_f(r, "decision_change_rate") for r in rows]) * 100
    lo = np.array([_f(r, "rate_ci_lo") for r in rows]) * 100
    hi = np.array([_f(r, "rate_ci_hi") for r in rows]) * 100
    colors = [OKABE["blue"] if _f(r, "informative") else OKABE["grey"] for r in rows]
    ax.bar(range(len(styles)), rate, color=colors, width=0.6)
    ax.errorbar(range(len(styles)), rate, yerr=[rate - lo, hi - rate], fmt="none",
                ecolor=OKABE["black"], capsize=2, lw=1)
    ax.axhline(1.0, color=OKABE["vermillion"], ls="--", lw=1)
    ax.text(len(styles) - 0.5, 1.05, "1 % gate", ha="right", fontsize=7,
            color=OKABE["vermillion"])
    ax.set_xticks(range(len(styles)))
    ax.set_xticklabels(styles, rotation=20, ha="right")
    ax.set_ylabel("decisions changed on identical states (%)")
    ax.set_title("Who can act on the information at all", fontsize=9)
    _style_axes(ax)
    _save(fig, out / "fig03_decision_change.png")


def fig04(summaries: Path, out: Path):
    placebo = _read(summaries / "placebo.csv")
    deals = [r for r in _read(summaries / "deals.csv") if r.get("kind") == "full"
             and r.get("arm") == "k2"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.4, 3.4))
    if placebo:
        scopes = [r for r in placebo]
        y = np.arange(len(scopes))
        vals = np.array([_f(r, "estimate_bb") for r in scopes])
        lo = np.array([_f(r, "ci_lo") for r in scopes])
        hi = np.array([_f(r, "ci_hi") for r in scopes])
        left.errorbar(vals, y, xerr=[vals - lo, hi - vals], fmt="o",
                      color=OKABE["green"], ms=4, lw=1, capsize=2)
        left.axvline(0, color=OKABE["black"], lw=0.7)
        for bound in (-0.06, 0.06):
            left.axvline(bound, color=OKABE["vermillion"], ls=":", lw=1)
        left.set_yticks(y)
        left.set_yticklabels([r["scope"] for r in scopes])
        left.set_xlabel("Δ(placebo−0), bb/hand (95 % CI)")
        left.set_title("Placebo: the noise floor (±0.06 TOST)", fontsize=8)
    else:
        _placeholder(left, "placebo arm not run")
    if deals:
        styles = sorted({r["focal_style"] for r in deals})
        width = 0.38
        for li, live in enumerate((1, 0)):
            neg, zero, pos = [], [], []
            for style in styles:
                vals = [_f(r, "net_bb") for r in deals
                        if r["focal_style"] == style and int(r["target_live"]) == live]
                total = max(1, len(vals))
                neg.append(100 * sum(1 for v in vals if v < 0) / total)
                zero.append(100 * sum(1 for v in vals if v == 0) / total)
                pos.append(100 * sum(1 for v in vals if v > 0) / total)
            x = np.arange(len(styles)) + (li - 0.5) * width
            right.bar(x, neg, width, color=OKABE["vermillion"], label="negative" if li == 0 else None)
            right.bar(x, zero, width, bottom=neg, color=OKABE["grey"],
                      label="exactly zero" if li == 0 else None)
            right.bar(x, pos, width, bottom=np.array(neg) + np.array(zero),
                      color=OKABE["green"], label="positive" if li == 0 else None)
        right.set_xticks(range(len(styles)))
        right.set_xticklabels(styles, rotation=20, ha="right")
        right.set_ylabel("share of deals (%)")
        right.set_title("Zero mass by target status (k = 2)", fontsize=8)
        right.legend(frameon=False, fontsize=7)
    else:
        _placeholder(right, "no k = 2 deal rows")
    for ax in (left, right):
        _style_axes(ax)
    _save(fig, out / "fig04_placebo_and_zero_mass.png")


def fig05(summaries: Path, out: Path):
    rows = _read(summaries / "mix.csv")
    fig, ax = plt.subplots(figsize=(5.8, 3.6))
    if not rows:
        _placeholder(ax, "table B is not part of the smoke run (spec 4.6);\n"
                         "the A/B dumbbell appears after a full run")
        return _save(fig, out / "fig05_table_mix.png")
    y = np.arange(len(rows))
    a = np.array([_f(r, "eta_a") for r in rows])
    b = np.array([_f(r, "eta_b") for r in rows])
    for i in range(len(rows)):
        ax.plot([a[i], b[i]], [i, i], color=OKABE["grey"], lw=1, zorder=1)
    ax.scatter(a, y, color=OKABE["blue"], s=24, label="table A", zorder=2)
    ax.scatter(b, y, color=OKABE["orange"], s=24, label="table B", zorder=2)
    ax.axvline(0, color=OKABE["black"], lw=0.7)
    ax.set_yticks(y)
    ax.set_yticklabels([r["style"] for r in rows])
    ax.set_xlabel("η = Δ(2−0), bb/hand")
    ax.set_title("Does a loose-aggressive table pay information more?", fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    _style_axes(ax)
    _save(fig, out / "fig05_table_mix.png")


def fig06(summaries: Path, out: Path):
    rows = _read(summaries / "sessions.csv")
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    if not rows:
        _placeholder(ax, "session arm skipped in smoke mode (spec 4.6):\n"
                         "40 pairs x 500 hands run only under `make full`")
        return _save(fig, out / "fig06_session.png")
    for arm, color in (("k0", OKABE["grey"]), ("k2", OKABE["purple"])):
        vals = sorted(_f(r, "net_bb") for r in rows if r.get("arm") == arm)
        if not vals:
            continue
        x = np.array(vals)
        y = np.arange(1, len(x) + 1) / len(x) * 100
        ax.step(x, y, where="post", color=color, lw=1.4, label=arm)
        ruin = sum(1 for r in rows if r.get("arm") == arm and _f(r, "ruined") == 1)
        ax.text(x[0], 96 - 6 * (arm == "k2"), f"{arm}: ruined {ruin}/{len(vals)}",
                fontsize=7, color=color)
    ax.axvline(0, color=OKABE["black"], lw=0.7)
    ax.set_xlabel("session net, bb over up to 500 hands")
    ax.set_ylabel("cumulative share (%)")
    ax.set_title("Survival view: sessions with ruin, not the headline", fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style_axes(ax)
    _save(fig, out / "fig06_session.png")


def fig07(summaries: Path, out: Path, explorer_json: Path):
    data = {}
    if explorer_json.is_file():
        data = json.loads(explorer_json.read_text(encoding="utf-8"))
    curve = data.get("equity_curve", {})
    fig, ax = plt.subplots(figsize=(5.4, 3.5))
    if not curve:
        _placeholder(ax, "scenario browser data not built in this run")
        return _save(fig, out / "fig07_equity_shift.png")
    x = curve["n_opp"]
    for label, key, color in (("k = 0", "k0", OKABE["grey"]),
                              ("k = 1", "k1", OKABE["sky"]),
                              ("k = 2", "k2", OKABE["blue"])):
        ax.plot(x, curve[key], "-o", color=color, ms=3, lw=1.2, label=label)
        ax.text(x[-1] + 0.08, curve[key][-1], label, fontsize=8, color=color,
                va="center")
    ax.set_xlabel("opponents still live")
    ax.set_ylabel("equity of the focal hand")
    ax.set_title("The mechanism: a revealed card shifts the belief", fontsize=9)
    ax.set_xlim(min(x) - 0.2, max(x) + 0.9)
    _style_axes(ax)
    _save(fig, out / "fig07_equity_shift.png")


def build_figures(summary_dir, figure_dir, mode: str = "full", explorer_json=None):
    """Generate all seven figures; missing smoke inputs become labelled panels."""
    summaries = Path(summary_dir)
    out = Path(figure_dir)
    out.mkdir(parents=True, exist_ok=True)
    explorer = Path(explorer_json) if explorer_json else out.parent / "reports" / "explorer.json"
    fig01(summaries, out)
    fig02(summaries, out)
    fig03(summaries, out)
    fig04(summaries, out)
    fig05(summaries, out)
    fig06(summaries, out)
    fig07(summaries, out, explorer)
    return sorted(p.name for p in out.glob("fig*.png"))


def png_dpi(path: Path) -> float:
    """Read the PNG pHYs chunk's dots-per-inch without a Pillow dependency."""
    data = path.read_bytes()
    idx = data.find(b"pHYs")
    if idx < 0:
        return 0.0
    chunk = data[idx + 4 : idx + 4 + 9]
    ppm_x = int.from_bytes(chunk[0:4], "big")
    return ppm_x * 0.0254


def png_data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
