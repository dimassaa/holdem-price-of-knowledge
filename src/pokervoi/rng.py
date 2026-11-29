"""Deterministic seed derivation.

Every random stream in the repository descends from one master seed through
:func:`subseed`, which is ``SeedSequence(entropy=master_seed, spawn_key=labels)``
exactly as the spec fixes it. The first label is a namespace:

1 deck, 2 design, 3 equity, 4 bootstrap/permutation, 5 session.

No global RNG state is ever read or written.
"""

import numpy as np


def subseed(master_seed: int, *labels: int) -> np.random.SeedSequence:
    """Return the child ``SeedSequence`` for an integer label tuple.

    All labels must be non-negative ints; ``SeedSequence`` rejects negatives
    and nested sequences, and a silent coercion here would silently change
    every stream in the campaign.
    """
    if any(not isinstance(label, int) or label < 0 for label in labels):
        raise ValueError(f"seed labels must be non-negative ints, got {labels!r}")
    return np.random.SeedSequence(entropy=master_seed, spawn_key=labels)


def generator(master_seed: int, *labels: int) -> np.random.Generator:
    """A fresh ``Generator`` for the given namespace/label path."""
    return np.random.default_rng(subseed(master_seed, *labels))


def child_seed(master_seed: int, *labels: int) -> int:
    """First 32-bit word of the child sequence, for callers that need an int."""
    return int(subseed(master_seed, *labels).generate_state(1)[0])
