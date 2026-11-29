"""Determinism: worker-count invariance and rerun stability of committed bytes."""

import hashlib
from pathlib import Path

from pokervoi.campaign import DEALS_COLUMNS, write_csv
from pokervoi.config import Config
from pokervoi.runner import run_campaign

ROOT = Path(__file__).resolve().parents[1]


def _bytes(workers: int, seed: int = 20261129) -> bytes:
    rows, _ = run_campaign(1, workers, Config(mc_iterations=40), seed,
                           tables=("A",), with_forks=True, deal_ids=range(3))
    path = Path("/tmp") / f"deals_{workers}_{seed}.csv"
    write_csv(path, DEALS_COLUMNS, rows)
    data = path.read_bytes()
    path.unlink()
    return data


def test_determinism_across_workers():
    """3 deals at 1 vs 4 workers must serialise to the same sha256."""
    one = _bytes(1)
    four = _bytes(4)
    assert hashlib.sha256(one).hexdigest() == hashlib.sha256(four).hexdigest()


def test_summary_bytes_stable_across_reruns():
    first = _bytes(1, seed=99)
    second = _bytes(1, seed=99)
    assert first == second
