#!/usr/bin/env python
"""Measure per-core hand cost and project the full campaign wall clock.

Not part of `make test` (STANDARDS section 8 forbids timing assertions in CI).
Run it on the machine that will execute the campaign::

    python scripts/check_timings.py [--deals 36] [--workers 1]

Exits non-zero when the projection exceeds the 45-minute cap. The projection
uses the spec's budget model: 1 % audit at 4x, 756 core-s reserve, 1.4
overhead, 12 cores, 2,700 blocks.  The cost passed to that model is
core-seconds per hand-equivalent (wall time times workers), not wall
throughput; dividing wall time by all cores again would under-project.
"""

import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.config import Config  # noqa: E402
from pokervoi.runner import run_campaign  # noqa: E402

BLOCKS = 2700
HAND_EQUIVALENTS_PER_DEAL = 11.20
CORES = 12
OVERHEAD = 1.4
RESERVE_CORE_SECONDS = 756.0
AUDIT_FACTOR = 1.04
CAP_MINUTES = 45.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--deals", type=int, default=36,
                        help="deals to measure (36 = one block, both tables)")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20261129)
    args = parser.parse_args()

    started = time.perf_counter()
    rows, _ = run_campaign(args.deals // 36 or 1, args.workers, Config(), args.seed,
                           tables=("A", "B"), with_forks=False,
                           deal_ids=range(args.deals))
    elapsed = time.perf_counter() - started
    hand_equivalents = sum(row["hand_equivalents"] for row in rows)
    seconds_per_hand_wall = elapsed / hand_equivalents
    seconds_per_hand_core = elapsed * args.workers / hand_equivalents
    campaign = BLOCKS * 36 * HAND_EQUIVALENTS_PER_DEAL * seconds_per_hand_core
    projected = (campaign * AUDIT_FACTOR + RESERVE_CORE_SECONDS) * OVERHEAD / CORES / 60
    print(
        f"deals={args.deals} hands={hand_equivalents:.0f} elapsed={elapsed:.2f}s "
        f"wall_ms_per_hand={seconds_per_hand_wall * 1000:.2f} "
        f"core_ms_per_hand={seconds_per_hand_core * 1000:.2f} "
        f"projected_full_minutes={projected:.1f} cap={CAP_MINUTES:.0f}"
    )
    return 0 if projected <= CAP_MINUTES else 1


if __name__ == "__main__":
    raise SystemExit(main())
