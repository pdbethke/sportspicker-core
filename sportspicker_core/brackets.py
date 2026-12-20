"""
Brackets: a knockout tree a member fills in whole before it starts.

A bracket is a set of slots, one per game. Each side of a slot is a team
seeded there, the winner of an earlier slot, or a place in a pool. So any
fixed tree is carried (a plain one, or one with byes: a team seeded into a
later round), and so is a tournament that re-seeds between rounds.

A pool re-seeds one round. Its entrants are teams seeded there or winners of
earlier slots, ranked by seed, and a side that is "place k of pool p" holds
the k-th best seed left (place 0 the best). A place is known once the teams
above it are known and outrank every team that could still arrive, so a top
seed waiting out the first round holds place 0 from the start. The NFL's divisional round is a pool of four: the top seed and the
three wild-card winners, paired best against worst (``top_against_bottom``).
A pool carries the seeds of every team that can reach it.

A bracket's items are its slots and its pools, passed together. Four
things are decided here, each free of storage and clocks:

- ``bracket_error`` says whether a set of slots is one whole tree.
- ``slot_teams`` and ``winner_error`` say which teams are in a game given the
  results so far, and whether a team can be recorded as its winner.
- ``stale_winners`` names the recorded results that no longer follow once an
  earlier one is corrected or withdrawn.
- ``bracket_pick_errors`` says whether a member's picks hang together: a
  team picked to win a later game must be one the member sent there.

A member's picks are judged on their own tree, never on results: a bracket
is a prediction made before anything is played. A pool re-seeds a member's
own picks the same way it re-seeds results. Results only decide what a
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
class _PoolSide:
    """One side of a slot: the team at `place` of pool `pool`, by seed, from 0."""
    pool: int
    place: int

    def __post_init__(self):
        _check_int(self.pool, "a pool id")
        _check_int(self.place, "a place")
        if self.place < 0:
            raise ValueError(f"a place counts from 0, not {self.place}")


@dataclasses.dataclass(frozen=True)
class Pool:
    """
    The entrants that one round re-seeds: teams seeded there or winners of
    earlier slots, ranked by `seeds` (team id to seed, lower is better) once
    all are known. `seeds` covers every team that can reach the pool.
    """
    id: int
    round: int
    entrants: tuple[_Side, ...]
    seeds: Mapping[int, int]

    def __post_init__(self):
        _check_int(self.id, "a pool id")
        _check_int(self.round, "a round")
        if self.round < 0:
            raise ValueError(f"a round counts from 0, not {self.round}")
        if not self.entrants:
            raise ValueError(f"pool {self.id} has no entrants")
        for entrant in self.entrants:
            if not isinstance(entrant, _Side):
                raise TypeError("a pool's entrants are Slot.seeded(team) or Slot.winner_of(slot)")
        for team, seed in self.seeds.items():
            _check_int(team, "a team id")
            _check_int(seed, "a seed")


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
            if not isinstance(side, (_Side, _PoolSide)):
                raise TypeError("a slot's sides are Slot.seeded(team), Slot.winner_of(slot) "
                                "or Slot.from_pool(pool, place)")

    @staticmethod
    def seeded(team: int) -> _Side:
        _check_int(team, "a team id")
        return _Side(team=team, feeder=None)

    @staticmethod
    def winner_of(slot_id: int) -> _Side:
        _check_int(slot_id, "a slot id")
        return _Side(team=None, feeder=slot_id)

    @staticmethod
    def from_pool(pool_id: int, place: int) -> _PoolSide:
        return _PoolSide(pool=pool_id, place=place)

    @property
    def sides(self) -> tuple[_Side | _PoolSide, _Side | _PoolSide]:
        return (self.a, self.b)


def top_against_bottom(entrants: int) -> list[tuple[int, int]]:
    """The places a re-seeded round pairs: best against worst, then second
    against second-worst, and so on (``[(0, 3), (1, 2)]`` for four)."""
    _check_int(entrants, "a number of entrants")
    if entrants < 2 or entrants % 2:
        raise ValueError(f"a re-seeded round pairs an even number of 2 or more, not {entrants}")
    return [(k, entrants - 1 - k) for k in range(entrants // 2)]


@dataclasses.dataclass(frozen=True)
class _Tree:
    slots: dict[int, Slot]
    pools: dict[int, Pool]


def _split(items) -> tuple[list[Slot], list[Pool]] | str:
    slots, pools = [], []
    for item in items:
        if isinstance(item, Pool):
            pools.append(item)
        elif isinstance(item, Slot):
            slots.append(item)
        else:
            raise TypeError(f"a bracket holds slots and pools, not {type(item).__name__}")
    return slots, pools


def bracket_error(items: Iterable[Slot | Pool]) -> str | None:
    """
    Why these slots and pools are not one whole knockout tree, or None when
    they are.

    Whole means: rounds count from 0 with none skipped; a side's feeder, or a
    pool entrant's, is a slot in an earlier round; every slot but one goes on
    to exactly one later slot or pool, and that one is the final; a team is
    seeded once. A pool fills slots of its own round, each of its places
    exactly once, and has a distinct seed for every team that can reach it.
    """
    slots, pools = _split(items)
    if not slots:
        return "a bracket with no games is not a bracket"
    by_id: dict[int, Slot] = {}
    for slot in slots:
        if slot.id in by_id:
            return f"slot {slot.id} is in the bracket twice"
        by_id[slot.id] = slot
    pool_by_id: dict[int, Pool] = {}
    for pool in pools:
        if pool.id in pool_by_id:
            return f"pool {pool.id} is in the bracket twice"
        pool_by_id[pool.id] = pool

    rounds = sorted({s.round for s in slots})
    if rounds != list(range(len(rounds))):
        return f"rounds count from 0 with none skipped, not {rounds}"

    fed: dict[int, str] = {}
    seeded: set[int] = set()

    def enter(side: _Side, where: str, round_: int) -> str | None:
        if side.feeder is None:
            if side.team in seeded:
                return f"team {side.team} is seeded twice"
            seeded.add(side.team)
            return None
        feeder = by_id.get(side.feeder)
        if feeder is None:
            return f"{where} waits on slot {side.feeder}, which is not in the bracket"
        if feeder.round >= round_:
            return f"{where} waits on slot {feeder.id}, which is not in an earlier round"
        if feeder.id in fed:
            return f"slot {feeder.id} feeds two games; a winner goes on to one"
        fed[feeder.id] = where
        return None

    for pool in sorted(pools, key=lambda p: (p.round, p.id)):
        for entrant in pool.entrants:
            refused = enter(entrant, f"pool {pool.id}", pool.round)
            if refused:
                return refused

    places: dict[int, set[int]] = {p: set() for p in pool_by_id}
    for slot in sorted(slots, key=lambda s: (s.round, s.id)):
        for side in slot.sides:
            if isinstance(side, _PoolSide):
                pool = pool_by_id.get(side.pool)
                if pool is None:
                    return f"slot {slot.id} takes a place in pool {side.pool}, which is not in the bracket"
                if pool.round != slot.round:
                    return (f"slot {slot.id} is in round {slot.round} but pool {pool.id} "
                            f"fills round {pool.round}")
                if side.place >= len(pool.entrants):
                    return (f"slot {slot.id} takes place {side.place} of pool {pool.id}, "
                            f"which has {len(pool.entrants)} entrants")
                if side.place in places[pool.id]:
                    return f"place {side.place} of pool {pool.id} is in two games"
                places[pool.id].add(side.place)
                continue
            refused = enter(side, f"slot {slot.id}", slot.round)
            if refused:
                return refused

    for pool in pools:
        missing = sorted(set(range(len(pool.entrants))) - places[pool.id])
        if missing:
            return f"place {missing[0]} of pool {pool.id} is in no game"
        reach = _reaching(pool.entrants, by_id, pool_by_id)
        unseeded = sorted(t for t in reach if t not in pool.seeds)
        if unseeded:
            return f"team {unseeded[0]} can reach pool {pool.id} but has no seed there"
        taken: dict[int, int] = {}
        for team in sorted(reach):
            seed = pool.seeds[team]
            if seed in taken:
                return f"teams {taken[seed]} and {team} both have seed {seed} in pool {pool.id}"
            taken[seed] = team

    finals = [s for s in slots if s.id not in fed]
    if len(finals) != 1:
        return f"a bracket has one final; {len(finals)} games here lead nowhere"
    # No check that the final is alone in the last round: a game of the last
    # round has no later game to feed, so each one is a final, and there is one.
    return None


def _reaching(sides, by_id: dict[int, Slot], pools: dict[int, Pool]) -> set[int]:
    """Every team seeded under these sides: those that can arrive through them."""
    teams: set[int] = set()
    todo = list(sides)
    while todo:
        side = todo.pop()
        if isinstance(side, _PoolSide):
            todo.extend(pools[side.pool].entrants)
        elif side.feeder is None:
            teams.add(side.team)
        else:
            todo.extend(by_id[side.feeder].sides)
    return teams


def _checked(items: Iterable[Slot | Pool]) -> _Tree:
    items = list(items)
    refused = bracket_error(items)
    if refused is not None:
        raise ValueError(refused)
    slots, pools = _split(items)
    return _Tree({s.id: s for s in slots}, {p.id: p for p in pools})


def _side_team(side, winners: Mapping[int, int], tree: _Tree) -> int | None:
    """The team on a side given these winners (results, or a member's own
    picks); None while what it waits on is undecided."""
    if isinstance(side, _PoolSide):
        pool = tree.pools[side.pool]
        teams = [_side_team(e, winners, tree) for e in pool.entrants]
        known = sorted((t for t in teams if t is not None), key=pool.seeds.__getitem__)
        if len(known) == len(teams):
            return known[side.place]
        # A place is settled early when the known teams above it outrank every
        # team that could still arrive: the top seed waiting out a wild-card
        # round holds place 0 from the start.
        floor = min(pool.seeds[t] for entrant, team in zip(pool.entrants, teams) if team is None
                    for t in _reaching([entrant], tree.slots, tree.pools))
        settled = [t for t in known if pool.seeds[t] < floor]
        return settled[side.place] if side.place < len(settled) else None
    return side.team if side.feeder is None else winners.get(side.feeder)


def _teams(slot: Slot, winners: Mapping[int, int], tree: _Tree) -> tuple[int | None, int | None]:
    return (_side_team(slot.a, winners, tree), _side_team(slot.b, winners, tree))


def slot_teams(slots: Iterable[Slot | Pool], winners: Mapping[int, int]) -> dict[int, tuple[int | None, int | None]]:
    """
    The two teams in each slot given the winners recorded so far (slot id to
    team id); None for a side whose feeder is not decided yet, and for a
    pooled side until every entrant of its pool is known.
    """
    tree = _checked(slots)
    return {s.id: _teams(s, winners, tree) for s in tree.slots.values()}


def winner_error(slots: Iterable[Slot | Pool], winners: Mapping[int, int], slot_id: int, team: int) -> str | None:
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


def stale_winners(slots: Iterable[Slot | Pool], winners: Mapping[int, int]) -> set[int]:
    """
    The slots whose recorded winner no longer follows from the others: it is
    not one of the game's two teams once every stale result under it is set
    aside. A correction or a withdrawn result low in the tree makes each
    later result that depended on it stale, all the way up.
    """
    tree = _checked(slots)
    standing = dict(winners)
    stale: set[int] = set()
    for slot in sorted(tree.slots.values(), key=lambda s: (s.round, s.id)):
        if slot.id not in standing:
            continue
        teams = _teams(slot, standing, tree)
        if None in teams or standing[slot.id] not in teams:
            stale.add(slot.id)
            del standing[slot.id]
    return stale


def bracket_pick_errors(slots: Iterable[Slot | Pool], picks: Mapping[int, int]) -> dict[int, str]:
    """
    What is wrong with a member's picks (slot id to team id), by slot; empty
    when they hang together. A pick must be one of the teams the member's own
    earlier picks send to that game, or a team seeded there. Part of a
    bracket is allowed; a pick with nothing under it is not.
    """
    tree = _checked(slots)
    errors: dict[int, str] = {}
    for slot_id, team in picks.items():
        slot = tree.slots.get(slot_id)
        if slot is None:
            errors[slot_id] = f"slot {slot_id} is not in the bracket"
            continue
        reachable = _teams(slot, picks, tree)
        if team not in reachable:
            errors[slot_id] = (f"team {team} cannot win slot {slot_id}: it is not seeded there and "
                               f"the picks before it do not send it there")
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


def pick_state(slots: Iterable[Slot | Pool], winners: Mapping[int, int], slot_id: int, team: int) -> str:
    """
    How a pick of `team` to win `slot_id` stands: RIGHT or WRONG once the
    slot is decided; before that OUT if the pick can no longer come good
    (the team has lost a game, or the game's two teams are known and it is
    not one of them, as when a re-seeded round sends it to the other game),
    and OPEN otherwise.
    """
    teams = slot_teams(slots, winners)
    if slot_id not in teams:
        raise ValueError(f"slot {slot_id} is not in the bracket")
    if slot_id in winners:
        return RIGHT if winners[slot_id] == team else WRONG
    if None not in teams[slot_id] and team not in teams[slot_id]:
        return OUT
    lost = any(team in teams[decided] and winner != team for decided, winner in winners.items()
               if decided in teams)
    return OUT if lost else OPEN
