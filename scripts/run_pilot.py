#!/usr/bin/env python
"""Run the 2,160-deal pilot and freeze its variances for the preregistration.

Usage::

    python scripts/run_pilot.py [--deals 2160] [--out artifacts/summaries]

One-time cost: roughly 2,160 x 7 hands. Not part of `make test` or CI.
"""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.pilot import run_pilot, write_pilot  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--deals", type=int, default=2160)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--audit-fraction", type=float, default=0.10)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "summaries")
    args = parser.parse_args()

    rows, meta = run_pilot(args.deals, args.seed, audit_fraction=args.audit_fraction)
    write_pilot(rows, meta, args.out)
    print(
        f"pilot rows={meta['rows']} sigma_max={meta['sigma_max']:.4f} "
        f"agreement={meta['pilot_agreement']:.4f} threshold={meta['audit_threshold']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
