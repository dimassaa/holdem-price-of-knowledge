"""Figures, report and browser contract, plus the independent verifier."""

import csv
import json
import re
from pathlib import Path

import numpy as np
import pytest

from pokervoi.campaign import (
    DECISIONS_COLUMNS,
    DEALS_COLUMNS,
    build_summaries,
    manifest_payload,
    write_csv,
)
from pokervoi.config import Config
from pokervoi.design import Design, config_digest
from pokervoi.explorer import build_explorer_files, check_html
from pokervoi.figures import build_figures, png_dpi
from pokervoi.report import build_report
from pokervoi.runner import run_campaign
from pokervoi.verify import verify_digest, verify_summaries

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests" / "data" / "reference" / "summaries"


def test_all_figures_exist_and_are_300dpi(tmp_path):
    names = build_figures(REFERENCE, tmp_path / "figures")
    assert names == [
        "fig01_per_style_value.png", "fig02_street_profile.png",
        "fig03_decision_change.png", "fig04_placebo_and_zero_mass.png",
        "fig05_table_mix.png", "fig06_session.png", "fig07_equity_shift.png",
    ]
    for name in names:
        path = tmp_path / "figures" / name
        assert path.stat().st_size > 1000
        assert 295 <= png_dpi(path) <= 305, name


def test_browser_is_self_contained(tmp_path):
    json_path, html_path = build_explorer_files(tmp_path / "reports")
    assert json_path.is_file()
    assert html_path.stat().st_size < 200 * 1024
    assert check_html(html_path) == []
    text = html_path.read_text(encoding="utf-8")
    assert "http://" not in text and "https://" not in text
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(data["scenarios"]) == 12
    assert set(data["equity_curve"]) == {"n_opp", "k0", "k1", "k2"}


def test_report_contains_every_headline_number(tmp_path):
    out = tmp_path / "run"
    (out / "summaries").mkdir(parents=True)
    for path in REFERENCE.glob("*.csv"):
        (out / "summaries" / path.name).write_bytes(path.read_bytes())
    design = Design(n_blocks=1, tables=("A",))
    payload = manifest_payload(Config(), design, 20261129, "smoke", ["pytest"], {},
                               extra={"config_digest": config_digest(Config(), design)})
    (out / "manifest.json").write_text(json.dumps(payload), encoding="utf-8")

    page = build_report(out, include_browser=True).read_text(encoding="utf-8")
    assert "http://" not in page and "https://" not in page
    assert page.count("data:image/png;base64,") == 7
    assert "Smoke artifact" in page
    with open(REFERENCE / "styles.csv", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            assert f"{float(row['eta_bb']):+.3f}" in page
            assert f"{float(row['eta_ci_lo']):+.3f}" in page


def test_verify_recomputes_headline_and_cis_independently(tmp_path):
    rows, decisions = run_campaign(1, 1, Config(), 20261129, tables=("A",),
                                   with_forks=True, deal_ids=range(12))
    (tmp_path / "summaries").mkdir()
    write_csv(tmp_path / "summaries" / "deals.csv", DEALS_COLUMNS, rows)
    write_csv(tmp_path / "summaries" / "decisions.csv", DECISIONS_COLUMNS, decisions)
    design = Design(n_blocks=1, tables=("A",))
    bundle = build_summaries(rows, decisions, 20261129, design, resamples=500)
    for name, (columns, table_rows) in bundle.tables().items():
        write_csv(tmp_path / "summaries" / name, columns, table_rows)
    manifest = manifest_payload(
        Config(), design, 20261129, "custom", ["pytest"], {},
        extra={"config_digest": config_digest(Config(), design), "resamples": 500},
    )
    assert verify_summaries(tmp_path / "summaries", manifest) == []
    assert verify_digest(manifest) == []

    # The verifier must be able to fail: shift one committed estimate.
    path = tmp_path / "summaries" / "styles.csv"
    text = path.read_text(encoding="utf-8")
    first = text.splitlines()[1].split(",")
    first[1] = f"{float(first[1]) + 1e-6:.10g}"
    lines = text.splitlines()
    lines[1] = ",".join(first)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert verify_summaries(tmp_path / "summaries", manifest)
