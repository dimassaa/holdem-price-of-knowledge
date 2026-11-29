#!/usr/bin/env python
"""Build the committed 169x5 preflop equity table (40,000 iterations/class).

Run once; the table and its sha256 sidecar are committed so no campaign or CI
job ever pays this cost. Usage::

    python scripts/build_preflop_table.py [--iterations 40000] [--seed 20261129]
"""

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.preflop import build_preflop_table, sha256_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=40_000)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "preflop_equity.npz")
    args = parser.parse_args()

    table = build_preflop_table(args.iterations, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, equity=table)
    digest = sha256_file(args.out)
    (args.out.with_suffix(args.out.suffix + ".sha256")).write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {args.out} {table.shape} {table.dtype} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
