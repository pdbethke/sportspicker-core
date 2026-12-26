"""
Survivor: picks a round, a team at most once, and lives that wrong picks use up.

Three things are defended here.

The verdict: a pick is right only by its team winning outright (win side) or
losing outright (lose side). A tied game, which the winner engine counts
right for everyone, is wrong on either side (Peter, 2026-11-27).

The pool: who is still alive, what each member won and lost (wins are the
score, counted through the round that puts a member out), and the round that
decided it (one member left, or none, or no rounds left). Members with the
same score tie, so they share whatever the pool pays.

A member's own history: whether one member is still in, read from their
verdicts alone. It is not a pool of one, which is decided by the first
round its member survives, after which a loss would never count.

The guarantee: a decided pool, paid as one pot through `award_round`, pays
exactly that pot under every live strategy, a field where everyone went out
in round one included.
"""
from decimal import Decimal

import pytest

from sportspicker_core import (
    ELIMINATED, LOSE, NO_CONTEST, PENDING, SURVIVED, WIN, FightResult, MatchOutcome, RoundScore, ScoringResult, Side,
    SurvivorSide,
    award_round, normalization_registry, survivor_history, survivor_pick_error, survivor_pool,
    survivor_result,
)

AWAY, HOME = 1, 2


def _game(away, home, detail=None) -> MatchOutcome:
    return MatchOutcome(away=Side(AWAY, away), home=Side(HOME, home), detail=detail)


def _engine(correct=False, points=0, tiebreaker=None) -> ScoringResult:
    return ScoringResult(is_correct=correct, points_earned=points, tiebreaker_score=tiebreaker)


class TestTheVerdict:
    def test_a_win_survives(self):
        result = survivor_result(_engine(True, 1), HOME, _game(10, 24), side=WIN)
        assert (result.is_correct, result.points_earned) == (True, 1)

    def test_a_loss_eliminates(self):
        result = survivor_result(_engine(False, 0), HOME, _game(24, 10), side=WIN)
        assert (result.is_correct, result.points_earned) == (False, 0)

    def test_a_tie_eliminates_although_the_engine_calls_it_right(self):
        result = survivor_result(_engine(True, 1), HOME, _game(17, 17), side=WIN)
        assert (result.is_correct, result.points_earned) == (False, 0)

    def test_no_side_named_eliminates(self):
        assert survivor_result(_engine(), None, _game(10, 24), side=WIN).is_correct is False

    def test_a_game_without_a_result_pays_nothing(self):
        result = survivor_result(_engine(), HOME, _game(None, None), side=WIN)
        assert (result.is_correct, result.points_earned) == (False, 0)

    def test_the_tiebreaker_passes_through(self):
        assert survivor_result(_engine(True, 1, tiebreaker=5), HOME, _game(10, 24), side=WIN).tiebreaker_score == 5

    @pytest.mark.parametrize("paid", [2, 5])
    def test_a_weighted_engine_is_refused(self, paid):
        with pytest.raises(ValueError, match="0 or 1"):
            survivor_result(_engine(True, paid), HOME, _game(10, 24), side=WIN)

    def test_a_fight_is_refused(self):
        fight = _game(0, 1, detail=FightResult(winner_id=HOME, method="ko", round=1,
                                               total_fight_time_seconds=60))
        with pytest.raises(ValueError, match="detail"):
            survivor_result(_engine(True, 1), HOME, fight, side=WIN)

    def test_a_side_not_in_the_match_is_refused(self):
        with pytest.raises(ValueError, match="not in this match"):
            survivor_result(_engine(), 99, _game(10, 24), side=WIN)

    def test_an_outcome_that_is_not_a_match_outcome_is_refused(self):
        with pytest.raises(TypeError, match="MatchOutcome"):
            survivor_result(_engine(), HOME, object(), side=WIN)


