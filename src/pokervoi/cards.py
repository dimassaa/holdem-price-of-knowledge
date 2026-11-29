"""Card and deck primitives, ported verbatim from the upstream engine.

Cards are integers 0..51 with ``id = (rank - 2) * 4 + suit``. Integers keep the
Monte Carlo path vectorized; these maps are the single source of truth.
"""

import numpy as np

SUITS = (0, 1, 2, 3)
RANKS = tuple(range(2, 15))

_RANK_OF = np.arange(52, dtype=np.int8) // 4 + 2
_SUIT_OF = np.arange(52, dtype=np.int8) % 4


def card_id(rank: int, suit: int) -> int:
    """Return the 0..51 id for a (rank, suit) pair."""
    return (rank - 2) * 4 + suit


def rank_of(card) -> int:
    """Return the poker rank (2..14) of a card id."""
    return int(_RANK_OF[card])


def suit_of(card) -> int:
    """Return the suit (0..3) of a card id."""
    return int(_SUIT_OF[card])


def new_deck() -> np.ndarray:
    """Return an ordered 52-card deck as int32 (ids 0..51)."""
    return np.arange(52, dtype=np.int32)


def shuffle_deck(rng, deck: np.ndarray) -> np.ndarray:
    """Return a shuffled copy of ``deck`` using the supplied numpy Generator."""
    shuffled = deck.copy()
    rng.shuffle(shuffled)
    return shuffled
