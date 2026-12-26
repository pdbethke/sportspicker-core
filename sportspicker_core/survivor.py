"""
Survivor: each round a member picks a team, never the same team twice, and
a pick that goes wrong costs a life. A member's score is
their winning picks, so with several picks a round a member who lasts longer
can still score less than one who went out sooner.

A pool is set up by three choices the caller makes and passes in, none of
which has a default here:

- ``lives``: how many wrong picks a member can take. They are out in the
  first round where their wrong picks reach it. One life is the classic pool.
- the side, ``SurvivorSide``: ``WIN`` pools pick a team to win, ``LOSE``
  pools ("last loser") a team to lose. Either way a tie is wrong.
- how many picks a round holds: a round is a sequence of verdicts, one per
  pick, so a pool that asks for two picks from some round on simply hands
  over two verdicts.

Four pieces, each free of storage and clocks:

- ``survivor_result`` re-reads an engine's result for a survivor pick. A pick
  is right only by its team winning outright (WIN) or losing outright (LOSE):
  a tied game, which the winner engine counts right for everyone, is wrong on
  either side (Peter, 2026-11-27). Like the spread and confidence rules it
  keeps the engine's tiebreaker and refuses an engine that pays more than 0
  or 1, or a sport whose result has its own detail (a fight is decided by its
  method, not by who outscored whom).
- ``survivor_pick_error`` is the one-team-once rule.
- ``survivor_pool`` reads the rounds in order and says who is alive, what each
  member won and lost, and the round that decided the pool.
- ``survivor_history`` reads one member's verdicts alone: whether they are
  still in. Not a pool of one, which is decided by the first round its
  member survives, so a later loss would never count against them.

A member's score is their winning picks, and it counts every win up to and
including the round that put them out (Peter: wins in the round that ends a
run still count). What a survivor contest pays is not a rule here. It is one
pot, the contest's whole budget, paid once the pool is decided with those
wins as each member's score, through ``award_round`` like any round (Peter,
2026-11-27: "one pot at the end"). Members with the same score are tied, so
the strategy treats them as such; a field where nobody won a pick is a field
where nobody scored, which ``award_round`` already splits evenly. The
guarantee needs nothing new.

The caller turns its own rows into verdicts. A cancelled round is not a
round here at all; a pick on a game that will not be played is NO_CONTEST;
a member with no pick once picking has closed is eliminated. Those are the
caller's to decide because they depend on what it stores; this module only
counts.
"""
import dataclasses
from collections.abc import Iterable, Mapping, Sequence
from enum import Enum

from .engines import BaseScoringEngine, MatchOutcome, ScoringResult
from .formats import _check_unit_result


class Verdict(Enum):
    """What one round did to one member still in the pool."""
    #: Their pick won.
    SURVIVED = "survived"
    #: Their pick lost or tied, or they made none in time.
    ELIMINATED = "eliminated"
    #: Their game will not be played: no life lost, and no win, since nobody
    #: won it (Peter, 2026-12-25).
    NO_CONTEST = "no_contest"
    #: Not known yet: their game is still to be decided, or they may still pick.
    PENDING = "pending"


SURVIVED, ELIMINATED = Verdict.SURVIVED, Verdict.ELIMINATED
NO_CONTEST, PENDING = Verdict.NO_CONTEST, Verdict.PENDING


class SurvivorSide(Enum):
    """Which end of a game a pool's picks are on."""
    #: Pick a team to win outright.
    WIN = "win"
    #: Pick a team to lose outright ("last loser").
    LOSE = "lose"


WIN, LOSE = SurvivorSide.WIN, SurvivorSide.LOSE


@dataclasses.dataclass(frozen=True)
class SurvivorStanding:
    membership_id: int
    alive: bool
    #: Winning picks, up to and including the round that put the member out.
    wins: int
    #: Wrong or missing picks, up to and including the round that put the
    #: member out. It can exceed ``lives`` when two picks lose in that round.
    losses: int
    #: Index of the round that put the member out; None while alive.
    eliminated_in: int | None


@dataclasses.dataclass(frozen=True)
class SurvivorHistory:
    """One member's own run, whatever the rest of the pool did."""
    alive: bool
    #: Winning picks, up to and including the round that put the member out.
    wins: int
    #: Wrong or missing picks, up to and including the round that put the
    #: member out. It can exceed ``lives`` when two picks lose in that round.
    losses: int
    #: Index of the round that put the member out; None while alive.
    eliminated_in: int | None


@dataclasses.dataclass(frozen=True)
class SurvivorPool:
    standings: dict[int, SurvivorStanding]
    #: Index of the round that decided the pool; None while it is open.
    decided_in: int | None


def survivor_result(result: ScoringResult, picked_team_id: int | None,
                    outcome: MatchOutcome, *, side: SurvivorSide) -> ScoringResult:
    """
    The result of a survivor pick on `picked_team_id`: right, paying 1, only
    if that team won outright (side WIN) or lost outright (side LOSE). A tie
    is wrong on either side, as is no team named; so is a game with no result
    yet. The engine's tiebreaker is kept.
    """
    if not isinstance(side, SurvivorSide):
        raise ValueError(f"side must be a SurvivorSide (WIN or LOSE), not {side!r}")
    _check_unit_result(result, "survivor picks")
    if not isinstance(outcome, MatchOutcome):
        raise TypeError(f"outcome must be a MatchOutcome, not {type(outcome).__name__}")
    if outcome.detail is not None:
        raise ValueError(
            "a survivor pick needs a side that outscores the other; a sport whose "
            "result has its own detail is decided some other way"
        )
    BaseScoringEngine.check_in_match(picked_team_id, outcome, "the pick")
    winner = outcome.winner_team_id
    if picked_team_id is None or winner is None:
        right = False
    elif side is WIN:
        right = winner == picked_team_id
    else:
        right = winner != picked_team_id
    return dataclasses.replace(result, is_correct=right, points_earned=int(right))