class TestTheLoserSide:
    def test_a_loser_pick_is_right_only_when_its_team_loses_outright(self):
        assert survivor_result(_engine(), AWAY, _game(1, 3), side=LOSE).is_correct
        assert not survivor_result(_engine(), HOME, _game(1, 3), side=LOSE).is_correct

    def test_a_tie_is_wrong_on_the_loser_side_too(self):
        result = survivor_result(_engine(), HOME, _game(2, 2), side=LOSE)
        assert (result.is_correct, result.points_earned) == (False, 0)

    def test_a_loser_pick_pays_one_and_keeps_the_tiebreaker(self):
        result = survivor_result(_engine(tiebreaker=5), AWAY, _game(1, 3), side=LOSE)
        assert (result.points_earned, result.tiebreaker_score) == (1, 5)

    def test_no_side_named_or_no_result_is_wrong_on_the_loser_side(self):
        assert not survivor_result(_engine(), None, _game(1, 3), side=LOSE).is_correct
        assert not survivor_result(_engine(), AWAY, _game(None, None), side=LOSE).is_correct

    def test_a_side_is_required_and_must_be_a_survivor_side(self):
        with pytest.raises(TypeError):
            survivor_result(_engine(), HOME, _game(1, 3))
        with pytest.raises(ValueError, match="side"):
            survivor_result(_engine(), HOME, _game(1, 3), side="win")

    def test_the_sides_are_win_and_lose(self):
        assert (SurvivorSide.WIN, SurvivorSide.LOSE) == (WIN, LOSE)
        assert (WIN.value, LOSE.value) == ("win", "lose")


class TestTheTeamRule:
    def test_a_fresh_team_is_allowed(self):
        assert survivor_pick_error(7, {3, 4}) is None

    def test_a_used_team_is_named(self):
        assert "already" in survivor_pick_error(3, {3, 4})

    def test_no_team_is_refused(self):
        assert survivor_pick_error(None, set()) == "a survivor pick names a team"


