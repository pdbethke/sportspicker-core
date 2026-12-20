"""
A knockout bracket: the tree, the picks a member hangs on it, and results.

The failure defended against is a bracket that scores what could never have
happened: a pick of a team that was not in the game, a result for a side that
never got there, a later result left standing after the one it depended on
was corrected. Each of those looks like any other point on the table.
"""
import pytest

from sportspicker_core import (
    Pool, Slot, bracket_error, bracket_pick_errors, bracket_points, doubling_points,
    pick_state, slot_teams, stale_winners, top_against_bottom, winner_error,
)
from sportspicker_core.brackets import OPEN, OUT, RIGHT, WRONG

T = Slot.seeded
W = Slot.winner_of


def four():
    """1 v 2 and 3 v 4, then a final between the winners."""
    return [
        Slot(10, 0, T(1), T(2)),
        Slot(11, 0, T(3), T(4)),
        Slot(20, 1, W(10), W(11)),
    ]


def with_a_bye():
    """Team 5 waits in the final for the winner of 1 v 2."""
    return [Slot(10, 0, T(1), T(2)), Slot(20, 1, T(5), W(10))]


class TestATreeIsWhole:
    def test_a_plain_tree_is(self):
        assert bracket_error(four()) is None

    def test_a_bye_is_a_team_seeded_into_a_later_round(self):
        assert bracket_error(with_a_bye()) is None

    def test_no_slots_is_not_a_bracket(self):
        assert "no games" in bracket_error([])

    def test_a_slot_id_is_used_once(self):
        slots = four() + [Slot(10, 0, T(7), T(8))]
        assert "twice" in bracket_error(slots)

    def test_a_side_is_a_team_or_an_earlier_game_never_both_or_neither(self):
        with pytest.raises(ValueError):
            Slot(1, 0, Slot.Side(team=1, feeder=2), T(3))
        with pytest.raises(ValueError):
            Slot(1, 0, Slot.Side(team=None, feeder=None), T(3))

    def test_a_feeder_must_exist(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(20, 1, W(10), W(99))]
        assert "99" in bracket_error(slots)

    def test_a_feeder_is_from_an_earlier_round(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(11, 0, T(3), W(10))]
        assert "earlier round" in bracket_error(slots)

    def test_a_game_feeds_one_later_game(self):
        slots = four() + [Slot(21, 1, W(10), T(9))]
        assert "feeds" in bracket_error(slots)

    def test_a_game_cannot_be_both_sides_of_the_next(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(20, 1, W(10), W(10))]
        assert "feeds" in bracket_error(slots)

    def test_there_is_one_final(self):
        # Two games that lead nowhere: two champions.
        slots = [Slot(10, 0, T(1), T(2)), Slot(11, 0, T(3), T(4))]
        assert "one final" in bracket_error(slots)

    def test_the_final_is_alone_in_the_last_round(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(20, 1, W(10), T(3)), Slot(21, 1, T(4), T(5)),
                 Slot(30, 2, W(20), W(21)), Slot(31, 2, T(6), T(7))]
        assert bracket_error(slots) is not None

    def test_a_team_is_seeded_once(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(11, 0, T(1), T(4)), Slot(20, 1, W(10), W(11))]
        assert "team 1" in bracket_error(slots)

    def test_a_team_does_not_play_itself(self):
        slots = [Slot(10, 0, T(1), T(1))]
        assert "team 1" in bracket_error(slots)

    def test_rounds_count_from_zero_with_none_skipped(self):
        slots = [Slot(10, 0, T(1), T(2)), Slot(20, 2, W(10), T(3))]
        assert "round" in bracket_error(slots)

    def test_a_negative_round_is_refused(self):
        with pytest.raises(ValueError):
            Slot(10, -1, T(1), T(2))

    @pytest.mark.parametrize("bad", [True, 1.0, "1", None])
    def test_ids_are_whole_numbers(self, bad):
        with pytest.raises(TypeError):
            Slot(bad, 0, T(1), T(2))
        with pytest.raises(TypeError):
            Slot(1, bad, T(1), T(2))
        with pytest.raises(TypeError):
            T(bad)
        with pytest.raises(TypeError):
            W(bad)


