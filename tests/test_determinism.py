"""Determinism: worker-count invariance and rerun stability of committed bytes."""

import hashlib
from pathlib import Path

from pokervoi.campaign import DEALS_COLUMNS, write_csv
from pokervoi.config import Config
from pokervoi.runner import run_campaign

ROOT = Path(__file__).resolve().parents[1]


def _bytes(tmp_path: Path, workers: int, seed: int = 20261129) -> bytes:
    rows, _ = run_campaign(1, workers, Config(mc_iterations=40), seed,
                           tables=("A",), with_forks=True, deal_ids=range(3))
    path = tmp_path / f"deals_{workers}_{seed}.csv"
    write_csv(path, DEALS_COLUMNS, rows)
    return path.read_bytes()


def test_determinism_across_workers(tmp_path):
    """3 deals at 1 vs 4 workers must serialise to the same sha256."""
    one = _bytes(tmp_path, 1)
    four = _bytes(tmp_path, 4)
    assert hashlib.sha256(one).hexdigest() == hashlib.sha256(four).hexdigest()


def test_summary_bytes_stable_across_reruns(tmp_path):
    first = _bytes(tmp_path, 1, seed=99)
    second = _bytes(tmp_path, 1, seed=99)
    assert first == second