class TestThePool:
    def test_everyone_alive_before_any_round(self):
        pool = survivor_pool([1, 2], [], lives=1)
        assert {m: s.alive for m, s in pool.standings.items()} == {1: True, 2: True}
        assert pool.decided_in is None

    def test_a_loss_puts_a_member_out_in_that_round(self):
        pool = survivor_pool([1, 2, 3], [{1: (SURVIVED,), 2: (ELIMINATED,), 3: (SURVIVED,)}], lives=1)
        two = pool.standings[2]
        assert (two.alive, two.wins, two.eliminated_in) == (False, 0, 0)
        assert pool.standings[1].wins == 1

    def test_an_eliminated_member_stays_out_whatever_comes_after(self):
        pool = survivor_pool([1, 2, 3], [
            {1: (SURVIVED,), 2: (ELIMINATED,), 3: (SURVIVED,)},
            {1: (SURVIVED,), 2: (SURVIVED,), 3: (SURVIVED,)},
        ], lives=1)
        assert (pool.standings[2].alive, pool.standings[2].wins) == (False, 0)

    def test_the_last_one_standing_decides_it(self):
        pool = survivor_pool([1, 2, 3], [
            {1: (SURVIVED,), 2: (SURVIVED,), 3: (ELIMINATED,)},
            {1: (SURVIVED,), 2: (ELIMINATED,), 3: (ELIMINATED,)},
            {1: (SURVIVED,), 2: (ELIMINATED,), 3: (ELIMINATED,)},
        ], lives=1)
        assert pool.decided_in == 1
        # Rounds after the decision do not count: the winner has won.
        assert pool.standings[1].wins == 2

    def test_members_who_go_out_together_tie(self):
        pool = survivor_pool([1, 2, 3], [
            {1: (SURVIVED,), 2: (SURVIVED,), 3: (ELIMINATED,)},
            {1: (ELIMINATED,), 2: (ELIMINATED,), 3: (ELIMINATED,)},
        ], lives=1)
        assert pool.decided_in == 1
        assert pool.standings[1].wins == pool.standings[2].wins == 1
        assert not pool.standings[1].alive and not pool.standings[2].alive

    def test_a_pending_pick_keeps_a_member_alive_and_the_pool_open(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED,), 2: (PENDING,)}], lives=1)
        assert pool.standings[2].alive is True
        assert pool.standings[2].wins == 0
        assert pool.decided_in is None

    def test_a_pending_round_holds_the_decision_even_if_one_is_left(self):
        """Two out, one pending: the pending one may still lose and tie the others."""
        pool = survivor_pool([1, 2, 3], [{1: (PENDING,), 2: (ELIMINATED,), 3: (ELIMINATED,)}], lives=1)
        assert pool.decided_in is None

    def test_running_out_of_rounds_decides_it(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED,), 2: (SURVIVED,)}, {1: (SURVIVED,), 2: (SURVIVED,)}], lives=1)
        assert pool.decided_in == 1
        assert pool.standings[1].alive and pool.standings[2].alive

    def test_a_round_still_pending_at_the_end_is_not_decided(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED,), 2: (SURVIVED,)}, {1: (SURVIVED,), 2: (PENDING,)}], lives=1)
        assert pool.decided_in is None

    def test_a_pool_of_one_is_decided_only_after_a_round(self):
        assert survivor_pool([1], [], lives=1).decided_in is None
        assert survivor_pool([1], [{1: (SURVIVED,)}], lives=1).decided_in == 0

    def test_every_entrant_needs_a_verdict_in_every_round(self):
        with pytest.raises(ValueError, match="no verdict"):
            survivor_pool([1, 2], [{1: (SURVIVED,)}], lives=1)

    def test_a_verdict_for_someone_not_entered_is_refused(self):
        with pytest.raises(ValueError, match="not an entrant"):
            survivor_pool([1], [{1: (SURVIVED,), 9: (SURVIVED,)}], lives=1)

    def test_an_unknown_verdict_is_refused(self):
        with pytest.raises(ValueError, match="verdict"):
            survivor_pool([1], [{1: ("won",)}], lives=1)


class TestANoContest:
    """A pick on a game that is never played: nobody won it and nobody lost
    it (Peter, 2026-12-25: it no longer counts as a win)."""

    def test_it_neither_wins_nor_costs_a_life(self):
        h = survivor_history([(SURVIVED,), (NO_CONTEST,), (SURVIVED,)], lives=1)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (True, 2, 0, None)

    def test_it_does_not_hide_the_loss_beside_it(self):
        h = survivor_history([(NO_CONTEST, ELIMINATED)], lives=1)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (False, 0, 1, 0)

    def test_it_completes_the_round(self):
        pool = survivor_pool([1, 2], [{1: (NO_CONTEST,), 2: (ELIMINATED,)}], lives=1)
        assert pool.decided_in == 0
        assert pool.standings[1].alive and pool.standings[1].wins == 0


