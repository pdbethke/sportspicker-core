"""
Pick formats: how a round weights the picks an engine has already scored.

An engine answers "was this pick right, and what is it worth on its own?".
A format answers a different question, asked across a member's whole slate
for a round. The main one is **confidence points**, the common pick'em rule:
in a round of N games a member ranks each pick with a distinct value from 1
to N, and a correct pick earns its value instead of a point. Two smaller
rules sit beside it: a **best bet**, a marked pick that pays more when right,
and how many picks a round takes when a contest asks for some of its games.

It sits beside the engines rather than inside them on purpose. An engine
sees one pick and one match; the slate rule (distinct values, each within
1..N) is about every pick a member made in the round, which no engine is
given. Keeping the weight out of `PickInput` also leaves the input contract,
which has no defaults, unchanged for every existing caller.

Confidence applies only to an engine that pays 0 or 1. An engine that already
weights its picks (MMA pays 1, 2 or 5) is refused: multiplying a weight by a
confidence value is not a rule anyone plays, and doing it quietly would be
the kind of silently unfair table this library exists to rule out.

What a format does to a championship needs no rule here. Strategies read a
round's points as relative weights and normalise them into shares of the
pot, so a confidence round still pays exactly its pot.
"""
import dataclasses
from collections import Counter
from collections.abc import Iterable

from .engines import ScoringResult


def _check_int(value, what: str) -> None:
    # bool is an int subclass; True staked as 1 would be a caller's bug.
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{what} must be an integer, not {type(value).__name__}")


def _check_unit_result(result, rule: str) -> None:
    """
    Refuse a result that is not an engine's plain right-or-wrong: anything
    but a ScoringResult that paid 0 or 1 and agrees with its own verdict.
    Shared by every rule that re-reads a pick's result (confidence points,
    the spread), so they refuse the same things in the same words.
    """
    if not isinstance(result, ScoringResult):
        raise TypeError(f"result must be a ScoringResult, not {type(result).__name__}")
    if result.points_earned not in (0, 1):
        raise ValueError(
            f"{rule} need an engine that pays 0 or 1 per pick; this "
            f"result paid {result.points_earned}"
        )
    if result.points_earned != int(result.is_correct):
        raise ValueError(
            f"the result disagrees with itself: is_correct={result.is_correct} "
            f"but it paid {result.points_earned}"
        )


def confidence_points(result: ScoringResult, confidence: int) -> ScoringResult:
    """
    The result of a pick staked at `confidence`: its value if it was right,
    nothing if it was wrong.

    `result` is what the sport's engine said. It must have paid 0 or 1 and
    agree with its own verdict; anything else raises, since it means a
    weighted engine or a broken result rather than a pick to score.
    Correctness and the tiebreaker pass through unchanged.
    """
    _check_unit_result(result, "confidence points")
    _check_int(confidence, "a confidence value")
    if confidence < 1:
        raise ValueError(f"a confidence value must be at least 1, not {confidence}")
    return dataclasses.replace(
        result, points_earned=confidence if result.is_correct else 0
    )


def confidence_slate_error(values: Iterable[int], game_count: int) -> str | None:
    """
    Why a member's confidence values for a round are not a valid slate, or
    None if they are.

    Valid means each value is within 1..`game_count` and none is used twice.
    A partial slate is valid: a member may save as they go, and a game left
    unpicked scores nothing. Non-integers raise rather than being reported,
    since they are a caller's bug, not a member's choice.
    """
    _check_int(game_count, "the game count")
    if game_count < 0:
        raise ValueError(f"the game count cannot be negative, not {game_count}")
    values = list(values)
    for value in values:
        _check_int(value, "a confidence value")

    if len(values) > game_count:
        return (
            f"{len(values)} confidence values for a round of {game_count} "
            f"games; each game takes one"
        )
    outside = sorted({v for v in values if v < 1 or v > game_count})
    if outside:
        listed = ", ".join(str(v) for v in outside)
        return f"confidence values must be 1 to {game_count}; {listed} is outside that"
    repeated = sorted(v for v, n in Counter(values).items() if n > 1)
    if repeated:
        listed = ", ".join(str(v) for v in repeated)
        return f"each confidence value can be used once; {listed} is used more than once"
    return None


def picks_asked(picks_per_round: int | None, game_count: int) -> int:
    """
    The most picks a round of `game_count` games takes from a member: every
    game when `picks_per_round` is None, else that many, or all the games of
    a round that has fewer.

    In a confidence contest this is the N of the slate's 1..N.
    """
    _check_int(game_count, "the game count")
    if game_count < 0:
        raise ValueError(f"the game count cannot be negative, not {game_count}")
    if picks_per_round is None:
        return game_count
    _check_int(picks_per_round, "the number of picks a round")
    if picks_per_round < 1:
        raise ValueError(f"a round takes at least 1 pick, not {picks_per_round}")
    return min(picks_per_round, game_count)


def best_bet_points(result: ScoringResult, points: int) -> ScoringResult:
    """
    The result of a pick marked as a best bet: `points` if it was right,
    nothing if it was wrong. A wrong one takes nothing away: a round's points
    are weights, which cannot be negative.

    `result` must have paid 0 or 1, as for confidence points. `points` below 2
    raises: a best bet worth no more than a plain pick marks nothing.
    """
    _check_unit_result(result, "best bets")
    _check_int(points, "a best bet's points")
    if points < 2:
        raise ValueError(f"a best bet pays at least 2 points, not {points}")
    return dataclasses.replace(result, points_earned=points if result.is_correct else 0)