def survivor_pick_error(team_id: int | None, used_team_ids: Iterable[int]) -> str | None:
    """Why `team_id` cannot be a member's survivor pick, given the teams
    their other rounds already used; None if it can."""
    if team_id is None:
        return "a survivor pick names a team"
    if team_id in set(used_team_ids):
        return "that team has already been used in this survivor pool; each team once"
    return None


def _check_lives(lives: int) -> None:
    if isinstance(lives, bool) or not isinstance(lives, int) or lives < 1:
        raise ValueError(f"lives must be a whole number of at least 1, not {lives!r}")


def _check_round(slots: Sequence[Verdict]) -> None:
    """A round is one verdict per pick, and a member always has at least one."""
    if isinstance(slots, (Verdict, str)) or not isinstance(slots, Sequence):
        raise ValueError(f"a round is a sequence of verdicts, not {slots!r}")
    if not slots:
        raise ValueError("a round has no verdicts; a member has at least one pick to judge each round")
    for verdict in slots:
        if not isinstance(verdict, Verdict):
            raise ValueError(f"{verdict!r} is not a survivor verdict")


def _read_round(slots: Sequence[Verdict], wins: int, losses: int, lives: int):
    """
    One round's verdicts for a member still in: the new (wins, losses), and
    whether that round puts them out. Every verdict of the round counts, even
    past the life that ends the run, so the order of picks inside a round
    never changes a score. A PENDING one counts for nothing yet, and a
    NO_CONTEST one never counts for anything.
    """
    wins += sum(v is SURVIVED for v in slots)
    losses += sum(v is ELIMINATED for v in slots)
    return wins, losses, losses >= lives


def survivor_history(rounds: Sequence[Sequence[Verdict]], *, lives: int) -> SurvivorHistory:
    """
    One member's run from their verdicts, round by round in order, each round
    a sequence of one verdict per pick: out in the first round where their
    ELIMINATED verdicts, added up, reach `lives`, with every SURVIVED verdict
    up to and including that round counted as a win; still in while they have
    not. A PENDING verdict leaves them in, as it does in the pool, and does
    not hide a loss in a later round. Rounds after the one that put them out
    are read and ignored.

    The question a member's next pick asks ("am I still in?"), as apart
    from the pool's ("has it been won?"), which ``survivor_pool`` answers.
    For a pool not yet decided the two agree member by member.
    """
    _check_lives(lives)
    wins = losses = 0
    out_in = None
    for index, slots in enumerate(rounds):
        _check_round(slots)
        if out_in is not None:
            continue
        wins, losses, out = _read_round(slots, wins, losses, lives)
        if out:
            out_in = index
    return SurvivorHistory(alive=out_in is None, wins=wins, losses=losses, eliminated_in=out_in)


def survivor_pool(entrants: Iterable[int], rounds: Sequence[Mapping[int, Sequence[Verdict]]],
                  *, lives: int) -> SurvivorPool:
    """
    The pool after `rounds`, in order, each mapping every entrant to its
    verdicts for that round, one per pick (an eliminated member's later
    verdicts are read and ignored).

    It is decided in the first complete round that leaves one member alive
    or none, or once every round is complete; never before a round has been
    played, so a pool of one is not won by default. A round is complete when
    nobody who was still in at its start has a PENDING verdict in it: that
    includes a member the round puts out, whose wins in it are part of their
    score. Rounds after the decision change nothing: the pool has been won.
    """
    _check_lives(lives)
    members = list(entrants)
    entered = set(members)
    wins = {m: 0 for m in members}
    losses = {m: 0 for m in members}
    out_in: dict[int, int] = {}
    decided_in = None
    complete_so_far = True

    for index, verdicts in enumerate(rounds):
        stray = set(verdicts) - entered
        if stray:
            raise ValueError(f"members {sorted(stray)} have a verdict but are not an entrant")
        missing = entered - set(verdicts)
        if missing:
            raise ValueError(f"members {sorted(missing)} have no verdict in round {index}")
        for slots in verdicts.values():
            _check_round(slots)

        if decided_in is not None:
            continue
        pending = False
        for member in members:
            if member in out_in:
                continue
            slots = verdicts[member]
            wins[member], losses[member], out = _read_round(
                slots, wins[member], losses[member], lives)
            if out:
                out_in[member] = index
            if PENDING in slots:
                pending = True
        complete_so_far = complete_so_far and not pending
        if complete_so_far and len(entered) - len(out_in) <= 1:
            decided_in = index

    if decided_in is None and complete_so_far and rounds:
        decided_in = len(rounds) - 1

    standings = {
        m: SurvivorStanding(membership_id=m, alive=m not in out_in, wins=wins[m],
                            losses=losses[m], eliminated_in=out_in.get(m))
        for m in members
    }
    return SurvivorPool(standings=standings, decided_in=decided_in)