class TestAMembersHistory:
    def test_no_rounds_yet_is_alive(self):
        h = survivor_history([], lives=1)
        assert (h.alive, h.wins, h.eliminated_in) == (True, 0, None)

    def test_a_loss_after_wins_puts_the_member_out_in_that_round(self):
        # The bug this exists for: a pool of one reads this member as alive.
        assert survivor_pool([7], [{7: (SURVIVED,)}, {7: (SURVIVED,)}, {7: (ELIMINATED,)}], lives=1).standings[7].alive
        h = survivor_history([(SURVIVED,), (SURVIVED,), (ELIMINATED,)], lives=1)
        assert (h.alive, h.wins, h.eliminated_in) == (False, 2, 2)

    def test_verdicts_after_the_loss_are_ignored(self):
        h = survivor_history([(ELIMINATED,), (SURVIVED,), (SURVIVED,)], lives=1)
        assert (h.alive, h.wins, h.eliminated_in) == (False, 0, 0)

    def test_a_pending_round_keeps_the_member_in(self):
        h = survivor_history([(SURVIVED,), (PENDING,)], lives=1)
        assert (h.alive, h.wins, h.eliminated_in) == (True, 1, None)

    def test_a_later_loss_counts_while_an_earlier_round_is_pending(self):
        # Rounds can be scored out of order; the loss is a loss either way,
        # as it is in the pool.
        h = survivor_history([(PENDING,), (ELIMINATED,)], lives=1)
        assert (h.alive, h.eliminated_in) == (False, 1)
        assert survivor_pool([1, 2], [{1: (PENDING,), 2: (SURVIVED,)}, {1: (ELIMINATED,), 2: (SURVIVED,)}],
                             lives=1).standings[1].eliminated_in == 1

    def test_an_unknown_verdict_is_refused(self):
        with pytest.raises(ValueError, match="not a survivor verdict"):
            survivor_history([(SURVIVED,), ("survived",)], lives=1)

    def test_it_agrees_with_an_undecided_pool_member_by_member(self):
        rounds = [{1: (SURVIVED,), 2: (SURVIVED,), 3: (ELIMINATED,)},
                  {1: (PENDING,), 2: (SURVIVED,), 3: (SURVIVED,)},
                  {1: (SURVIVED,), 2: (ELIMINATED,), 3: (SURVIVED,)}]
        pool = survivor_pool([1, 2, 3], rounds, lives=1)
        assert pool.decided_in is None
        for m, standing in pool.standings.items():
            h = survivor_history([r[m] for r in rounds], lives=1)
            assert (h.alive, h.wins, h.eliminated_in) == (
                standing.alive, standing.wins, standing.eliminated_in)


class TestLivesAndSeveralPicksARound:
    def test_two_lives_survive_one_loss_and_end_at_the_second(self):
        h = survivor_history([(ELIMINATED,), (SURVIVED,), (ELIMINATED,), (SURVIVED,)], lives=2)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (False, 1, 2, 2)

    def test_a_member_with_a_life_left_is_alive(self):
        h = survivor_history([(ELIMINATED,), (SURVIVED,)], lives=2)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (True, 1, 1, None)

    def test_two_picks_a_round_each_cost_a_life_and_wins_in_the_last_round_count(self):
        h = survivor_history([(SURVIVED,), (SURVIVED, ELIMINATED)], lives=1)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (False, 2, 1, 1)

    def test_two_losses_in_one_round_can_use_two_lives_at_once(self):
        h = survivor_history([(ELIMINATED, ELIMINATED), (SURVIVED, SURVIVED)], lives=2)
        assert (h.alive, h.wins, h.losses, h.eliminated_in) == (False, 0, 2, 0)

    def test_a_pending_slot_keeps_the_round_open(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED, PENDING), 2: (ELIMINATED, SURVIVED)}], lives=1)
        assert pool.decided_in is None

    def test_a_pending_slot_of_a_member_who_went_out_this_round_still_holds_it_open(self):
        # Its wins are part of the score, and the pending one might be a win.
        pool = survivor_pool([1, 2], [{1: (SURVIVED, SURVIVED), 2: (ELIMINATED, PENDING)}], lives=1)
        assert pool.decided_in is None

    def test_a_pending_slot_of_a_member_already_out_is_ignored(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED,), 2: (ELIMINATED,)},
                                      {1: (SURVIVED,), 2: (PENDING,)}], lives=1)
        assert pool.decided_in == 0

    def test_fewer_lives_used_ranks_higher_among_survivors(self):
        pool = survivor_pool([1, 2], [{1: (SURVIVED,), 2: (ELIMINATED,)},
                                      {1: (SURVIVED,), 2: (SURVIVED,)}], lives=2)
        assert pool.standings[1].wins == 2 and pool.standings[2].wins == 1
        assert (pool.standings[1].losses, pool.standings[2].losses) == (0, 1)
        assert pool.decided_in == 1  # every round complete

    def test_the_order_of_verdicts_inside_a_round_does_not_matter(self):
        one = survivor_pool([1], [{1: (ELIMINATED, SURVIVED)}], lives=1).standings[1]
        other = survivor_pool([1], [{1: (SURVIVED, ELIMINATED)}], lives=1).standings[1]
        assert one == other
        assert (one.alive, one.wins, one.losses, one.eliminated_in) == (False, 1, 1, 0)

    def test_the_pool_reads_lives_per_member(self):
        pool = survivor_pool([1, 2], [{1: (ELIMINATED,), 2: (ELIMINATED,)},
                                      {1: (SURVIVED,), 2: (ELIMINATED,)}], lives=2)
        one, two = pool.standings[1], pool.standings[2]
        assert (one.alive, one.eliminated_in) == (True, None)
        assert (two.alive, two.eliminated_in, two.losses) == (False, 1, 2)

    def test_lives_below_one_is_refused(self):
        with pytest.raises(ValueError, match="lives"):
            survivor_history([], lives=0)
        with pytest.raises(ValueError, match="lives"):
            survivor_pool([1], [], lives=0)

    def test_lives_must_be_given(self):
        with pytest.raises(TypeError):
            survivor_history([])

    def test_a_round_needs_a_verdict_for_every_slot(self):
        with pytest.raises(ValueError, match="no verdicts"):
            survivor_history([()], lives=1)

    def test_a_bare_verdict_is_not_a_round(self):
        with pytest.raises(ValueError, match="verdicts"):
            survivor_history([SURVIVED], lives=1)


