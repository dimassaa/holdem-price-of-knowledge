"""The randomized complete block design of the campaign.

The deal is the unit. ``j = d mod 36`` fixes the focal seat and button so that
every (focal seat, button) pair occurs once per 36-deal block; the focal
position is a function of the block only, which makes position orthogonal to
style. Table B keeps the focal style and seats a loose-aggressive table
around it, so the H3 difference-in-differences is paired within deal.
"""

from dataclasses import asdict, dataclass
import hashlib
import json

import numpy as np

from pokervoi.config import Config
from pokervoi.policies import STYLE_ORDER
from pokervoi.rng import generator, subseed

TABLE_B_FILL = ("Loose", "Aggressive", "Loose", "Aggressive", "Loose")


@dataclass(frozen=True)
class Design:
    """Everything that identifies a campaign besides the rule config."""

    n_blocks: int = 2700
    master_seed: int = 20261129
    tables: tuple[str, ...] = ("A", "B")
    reveal_streets: tuple[int, ...] = (0, 1, 2, 3)
    arms: tuple[str, ...] = ("k0", "k1a", "k1b", "k2", "placebo")
    placebo: bool = True
    bootstrap_resamples: int = 10_000
    audit_fraction: float = 0.01
    contract: str = "v2-leak-closed"

    def as_dict(self) -> dict:
        return asdict(self)


def config_digest(config: Config, design: Design) -> str:
    """16-hex digest of the frozen rule config plus the design."""
    payload = json.dumps(
        {"config": config.as_dict(), "design": design.as_dict()},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


@dataclass(frozen=True)
class Deal:
    """One dealt hand and the seats it is played from."""

    deal: int
    block: int
    focal_seat: int
    button: int
    designated_seat: int
    focal_style: str
    designated_style_a: str
    designated_style_b: str
    styles_a: tuple[str, ...]
    styles_b: tuple[str, ...]
    deck: np.ndarray


def table_styles(table: str, focal_seat: int) -> tuple[str, ...]:
    """Seat -> style for table A or B."""
    if table == "A":
        return STYLE_ORDER
    styles: list[str | None] = [None] * 6
    styles[focal_seat] = STYLE_ORDER[focal_seat]
    for offset, style in enumerate(TABLE_B_FILL, start=1):
        styles[(focal_seat + offset) % 6] = style
    return tuple(styles)  # type: ignore[arg-type]


def make_deal(deal_id: int, master_seed: int) -> Deal:
    """Build one scheduled deal; the deck is the only random draw."""
    j = deal_id % 36
    block = deal_id // 36
    focal = j % 6
    button = (j // 6 + focal) % 6
    r = int(subseed(master_seed, 2, deal_id).generate_state(1)[0])
    designated = (focal + 1 + (r % 5)) % 6
    styles_a = table_styles("A", focal)
    styles_b = table_styles("B", focal)
    rng = generator(master_seed, 1, deal_id)
    deck = np.arange(52, dtype=np.int32)
    rng.shuffle(deck)
    return Deal(
        deal=deal_id,
        block=block,
        focal_seat=focal,
        button=button,
        designated_seat=designated,
        focal_style=styles_a[focal],
        designated_style_a=styles_a[designated],
        designated_style_b=styles_b[designated],
        styles_a=styles_a,
        styles_b=styles_b,
        deck=deck,
    )


def deal_schedule(n_deals: int, master_seed: int) -> list[Deal]:
    """The full schedule in deal order."""
    return [make_deal(d, master_seed) for d in range(n_deals)]


def deal_holes(deck: np.ndarray, button: int, n: int = 6) -> list[np.ndarray]:
    """Two cards per seat clockwise from the button; the board follows on.

    Returns holes in seat-index order. The board cursor after this is ``2*n``.
    """
    holes: list[np.ndarray | None] = [None] * n
    for offset in range(n):
        seat = (button + offset) % n
        holes[seat] = deck[2 * offset : 2 * offset + 2].copy()
    return holes  # type: ignore[return-value]
