"""
Brackets: a knockout tree a member fills in whole before it starts.

A bracket is a set of slots, one per game. Each side of a slot is either a
team seeded there or the winner of an earlier slot, so any fixed tree is
carried: a plain one, or one with byes (a team seeded into a later round). A
tournament that re-seeds between rounds is not a fixed tree and is not this.

Four things are decided here, each free of storage and clocks:

- ``bracket_error`` says whether a set of slots is one whole tree.
- ``slot_teams`` and ``winner_error`` say which teams are in a game given the
  results so far, and whether a team can be recorded as its winner.
- ``stale_winners`` names the recorded results that no longer follow once an
  earlier one is corrected or withdrawn.
- ``bracket_pick_errors`` says whether a member's picks hang together: a
  team picked to win a later game must be one the member sent there.

A member's picks are judged on their own tree, never on results: a bracket
is a prediction made before anything is played. Results only decide what a
pick earned (``bracket_points``) and how it stands (``pick_state``).

What a bracket pays is not a rule here. Each round of the tree is a scoring
round like any other, with the same pot (``pot_for``), so a round's points
are relative weights inside it and the contest still contributes exactly its
budget. The points a round's right pick earns are the caller's to choose;
``doubling_points`` is the usual suggestion and nothing reads it as a default.
"""
import dataclasses
from collections.abc import Iterable, Mapping

from .formats import _check_int

#: How a pick stands (``pick_state``).
OPEN, RIGHT, WRONG, OUT = "open", "right", "wrong", "out"


@dataclasses.dataclass(frozen=True)
class _Side:
    """One side of a slot: a team seeded there, or the winner of `feeder`."""
    team: int | None
    feeder: int | None

    def __post_init__(self):
        if (self.team is None) == (self.feeder is None):
            raise ValueError("a side is a seeded team or the winner of an earlier game, exactly one")
        _check_int(self.team if self.feeder is None else self.feeder,
                   "a team id" if self.feeder is None else "a slot id")


@dataclasses.dataclass(frozen=True)
class Slot:
    """One game of the tree: its id, its round (0 is the first), and its two sides."""
    id: int
    round: int
    a: _Side
    b: _Side

    Side = _Side

    def __post_init__(self):
        _check_int(self.id, "a slot id")
        _check_int(self.round, "a round")
        if self.round < 0:
            raise ValueError(f"a round counts from 0, not {self.round}")
        for side in (self.a, self.b):
            if not isinstance(side, _Side):
                raise TypeError("a slot's sides are Slot.seeded(team) or Slot.winner_of(slot)")

    @staticmethod
    def seeded(team: int) -> _Side:
        _check_int(team, "a team id")
        return _Side(team=team, feeder=None)

    @staticmethod
    def winner_of(slot_id: int) -> _Side:
        _check_int(slot_id, "a slot id")
        return _Side(team=None, feeder=slot_id)

    @property
    def sides(self) -> tuple[_Side, _Side]:
        return (self.a, self.b)


def bracket_error(slots: Iterable[Slot]) -> str | None:
    """
    Why these slots are not one whole knockout tree, or None when they are.

    Whole means: rounds count from 0 with none skipped; a side's feeder is a
    slot in an earlier round; every slot but one feeds exactly one later
    slot, and that one, the final, is alone in the last round; a team is
    seeded once.
    """
    slots = list(slots)
    if not slots:
        return "a bracket with no games is not a bracket"
    by_id: dict[int, Slot] = {}
    for slot in slots:
        if slot.id in by_id:
            return f"slot {slot.id} is in the bracket twice"
        by_id[slot.id] = slot

    rounds = sorted({s.round for s in slots})
    if rounds != list(range(len(rounds))):
        return f"rounds count from 0 with none skipped, not {rounds}"

    fed: dict[int, int] = {}
    seeded: set[int] = set()
    for slot in sorted(slots, key=lambda s: (s.round, s.id)):
        for side in slot.sides:
            if side.feeder is None:
                if side.team in seeded:
                    return f"team {side.team} is seeded twice"
                seeded.add(side.team)
                continue
            feeder = by_id.get(side.feeder)
            if feeder is None:
                return f"slot {slot.id} waits on slot {side.feeder}, which is not in the bracket"
            if feeder.round >= slot.round:
                return (f"slot {slot.id} waits on slot {feeder.id}, which is not in an earlier round")
            if feeder.id in fed:
                return f"slot {feeder.id} feeds two games; a winner goes on to one"
            fed[feeder.id] = slot.id

    finals = [s for s in slots if s.id not in fed]
    if len(finals) != 1:
        return f"a bracket has one final; {len(finals)} games here lead nowhere"
    # No check that the final is alone in the last round: a game of the last
    # round has no later game to feed, so each one is a final, and there is one.
    return None