class TestTheGuaranteeHolds:
    """
    A decided pool is paid as one pot, the contest's whole budget, with the
    rounds survived as each member's score. Every live strategy must pay
    exactly that pot, including a field that all went out together.
    """

    PARAMS = {
        "rank": {"points_table": [25, 18, 15], "tail_value": 0},
        "share": {},
        "equal": {},
    }

    def _pay(self, pool, slug):
        strategy = normalization_registry.get(slug)
        scores = [RoundScore(membership_id=m, raw_points=s.wins, wins=s.wins)
                  for m, s in pool.standings.items()]
        params = self.PARAMS[slug]
        return award_round(scores, strategy.weigh_round(scores, params), Decimal("1000"), params,
                           is_baseline=strategy.is_baseline)

    @pytest.mark.parametrize("slug", ["rank", "share", "equal"])
    def test_a_decided_pool_pays_exactly_its_pot(self, slug):
        pool = survivor_pool([1, 2, 3, 4], [
            {1: (SURVIVED,), 2: (SURVIVED,), 3: (SURVIVED,), 4: (ELIMINATED,)},
            {1: (SURVIVED,), 2: (SURVIVED,), 3: (ELIMINATED,), 4: (ELIMINATED,)},
            {1: (SURVIVED,), 2: (ELIMINATED,), 3: (ELIMINATED,), 4: (ELIMINATED,)},
        ], lives=1)
        assert pool.decided_in == 2
        assert sum(a.points_awarded for a in self._pay(pool, slug)) == Decimal("1000")

    @pytest.mark.parametrize("slug", ["rank", "share", "equal"])
    def test_a_field_that_all_went_out_in_round_one_still_pays_its_pot(self, slug):
        pool = survivor_pool([1, 2, 3], [{1: (ELIMINATED,), 2: (ELIMINATED,), 3: (ELIMINATED,)}], lives=1)
        assert pool.decided_in == 0
        paid = self._pay(pool, slug)
        assert sum(a.points_awarded for a in paid) == Decimal("1000")
        # Nobody survived a round, so nobody is ahead: an even split.
        assert len({a.points_awarded for a in paid}) <= 2  # 1000/3 leaves one unit over
