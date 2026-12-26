"""
Dropped rounds: a contest that forgives each member's worst rounds.

A member's total leaves out their lowest rounds. Which ones is worked out
from finished rounds only, and only once more have finished than are dropped:
before that, dropping would leave a member with no round at all, and every
season would open with the whole table on nothing.

The caller lists every finished round, a missed one as zero points. This
module knows nothing about who was present; a round left out is one it cannot
drop, and would keep a worse total than the member should have.

This is one contest's own total. A championship pays each round's pot to the
whole field, so a round dropped for one member there would be a pot not paid.
"""
from collections.abc import Sequence
from dataclasses import dataclass

from .formats import _check_int


@dataclass(frozen=True)
class RoundTotal:
    """What a member made of one finished round."""

    round_id: int
    points: int
    wins: int


def dropped_rounds(rounds: Sequence[RoundTotal], drop: int) -> tuple[int, ...]:
    """
    The ids of the `drop` rounds that leave the total, in the order given.

    `rounds` is every finished round in playing order. The lowest points go
    first; between equal rounds the one with fewer wins, then the earlier.
    None go until there are more rounds than `drop`.
    """
    _check_int(drop, "the number of rounds dropped")
    if drop < 0:
        raise ValueError(f"the number of rounds dropped cannot be negative, not {drop}")
    ids = [r.round_id for r in rounds]
    if len(set(ids)) != len(ids):
        raise ValueError("a round is given more than once")
    if len(rounds) <= drop:
        return ()
    worst = sorted(range(len(rounds)), key=lambda i: (rounds[i].points, rounds[i].wins, i))
    return tuple(ids[i] for i in sorted(worst[:drop]))
