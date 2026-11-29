"""Frozen rule configuration, the single source of rule truth.

Seven fields exactly as the spec's digest contract fixes them. ``Design``
(block count, tables, arms) lives in :mod:`pokervoi.design`; keeping the two
apart is what lets the config digest be stable across sample sizes.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Config:
    num_players: int = 6
    sb: int = 1
    bb: int = 2
    initial_stack: int = 200
    min_bet: int = 2
    max_aggressions: int = 4
    mc_iterations: int = 400

    def as_dict(self) -> dict:
        return asdict(self)