class TestTheTeamsInASlot:
    def test_seeded_teams_are_there_from_the_start(self):
        assert slot_teams(four(), {})[10] == (1, 2)

    def test_a_later_slot_waits_for_its_feeders(self):
        assert slot_teams(four(), {})[20] == (None, None)
        assert slot_teams(four(), {10: 2})[20] == (2, None)
        assert slot_teams(four(), {10: 2, 11: 3})[20] == (2, 3)

    def test_a_bye_is_known_at_once(self):
        assert slot_teams(with_a_bye(), {})[20] == (5, None)


class TestRecordingAWinner:
    def test_one_of_the_two_teams_is_accepted(self):
        assert winner_error(four(), {}, 10, 1) is None
        assert winner_error(four(), {10: 1, 11: 4}, 20, 4) is None

    def test_a_team_that_is_not_in_the_game_is_refused(self):
        assert winner_error(four(), {}, 10, 3) is not None

    def test_a_game_whose_teams_are_not_both_known_cannot_be_decided(self):
        assert "not known" in winner_error(four(), {10: 1}, 20, 1)

    def test_an_unknown_slot_is_refused(self):
        assert winner_error(four(), {}, 99, 1) is not None


class TestACorrectionMakesLaterResultsStale:
    def test_nothing_is_stale_when_results_follow(self):
        assert stale_winners(four(), {10: 1, 11: 4, 20: 4}) == set()

    def test_a_champion_who_no_longer_got_there_is(self):
        # 1 had won game 10 and the final; game 10 is corrected to 2.
        assert stale_winners(four(), {10: 2, 11: 4, 20: 1}) == {20}

    def test_a_champion_from_the_other_side_still_stands(self):
        assert stale_winners(four(), {10: 2, 11: 4, 20: 4}) == set()

    def test_a_withdrawn_result_takes_what_followed_with_it(self):
        assert stale_winners(four(), {11: 4, 20: 1}) == {20}

    def test_a_result_for_a_game_still_waiting_on_a_side_is(self):
        # 4 is in the final, but nobody has got there to play them yet.
        assert stale_winners(four(), {11: 4, 20: 4}) == {20}

    def test_it_runs_all_the_way_up(self):
        slots = four() + [Slot(12, 0, T(5), T(6)), Slot(13, 0, T(7), T(8)), Slot(21, 1, W(12), W(13))]
        slots[2] = Slot(20, 1, W(10), W(11))
        slots.append(Slot(30, 2, W(20), W(21)))
        winners = {10: 2, 11: 4, 20: 1, 12: 5, 13: 7, 21: 5, 30: 1}
        assert stale_winners(slots, winners) == {20, 30}

    def test_a_winner_outside_its_own_game_is_stale_too(self):
        assert stale_winners(four(), {10: 3}) == {10}


class TestAMembersPicksHangTogether:
    def test_a_whole_consistent_bracket_has_no_errors(self):
        assert bracket_pick_errors(four(), {10: 1, 11: 4, 20: 4}) == {}

    def test_part_of_a_bracket_is_allowed(self):
        assert bracket_pick_errors(four(), {10: 1}) == {}

    def test_a_pick_must_be_a_team_in_that_game(self):
        assert 10 in bracket_pick_errors(four(), {10: 3})

    def test_a_later_pick_must_be_a_team_the_member_sent_there(self):
        # They picked 1 and 4 to reach the final, then named 2 champion.
        assert set(bracket_pick_errors(four(), {10: 1, 11: 4, 20: 2})) == {20}

    def test_a_later_pick_with_no_earlier_pick_under_it_is_refused(self):
        assert set(bracket_pick_errors(four(), {20: 1})) == {20}

    def test_a_team_with_a_bye_can_be_picked_without_one(self):
        assert bracket_pick_errors(with_a_bye(), {20: 5}) == {}

    def test_an_unknown_slot_is_an_error_on_that_slot(self):
        assert set(bracket_pick_errors(four(), {99: 1})) == {99}

    def test_picks_are_judged_on_the_members_own_tree_not_on_results(self):
        # 2 really won game 10; the member's bracket still has 1 going on.
        assert bracket_pick_errors(four(), {10: 1, 11: 4, 20: 1}) == {}


