"""Action vocabulary, copied from the upstream engine.

A stable spelling per action so strategy code, the engine and the recorded
history can never disagree because of a typo.
"""

from collections import namedtuple

FOLD = "fold"
CHECK = "check"
CALL = "call"
BET = "bet"
RAISE = "raise"
ALLIN = "all-in"

ALL_ACTION_KINDS = (FOLD, CHECK, CALL, BET, RAISE, ALLIN)

# amount is the chip wager for BET/RAISE/CALL/ALLIN, otherwise 0.
Action = namedtuple("Action", "kind amount")
