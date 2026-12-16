"""
MMA Scoring Engine.

Scoring model:
  - Correct winner:                    1 point
  - Correct winner + correct method:   2 points  (1 + 1 bonus)
  - Correct winner + correct round:    2 points  (1 + 1 bonus)
  - Correct winner + method + round:   5 points  (jackpot)
  - A decision has no round to call:   it always ends in the last one. So a decision
    pick tops out at 2 points, and no round scores when the fight goes the distance.
  - Wrong winner:                      0 points
  - Draw/no-contest:                   1 point for everyone (like ties in team sports)

All in (``all_in_points``): a pick staked whole pays twice the jackpot when the
winner, method and round are all right, and nothing otherwise. How many picks a
member may stake so is the caller's rule; the engine sees one pick.

Tiebreaker:
  If the pick has predicted_home_score set, it's interpreted as a total fight time
  prediction in seconds. Tiebreaker score = |predicted - actual| (lower is better).

A fight with no FightResult, or a result or pick naming someone who was not in
the fight, raises rather than scoring zero for everyone.
"""
import dataclasses

from .base import BaseScoringEngine, ScoringResult
from .inputs import FightResult, MatchOutcome, PickInput


#: What an engine result can pay: wrong, winner, one bonus, jackpot.
_JACKPOT = 5
_PAYS = (0, 1, 2, _JACKPOT)


class MmaScoringEngine(BaseScoringEngine):

    engine_name = "mma"

    def score_pick(self, pick: PickInput, match: MatchOutcome) -> ScoringResult:
        self.check_inputs(pick, match)
        result = match.detail
        if not isinstance(result, FightResult):
            raise ValueError(
                f"an MMA match needs a FightResult as its detail to be scored, "
                f"not {type(result).__name__}"
            )
        self.check_in_match(result.winner_id, match, "the fight result")
        self.check_in_match(pick.picked_team_id, match, "the pick")

        # Draw / no-contest — everyone gets credit
        if nobody_won(result):
            return ScoringResult(is_correct=True, points_earned=1, tiebreaker_score=None)

        # Check winner
        if pick.picked_team_id != result.winner_id:
            return ScoringResult(is_correct=False, points_earned=0, tiebreaker_score=None)

        # Winner is correct — calculate bonus points
        predicted_method = self._normalize_method(pick.predicted_method or "")
        method = self._normalize_method(result.method)
        correct_method = bool(predicted_method and predicted_method == method)
        correct_round = (
            "decision" not in (predicted_method, method)
            and pick.predicted_round is not None
            and pick.predicted_round == result.round
        )

        if correct_method and correct_round:
            points = _JACKPOT
        elif correct_method or correct_round:
            points = 2  # Winner + one bonus
        else:
            points = 1  # Winner only

        # Tiebreaker: fight time prediction
        tiebreaker_score = None
        if pick.predicted_home_score is not None and result.total_fight_time_seconds is not None:
            tiebreaker_score = abs(pick.predicted_home_score - result.total_fight_time_seconds)

        return ScoringResult(
            is_correct=True,
            points_earned=points,
            tiebreaker_score=tiebreaker_score,
        )

    @staticmethod
    def _normalize_method(method: str) -> str:
        """Normalize method strings for comparison."""
        method = method.lower().strip()
        # Treat KO and TKO as the same
        if method in ("ko", "tko", "ko/tko"):
            return "ko"
        # Normalize decision variants
        if method in ("decision", "unanimous", "split", "majority"):
            return "decision"
        if method in ("sub", "submission"):
            return "submission"
        if method in ("dq", "disqualification"):
            return "dq"
        return method


def nobody_won(fight: FightResult) -> bool:
    """A draw or a no contest: every pick on it is credited alike."""
    return fight.method in ("draw", "no_contest") or fight.winner_id is None


def all_in_points(result: ScoringResult, match: MatchOutcome) -> ScoringResult:
    """
    The result of a pick its member went all in on: twice the jackpot if the
    engine paid the jackpot, nothing if it paid less.

    `result` is what ``MmaScoringEngine`` said of the pick on `match`; anything
    it could not have said raises. Correctness (was the winner right?) and the
    tiebreaker pass through unchanged. A draw or no contest is left as it is:
    nobody could have called it, so nothing was at stake.
    """
    if not isinstance(result, ScoringResult):
        raise TypeError(f"result must be a ScoringResult, not {type(result).__name__}")
    if not isinstance(match.detail, FightResult):
        raise ValueError("only a fight can be gone all in on: its match needs a FightResult")
    if result.points_earned not in _PAYS:
        raise ValueError(f"the MMA engine never pays {result.points_earned}")
    if nobody_won(match.detail):
        return result
    won = result.points_earned == _JACKPOT
    return dataclasses.replace(result, points_earned=2 * _JACKPOT if won else 0)