class TestWhatAPickEarns:
    def test_nothing_is_known_until_the_slot_is_decided(self):
        assert bracket_points(4, picked=1, winner=None) is None

    def test_a_right_pick_earns_its_rounds_points(self):
        assert bracket_points(4, picked=1, winner=1) == 4

    def test_a_wrong_pick_earns_nothing(self):
        assert bracket_points(4, picked=1, winner=2) == 0

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "2", None])
    def test_a_rounds_points_are_a_whole_number_above_zero(self, bad):
        with pytest.raises((TypeError, ValueError)):
            bracket_points(bad, picked=1, winner=1)


class TestDoubling:
    def test_each_round_is_worth_twice_the_last(self):
        assert doubling_points(4, first=1) == [1, 2, 4, 8]
        assert doubling_points(3, first=10) == [10, 20, 40]

    @pytest.mark.parametrize("rounds,first", [(0, 1), (3, 0), (-1, 1), (2, True)])
    def test_it_refuses_what_is_not_a_bracket(self, rounds, first):
        with pytest.raises((TypeError, ValueError)):
            doubling_points(rounds, first=first)


class TestHowAPickStands:
    def test_an_undecided_pick_whose_team_is_still_in_is_open(self):
        assert pick_state(four(), {10: 1}, 20, 1) == "open"
        assert pick_state(four(), {}, 10, 1) == "open"

    def test_a_decided_pick_is_right_or_wrong(self):
        assert pick_state(four(), {10: 1}, 10, 1) == "right"
        assert pick_state(four(), {10: 2}, 10, 1) == "wrong"

    def test_a_later_pick_is_out_once_its_team_has_lost(self):
        # They had 1 as champion; 1 lost in the first round.
        assert pick_state(four(), {10: 2}, 20, 1) == "out"

    def test_a_team_on_the_other_side_of_the_tree_is_still_open(self):
        assert pick_state(four(), {10: 2}, 20, 4) == "open"

    def test_a_team_with_a_bye_is_open_until_its_game(self):
        assert pick_state(with_a_bye(), {10: 1}, 20, 5) == "open"


# --- Re-seeding: a pool fills one round's slots from its entrants by seed -------------------

P = Slot.from_pool


def conference():
    """
    One NFL conference. Team n is seed n. Wild card: 2 v 7, 3 v 6, 4 v 5; seed 1
    waits. The divisional round re-seeds: the best seed left meets the worst, the
    other two meet. Then the conference final between the divisional winners.
    """
    seeds = {n: n for n in range(1, 8)}
    return [
        Slot(10, 0, T(2), T(7)),
        Slot(11, 0, T(3), T(6)),
        Slot(12, 0, T(4), T(5)),
        Pool(1, 1, (T(1), W(10), W(11), W(12)), seeds),
        Slot(20, 1, P(1, 0), P(1, 3)),
        Slot(21, 1, P(1, 1), P(1, 2)),
        Slot(30, 2, W(20), W(21)),
    ]


