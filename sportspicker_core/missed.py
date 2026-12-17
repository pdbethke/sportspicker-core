"""
Missed picks: what a member who did not pick a game, or a whole round, gets.

A pool either leaves a missed game at nothing or fills it in, and either
leaves a missed round at nothing, fills it in, or gives the member the
round's lowest score less a penalty. Which of those a contest plays is the
caller's; this module holds the arithmetic they need: the side an auto-pick
takes, the stakes auto-picks use in a confidence round, and what a replaced
round is worth.

Nothing here guesses. A favourite that does not exist (no line, or a line of
zero) is None, not the home side, and a round nobody played replaces nothing
rather than paying zero as though that were somebody's score. The caller
leaves those at no pick and no score, where a person can see them.

An auto-pick is then scored by the ordinary rules, and a replacement is
ordinary points: strategies read a round's points as relative weights, so a
round with either in it still pays exactly its pot.
"""
import hashlib
from collections.abc import Iterable
from decimal import Decimal

from .formats import _check_int, confidence_slate_error
from .spreads import check_line


def auto_pick_side(rule: str, *, home_line: Decimal | None, seed: str) -> str | None:
    """
    The side an auto-pick takes, "home" or "away"; None when the rule names
    no side for this game.

    `rule` is home, away, favourite or random. The favourite is the side
    giving points on `home_line`, the home side's handicap (`spreads`); with
    no line, or a line of zero, there is none. Random is worked out from
    `seed`, which must name the member and the game: the same seed always
    gives the same side, so scoring a game again never flips a pick.
    """
    if home_line is not None:
        check_line(home_line)
    if rule in ("home", "away"):
        return rule
    if rule == "favourite":
        if home_line is None or home_line == 0:
            return None
        return "home" if home_line < 0 else "away"
    if rule == "random":
        if not isinstance(seed, str):
            raise TypeError(f"a seed must be text, not {type(seed).__name__}")
        if not seed:
            raise ValueError("a random side needs a seed that names the member and the game")
        return "home" if hashlib.sha256(seed.encode()).digest()[0] % 2 == 0 else "away"
    raise ValueError(f"no auto-pick rule is called {rule!r}; it is home, away, favourite or random")


def fill_confidence(used: Iterable[int], game_count: int, missed: int) -> list[int]:
    """
    The stakes for a member's `missed` games in a confidence round of
    `game_count`: the lowest values they have not used, lowest first.

    `used` is the stakes of the picks they made, which must be a valid slate
    (`formats.confidence_slate_error`). More missed games than values left
    raises: the caller has counted a game twice.
    """
    _check_int(missed, "the missed game count")
    if missed < 0:
        raise ValueError(f"the missed game count cannot be negative, not {missed}")
    used = list(used)
    error = confidence_slate_error(used, game_count)
    if error is not None:
        raise ValueError(error)
    free = sorted(set(range(1, game_count + 1)) - set(used))
    if missed > len(free):
        raise ValueError(f"{missed} missed games but only {len(free)} confidence values left")
    return free[:missed]


def replacement_points(scores: Iterable[int], penalty: int) -> int | None:
    """
    What a missed round is worth under the lowest-score rule: the lowest of
    `scores`, the round's scores of the members who played it, less
    `penalty`, and never below zero. None when nobody played.
    """
    _check_int(penalty, "the penalty")
    if penalty < 0:
        raise ValueError(f"the penalty cannot be negative, not {penalty}")
    scores = list(scores)
    for score in scores:
        _check_int(score, "a round score")
    if not scores:
        return None
    return max(min(scores) - penalty, 0)
