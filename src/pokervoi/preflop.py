"""169-class preflop indexing and the committed preflop equity table.

The 169 classes are enumerated exactly as upstream: 13 pairs, then 78 suited
non-pairs, then 78 offsuit non-pairs. The table is built once by
``scripts/build_preflop_table.py`` at 40,000 iterations per class and is read
from ``artifacts/preflop_equity.npz``; no runtime code recomputes it.
"""

import hashlib
import os
from pathlib import Path

import numpy as np

from pokervoi.cards import card_id, rank_of, suit_of
from pokervoi.equity import calc_equity
from pokervoi.rng import generator

_INDEX = np.full((15, 15, 2), -1, dtype=np.int32)


def _build_index() -> None:
    nxt = 0
    for r in range(2, 15):
        _INDEX[r][r][0] = nxt
        _INDEX[r][r][1] = nxt
        nxt += 1
    for hi in range(2, 15):
        for lo in range(2, hi):
            _INDEX[hi][lo][1] = nxt
            _INDEX[lo][hi][1] = nxt
            nxt += 1
    for hi in range(2, 15):
        for lo in range(2, hi):
            _INDEX[hi][lo][0] = nxt
            _INDEX[lo][hi][0] = nxt
            nxt += 1


_build_index()


def hand_type_index(rank_a: int, rank_b: int, suited: int) -> int:
    """Canonical 0..168 start-hand index for a rank pair and suit flag."""
    return int(_INDEX[rank_a][rank_b][suited])


def start_hand_type(hand) -> int:
    """Canonical index for a two-card starting hand."""
    a, b = int(hand[0]), int(hand[1])
    suited = 1 if suit_of(a) == suit_of(b) else 0
    return hand_type_index(rank_of(a), rank_of(b), suited)


def representative_for(index: int) -> np.ndarray:
    """A deterministic concrete two-card hand whose class is ``index``."""
    for hi in range(2, 15):
        for lo in range(2, hi + 1):
            for suited in (0, 1):
                if hand_type_index(hi, lo, suited) != index:
                    continue
                if hi == lo:
                    return np.array([card_id(hi, 0), card_id(hi, 1)], dtype=np.int32)
                if suited:
                    return np.array([card_id(hi, 0), card_id(lo, 0)], dtype=np.int32)
                return np.array([card_id(hi, 0), card_id(lo, 1)], dtype=np.int32)
    raise AssertionError(f"no hand for index {index}")


def build_preflop_table(iterations: int = 40_000, seed: int = 20261129) -> np.ndarray:
    """Equity of all 169 classes vs 1..5 random opponents, ``(169, 5) float32``.

    Each (class, opponent count) pair gets its own child stream, so the table
    is reproducible without depending on iteration order across processes.
    """
    table = np.empty((169, 5), dtype=np.float32)
    for idx in range(169):
        hand = representative_for(idx)
        for opp in range(1, 6):
            rng = generator(seed, idx, opp)
            table[idx, opp - 1] = calc_equity(
                hand, np.empty(0, dtype=np.int32), opp, rng, iterations
            )
    return table


def project_root() -> Path:
    """Repository root, derived from this file's location (never a home path)."""
    return Path(__file__).resolve().parents[2]


def table_path() -> Path:
    """Resolved committed-table path; ``POKERVOI_PREFLOP_TABLE`` overrides it."""
    override = os.environ.get("POKERVOI_PREFLOP_TABLE")
    if override:
        return Path(override)
    return project_root() / "artifacts" / "preflop_equity.npz"


def sha256_file(path: Path) -> str:
    """Hex sha256 of a file, used by the manifest and the sidecar."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


_TABLE: np.ndarray | None = None


def load_table() -> np.ndarray:
    """Load and validate the committed 169x5 float32 table (cached)."""
    global _TABLE
    if _TABLE is None:
        path = table_path()
        if not path.is_file():
            raise FileNotFoundError(
                f"preflop table missing at {path}; run scripts/build_preflop_table.py"
            )
        with np.load(path) as data:
            table = data["equity"]
        if table.shape != (169, 5) or table.dtype != np.float32:
            raise ValueError(f"preflop table must be (169, 5) float32, got {table.shape} {table.dtype}")
        _TABLE = table
    return _TABLE