class TestARe_seededTreeIsWhole:
    def test_a_conference_is(self):
        assert bracket_error(conference()) is None

    def test_top_against_bottom_pairs_the_places(self):
        assert top_against_bottom(4) == [(0, 3), (1, 2)]
        assert top_against_bottom(8) == [(0, 7), (1, 6), (2, 5), (3, 4)]

    def test_top_against_bottom_needs_an_even_number_of_two_or_more(self):
        for n in (0, 1, 3):
            with pytest.raises(ValueError):
                top_against_bottom(n)

    def test_a_pool_entrant_is_a_seeded_team_or_an_earlier_winner(self):
        with pytest.raises(TypeError):
            Pool(1, 1, (T(1), P(2, 0)), {1: 1})

    def test_a_pool_has_entrants(self):
        with pytest.raises(ValueError):
            Pool(1, 1, (), {})

    def test_a_place_counts_from_zero(self):
        with pytest.raises(ValueError):
            P(1, -1)

    def test_a_side_names_a_pool_that_is_in_the_bracket(self):
        tree = [s for s in conference() if not isinstance(s, Pool)]
        assert "pool 1" in bracket_error(tree)

    def test_every_place_is_filled_once(self):
        tree = conference()
        tree[5] = Slot(21, 1, P(1, 1), P(1, 1))
        assert "place 1" in bracket_error(tree)

    def test_a_place_past_the_entrants_is_refused(self):
        tree = conference()
        tree[5] = Slot(21, 1, P(1, 1), P(1, 4))
        assert "place 4" in bracket_error(tree)

    def test_a_pool_fills_slots_of_its_own_round(self):
        tree = conference()
        tree[3] = Pool(1, 2, (T(1), W(10), W(11), W(12)), {n: n for n in range(1, 8)})
        assert "round" in bracket_error(tree)

    def test_an_entrant_comes_from_an_earlier_round(self):
        tree = conference()
        tree[3] = Pool(1, 1, (T(1), W(10), W(11), W(20)), {n: n for n in range(1, 8)})
        assert "earlier round" in bracket_error(tree)

    def test_a_winner_goes_on_once_whether_to_a_game_or_a_pool(self):
        tree = conference() + [Slot(31, 2, W(10), T(9))]
        assert "feeds two" in bracket_error(tree)

    def test_a_team_seeded_in_a_pool_counts_as_seeded(self):
        tree = conference()
        tree[3] = Pool(1, 1, (T(2), W(10), W(11), W(12)), {n: n for n in range(1, 8)})
        assert "seeded twice" in bracket_error(tree)

    def test_every_team_that_can_reach_a_pool_has_a_seed(self):
        tree = conference()
        tree[3] = Pool(1, 1, (T(1), W(10), W(11), W(12)), {n: n for n in range(1, 7)})
        assert "team 7" in bracket_error(tree)

    def test_seeds_in_a_pool_are_distinct(self):
        tree = conference()
        seeds = {n: n for n in range(1, 8)} | {7: 6}
        tree[3] = Pool(1, 1, (T(1), W(10), W(11), W(12)), seeds)
        assert "seed 6" in bracket_error(tree)

    def test_every_place_is_in_a_game(self):
        # Slot 21 takes a team seeded there in place of the pool's middle two.
        tree = conference()
        tree[5] = Slot(21, 1, T(8), T(9))
        assert "place 1 of pool 1 is in no game" in bracket_error(tree)

    def test_a_bracket_holds_only_slots_and_pools(self):
        with pytest.raises(TypeError):
            bracket_error(four() + ["a final"])

    def test_a_pool_id_is_used_once(self):
        tree = conference() + [Pool(1, 1, (T(8), T(9)), {8: 1, 9: 2})]
        assert "pool 1" in bracket_error(tree)