def _checked(slots: Iterable[Slot]) -> dict[int, Slot]:
    slots = list(slots)
    refused = bracket_error(slots)
    if refused is not None:
        raise ValueError(refused)
    return {s.id: s for s in slots}


def _side_team(side: _Side, winners: Mapping[int, int]) -> int | None:
    return side.team if side.feeder is None else winners.get(side.feeder)


def slot_teams(slots: Iterable[Slot], winners: Mapping[int, int]) -> dict[int, tuple[int | None, int | None]]:
    """
    The two teams in each slot given the winners recorded so far (slot id to
    team id); None for a side whose feeder is not decided yet.
    """
    by_id = _checked(slots)
    return {s.id: (_side_team(s.a, winners), _side_team(s.b, winners)) for s in by_id.values()}


def winner_error(slots: Iterable[Slot], winners: Mapping[int, int], slot_id: int, team: int) -> str | None:
    """
    Why `team` cannot be recorded as the winner of `slot_id`, or None when it
    can: both of the game's teams must be known, and it must be one of them.
    """
    teams = slot_teams(slots, winners).get(slot_id)
    if teams is None:
        return f"slot {slot_id} is not in the bracket"
    if None in teams:
        return f"the teams in slot {slot_id} are not known yet: an earlier game is undecided"
    if team not in teams:
        return f"team {team} is not in slot {slot_id}; its teams are {teams[0]} and {teams[1]}"
    return None


def stale_winners(slots: Iterable[Slot], winners: Mapping[int, int]) -> set[int]:
    """
    The slots whose recorded winner no longer follows from the others: it is
    not one of the game's two teams once every stale result under it is set
    aside. A correction or a withdrawn result low in the tree makes each
    later result that depended on it stale, all the way up.
    """
    by_id = _checked(slots)
    standing = dict(winners)
    stale: set[int] = set()
    for slot in sorted(by_id.values(), key=lambda s: (s.round, s.id)):
        if slot.id not in standing:
            continue
        teams = (_side_team(slot.a, standing), _side_team(slot.b, standing))
        if None in teams or standing[slot.id] not in teams:
            stale.add(slot.id)
            del standing[slot.id]
    return stale


def bracket_pick_errors(slots: Iterable[Slot], picks: Mapping[int, int]) -> dict[int, str]:
    """
    What is wrong with a member's picks (slot id to team id), by slot; empty
    when they hang together. A pick must be one of the teams the member's own
    earlier picks send to that game, or a team seeded there. Part of a
    bracket is allowed; a pick with nothing under it is not.
    """
    by_id = _checked(slots)
    errors: dict[int, str] = {}
    for slot_id, team in picks.items():
        slot = by_id.get(slot_id)
        if slot is None:
            errors[slot_id] = f"slot {slot_id} is not in the bracket"
            continue
        reachable = (_side_team(slot.a, picks), _side_team(slot.b, picks))
        if team not in reachable:
            errors[slot_id] = (f"team {team} cannot win slot {slot_id}: it is not seeded there and "
                               f"is not picked to win the game before it")
    return errors


def _check_points(points: int) -> None:
    _check_int(points, "a round's points")
    if points < 1:
        raise ValueError(f"a round's points are 1 or more, not {points}")


def bracket_points(round_points: int, *, picked: int, winner: int | None) -> int | None:
    """
    What a pick earned: the round's points if it named the winner, 0 if it
    did not, and None while the slot is undecided.
    """
    _check_points(round_points)
    if winner is None:
        return None
    return round_points if picked == winner else 0


def doubling_points(rounds: int, *, first: int) -> list[int]:
    """Points for each round where every round is worth twice the one before
    it, starting at `first`: the usual suggestion, for a form to offer."""
    _check_int(rounds, "a number of rounds")
    if rounds < 1:
        raise ValueError(f"a bracket has 1 or more rounds, not {rounds}")
    _check_points(first)
    return [first * 2 ** n for n in range(rounds)]


def pick_state(slots: Iterable[Slot], winners: Mapping[int, int], slot_id: int, team: int) -> str:
    """
    How a pick of `team` to win `slot_id` stands: RIGHT or WRONG once the
    slot is decided; before that OUT if the team has already lost a game, so
    the pick can no longer come good, and OPEN otherwise.
    """
    teams = slot_teams(slots, winners)
    if slot_id not in teams:
        raise ValueError(f"slot {slot_id} is not in the bracket")
    if slot_id in winners:
        return RIGHT if winners[slot_id] == team else WRONG
    lost = any(team in teams[decided] and winner != team for decided, winner in winners.items()
               if decided in teams)
    return OUT if lost else OPEN
