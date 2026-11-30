"""Static report and the scenario browser, generated from committed summaries.

The report is one HTML file with inline CSS, inline JSON for the browser, and
the figures embedded as data URIs, so it opens from ``file://`` with no
network. Every number in it is read from ``summaries/*.csv``; a smoke run is
labelled as a bound, never as a result.
"""

from pathlib import Path
import html
import json

from pokervoi.explorer import build_explorer_files
from pokervoi.figures import build_figures, png_data_uri
from pokervoi.summary_io import read_csv_rows, resolve


def _read(path: Path) -> list[dict]:
    """Read a summary CSV, resolving the ``.csv.gz`` sibling when present."""
    return read_csv_rows(path)


def _f(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fmt(value, digits=3):
    try:
        return f"{float(value):+.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _table(columns, rows) -> str:
    if not rows:
        return '<p class="muted">No rows in this artifact.</p>'
    head = "".join(f"<th>{html.escape(c)}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(row.get(c, '')))}</td>" for c in columns) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _scenario_tables(summaries: Path, names) -> str:
    parts = []
    for name in names:
        uri = png_data_uri(summaries.parent / "figures" / name)
        caption = {
            "fig01_per_style_value.png": "Figure 1. Per-policy value of one and two revealed cards; bars are 95 % CIs over deals.",
            "fig02_street_profile.png": "Figure 2. Mathematician street profile on the common river-reaching population; 95 % CI.",
            "fig03_decision_change.png": "Figure 3. Share of decisions changed on identical states, with the 1 % gate.",
            "fig04_placebo_and_zero_mass.png": "Figure 4. Placebo delta with its TOST margin and the distribution of exact-zero payoffs.",
            "fig05_table_mix.png": "Figure 5. Per-policy eta on table A versus the loose-aggressive table B.",
            "fig06_session.png": "Figure 6. Session net ECDF with ruin counts; descriptive only.",
            "fig07_equity_shift.png": "Figure 7. Equity against the number of live opponents for k = 0, 1, 2.",
        }[name]
        parts.append(f'<figure><img alt="{html.escape(caption)}" src="{uri}"><figcaption>{html.escape(caption)}</figcaption></figure>')
    return "\n".join(parts)


def build_report(out_dir, include_browser: bool = True, report_dir=None) -> Path:
    """Regenerate figures, the browser and ``reports/index.html`` for ``out_dir``."""
    out = Path(out_dir)
    summaries = out / "summaries"
    reports = Path(report_dir) if report_dir is not None else out / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    explorer_path = None
    if include_browser:
        explorer_path, _ = build_explorer_files(reports)

    figures = build_figures(summaries, out / "figures", explorer_json=explorer_path)

    manifest = {}
    if (out / "manifest.json").is_file():
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    mode = manifest.get("mode", "custom")

    styles = _read(summaries / "styles.csv")
    placebo = _read(summaries / "placebo.csv")
    contrasts = _read(summaries / "contrasts.csv")
    streets = _read(summaries / "streets.csv")
    mix = _read(summaries / "mix.csv")
    sessions = _read(summaries / "sessions.csv")

    banner = ""
    if mode == "smoke":
        banner = (
            '<p class="warn"><strong>Smoke artifact.</strong> This run is a bound only: '
            '180 deals, table A, five arms, Monte Carlo at 400 iterations. No number '
            'here is a result and none may be quoted in README or the article.</p>'
        )

    headline = ""
    if styles:
        rows = "".join(
            "<tr>"
            f"<td>{html.escape(r['style'])}</td>"
            f"<td>{_fmt(r['eta_bb'])}</td>"
            f"<td>[{_fmt(r['eta_ci_lo'])}, {_fmt(r['eta_ci_hi'])}]</td>"
            f"<td>{_f(r['decision_change_rate']) * 100:.2f} %</td>"
            f"<td>{'informative' if _f(r['informative']) else 'negative control'}</td>"
            "</tr>"
            for r in styles
        )
        headline = (
            "<h2>Headline, per policy</h2>"
            "<p>eta = Δ(2−0) at the preflop, table A, in bb per hand, 95 % percentile "
            "bootstrap over deals. η = Δ(1−0) + Δ(2−1) exactly. The resolution of the "
            "design is computed from the frozen sizing rule, never typed.</p>"
            "<table><thead><tr><th>policy</th><th>eta (bb/hand)</th><th>95 % CI</th>"
            "<th>decision-change rate</th><th>gate</th></tr></thead><tbody>"
            f"{rows}</tbody></table>"
        )

    placebo_block = ""
    if placebo:
        pooled = [r for r in placebo if r["scope"] == "all"]
        if pooled:
            r = pooled[0]
            placebo_block = (
                "<h2>Placebo gate</h2>"
                f"<p>Δ(P−0), pooled: {_fmt(r['estimate_bb'])} bb/hand "
                f"(95 % CI [{_fmt(r['ci_lo'])}, {_fmt(r['ci_hi'])}]); TOST margin "
                f"±{_f(r['margin']):.2f}, p_lo = {_f(r['p_lo']):.3f}, "
                f"p_hi = {_f(r['p_hi']):.3f}; "
                f"{'equivalent' if _f(r['equivalent']) else 'not equivalent in this run'}.</p>"
            )

    differences = ""
    if mix:
        differences = (
            "<h2>Opponent mix (family C)</h2>"
            + _table(("style", "eta_a", "eta_b", "did", "did_ci_lo", "did_ci_hi",
                      "holm_p", "n_deals"), mix)
        )

    street_block = ""
    if streets:
        street_block = "<h2>Exploratory street profile</h2>" + _table(
            ("street", "style", "population", "n_deals", "estimate_bb", "ci_lo", "ci_hi"),
            streets,
        )

    session_block = ""
    if sessions:
        session_block = (
            "<h2>Session arm (descriptive)</h2>"
            "<p>Stacks persist for up to 500 hands; a seat below 2 chips is frozen "
            "and reports its frozen stack. This is a survival view, not profitability.</p>"
            + _table(("pair", "arm", "net_bb", "hands_played", "frozen_stack", "ruined",
                      "ended_early"), sessions[:20])
        )

    figure_html = _scenario_tables(summaries, figures)

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The price of knowledge in six Hold'em policies</title>
<style>
:root {{ --ink:#111; --muted:#555; --warn:#D55E00; --rule:#ddd; }}
body {{ font-family: system-ui, sans-serif; max-width: 60rem; margin: 2rem auto;
        padding: 0 1rem; color: var(--ink); line-height: 1.5; background: #fff; }}
h1 {{ font-size: 1.5rem; }} h2 {{ font-size: 1.1rem; margin-top: 2rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: .9rem; margin: .8rem 0; }}
th, td {{ text-align: left; padding: .35rem .5rem; border-bottom: 1px solid var(--rule); }}
figure {{ margin: 1.4rem 0; }} img {{ max-width: 100%; height: auto; }}
figcaption {{ font-size: .85rem; color: var(--muted); }}
.muted {{ color: var(--muted); }} .warn {{ color: var(--warn); font-weight: 600; }}
code {{ font-size: .85em; }}
</style></head><body>
<h1>What is one or two revealed hole cards worth, per policy?</h1>
{banner}
<p>Six fixed non-deceptive policies in 6-max pot-limit Hold'em, 100 bb stacks reset
every hand. The focal seat sees k of one designated opponent's hole cards from the
start of a street; nothing else changes. Confirmatory families are A (per-style
one-card and second-card contrasts, Holm m = 12) and C (the A/B difference in
differences, m = 6). The placebo is a validity gate, not a result.</p>
{headline}
{placebo_block}
{differences}
{street_block}
{session_block}
<h2>Figures</h2>
{figure_html}
<h2>Reproduce</h2>
<p><code>make setup &amp;&amp; make test &amp;&amp; make smoke</code>; the campaign is
<code>make full</code> and the independent recompute is <code>make verify</code>.
The manifest records the config digest, master seed, versions and measured timings.
This page is generated only from <code>summaries/*.csv</code>.</p>
<p class="muted">Mode: {html.escape(mode)}. Config digest:
<code>{html.escape(str(manifest.get('config_digest', 'n/a')))}</code>.</p>
</body></html>
"""
    path = reports / "index.html"
    path.write_text(page, encoding="utf-8")
    return path


def _auto_out() -> Path | None:
    full = resolve(Path("artifacts") / "summaries" / "deals.csv")
    if full.is_file():
        return Path("artifacts")
    smoke = resolve(Path("artifacts") / "smoke" / "summaries" / "deals.csv")
    if smoke.is_file():
        return Path("artifacts") / "smoke"
    return None


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    out = args.out or _auto_out()
    if out is None:
        print("no campaign summaries found; run `make smoke` or `make full` first")
        return 1
    report_dir = Path("reports") if Path(out) == Path("artifacts") else None
    path = build_report(out, include_browser=not args.no_browser, report_dir=report_dir)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