class TestRe_seedingFromResults:
    def test_the_top_seed_is_in_its_game_before_any_wild_card_result(self):
        # No wild-card winner can out-seed seed 1, so place 0 is settled from the start.
        teams = slot_teams(conference(), {})
        assert teams[20] == (1, None) and teams[21] == (None, None)

    def test_a_place_a_later_result_could_still_take_waits_for_it(self):
        # 7 and 3 won; 4 or 5 is still to come and could rank above 7.
        teams = slot_teams(conference(), {10: 7, 11: 3})
        assert teams[20] == (1, None) and teams[21] == (3, None)

    def test_a_place_is_settled_once_the_known_teams_outrank_any_that_can_arrive(self):
        # Seeds 2 and 3 won; 4 v 5 is open, and neither can out-seed 2 or 3: places 1 and 2 are settled.
        seeds = {n: n for n in range(1, 8)}
        tree = [Slot(10, 0, T(2), T(7)), Slot(11, 0, T(3), T(6)), Slot(12, 0, T(4), T(5)),
                Pool(1, 1, (T(1), W(10), W(11), W(12)), seeds),
                Slot(20, 1, P(1, 1), P(1, 2)), Slot(21, 1, P(1, 0), P(1, 3)), Slot(30, 2, W(20), W(21))]
        assert slot_teams(tree, {10: 2, 11: 3})[20] == (2, 3)
        assert slot_teams(tree, {10: 7, 11: 3})[20] == (3, None)

    def test_the_top_seed_meets_the_lowest_seed_left(self):
        teams = slot_teams(conference(), {10: 7, 11: 3, 12: 4})
        assert teams[20] == (1, 7)
        assert teams[21] == (3, 4)

    def test_when_the_favourites_win_the_top_seed_meets_the_fourth(self):
        teams = slot_teams(conference(), {10: 2, 11: 3, 12: 4})
        assert teams[20] == (1, 4) and teams[21] == (2, 3)

    def test_a_winner_is_one_of_the_re_seeded_pair(self):
        winners = {10: 7, 11: 3, 12: 4}
        assert winner_error(conference(), winners, 20, 7) is None
        assert "not in slot 20" in winner_error(conference(), winners, 20, 3)

    def test_a_corrected_wild_card_result_makes_the_re_seeded_results_stale(self):
        # 7 beat 2, then the top seed beat 7. The wild card is corrected: 2 won.
        # The top seed now met 4, so the divisional result no longer follows.
        assert stale_winners(conference(), {10: 2, 11: 3, 12: 4, 20: 1}) == set()
        assert stale_winners(conference(), {10: 2, 11: 3, 12: 4, 21: 7}) == {21}

    def test_a_correction_that_reorders_the_pool_reaches_the_other_game_too(self):
        # 7, 3 and 4 won: the top seed met 7, and 4 beat 3. Corrected, 2 beat 7:
        # now the top seed meets 4 and 2 meets 3, so 4's divisional win is stale.
        winners = {10: 7, 11: 3, 12: 4, 20: 1, 21: 4}
        corrected = winners | {10: 2}
        assert stale_winners(conference(), corrected) == {21}


class TestRe_seedingFromAMembersOwnPicks:
    def test_picks_follow_the_members_own_wild_card_winners(self):
        picks = {10: 7, 11: 6, 12: 5, 20: 1, 21: 5}
        # Their winners are 7, 6 and 5: the top seed meets 7, and 5 meets 6.
        assert bracket_pick_errors(conference(), picks) == {}

    def test_a_pick_from_a_pairing_their_picks_do_not_make_is_refused(self):
        picks = {10: 7, 11: 6, 12: 5, 20: 1, 21: 7}
        assert 21 in bracket_pick_errors(conference(), picks)

    def test_the_top_seed_can_be_picked_through_before_the_wild_card_picks(self):
        assert bracket_pick_errors(conference(), {20: 1}) == {}

    def test_a_re_seeded_pick_needs_the_picks_that_decide_its_place(self):
        picks = {10: 7, 11: 6, 21: 6}
        assert 21 in bracket_pick_errors(conference(), picks)

    def test_a_pick_is_out_once_re_seeding_sends_its_team_to_the_other_game(self):
        # 2, 3 and 4 won: slot 21 is 2 v 3, so a pick of 4 there cannot come right, though 4 is alive.
        assert pick_state(conference(), {10: 2, 11: 3, 12: 4}, 21, 4) == OUT

    def test_a_pick_stands_out_once_its_team_has_lost(self):
        assert pick_state(conference(), {10: 2, 11: 3, 12: 4}, 30, 7) == OUT

    def test_a_pick_is_open_while_its_team_is_alive(self):
        assert pick_state(conference(), {10: 7}, 30, 7) == OPEN

    def test_a_re_seeded_pick_is_right_or_wrong_on_the_real_pairing(self):
        winners = {10: 7, 11: 3, 12: 4, 20: 1}
        assert pick_state(conference(), winners, 20, 1) == RIGHT
        assert pick_state(conference(), winners, 20, 7) == WRONG


def test_a_fixed_tree_needs_no_pool():
    assert bracket_error(four()) is None
