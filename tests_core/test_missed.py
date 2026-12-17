"""
What a member who did not pick gets: the side an auto-pick takes, the stakes
auto-picks use in a confidence round, and what a replaced round is worth.

The failure defended against is the quiet one: a pick or a score that looks
like any other on the table and was made up. So a side nobody can name is
None, never a fallback, and a rule or a number that is not one raises.
"""
from decimal import Decimal

import pytest

from sportspicker_core import auto_pick_side, fill_confidence, replacement_points


class TestAutoPickSide:
    @pytest.mark.parametrize("rule", ["home", "away"])
    def test_home_and_away_are_themselves(self, rule):
        assert auto_pick_side(rule, home_line=None, seed="a") == rule

    @pytest.mark.parametrize("line,side", [("-3.5", "home"), ("-0.5", "home"), ("0.5", "away"), ("7", "away")])
    def test_the_favourite_is_the_side_giving_points(self, line, side):
        assert auto_pick_side("favourite", home_line=Decimal(line), seed="a") == side

    @pytest.mark.parametrize("line", [None, Decimal("0")])
    def test_no_favourite_is_nobody_not_the_home_side(self, line):
        assert auto_pick_side("favourite", home_line=line, seed="a") is None

    def test_random_is_the_same_side_every_time(self):
        # A rescore works the pick out again; it must not flip it.
        assert [auto_pick_side("random", home_line=None, seed=s) for s in ("1:2:3", "1:2:4", "1:2:7", "9:9:9")] == [
            auto_pick_side("random", home_line=None, seed=s) for s in ("1:2:3", "1:2:4", "1:2:7", "9:9:9")]

    def test_random_takes_both_sides_about_evenly(self):
        sides = [auto_pick_side("random", home_line=None, seed=f"1:{m}:{g}")
                 for m in range(40) for g in range(50)]
        assert 900 < sides.count("home") < 1100
        assert set(sides) == {"home", "away"}

    def test_random_does_not_change_between_releases(self):
        # Pinned: a new hash would rewrite picks already settled.
        assert "".join(auto_pick_side("random", home_line=None, seed=f"1:2:{g}")[0]
                       for g in range(12)) == "hahahahahhha"

    def test_an_unknown_rule_is_refused(self):
        with pytest.raises(ValueError, match="underdog"):
            auto_pick_side("underdog", home_line=None, seed="a")

    @pytest.mark.parametrize("line", [-3.5, "-3", True])
    def test_a_line_that_is_not_a_decimal_is_refused(self, line):
        with pytest.raises(TypeError):
            auto_pick_side("favourite", home_line=line, seed="a")

    @pytest.mark.parametrize("seed", ["", None, 7])
    def test_random_needs_a_seed(self, seed):
        with pytest.raises((TypeError, ValueError)):
            auto_pick_side("random", home_line=None, seed=seed)


class TestFillConfidence:
    def test_missed_games_take_the_lowest_unused_values(self):
        assert fill_confidence([5, 2], 5, 3) == [1, 3, 4]

    def test_fewer_missed_than_left_takes_the_lowest(self):
        assert fill_confidence([1], 5, 2) == [2, 3]

    def test_a_whole_missed_round_takes_every_value(self):
        assert fill_confidence([], 4, 4) == [1, 2, 3, 4]

    def test_nothing_missed_takes_nothing(self):
        assert fill_confidence([1, 2], 2, 0) == []

    def test_more_games_than_values_left_is_refused(self):
        with pytest.raises(ValueError, match="left"):
            fill_confidence([1, 2], 3, 2)

    @pytest.mark.parametrize("used", [[1, 1], [0], [6]])
    def test_a_slate_that_is_not_one_is_refused(self, used):
        with pytest.raises(ValueError):
            fill_confidence(used, 5, 1)

    def test_a_negative_count_is_refused(self):
        with pytest.raises(ValueError):
            fill_confidence([], 3, -1)

    @pytest.mark.parametrize("missed", [True, 1.0, "1"])
    def test_a_count_that_is_not_a_whole_number_is_refused(self, missed):
        with pytest.raises(TypeError):
            fill_confidence([], 3, missed)


class TestReplacementPoints:
    def test_the_lowest_score_of_the_round(self):
        assert replacement_points([9, 4, 7], 0) == 4

    def test_less_the_penalty(self):
        assert replacement_points([9, 4, 7], 1) == 3

    @pytest.mark.parametrize("penalty", [4, 5, 100])
    def test_never_below_zero(self, penalty):
        assert replacement_points([4], penalty) == 0

    def test_nobody_played_so_there_is_nothing_to_give(self):
        assert replacement_points([], 0) is None

    def test_a_negative_penalty_would_pay_for_missing_and_is_refused(self):
        with pytest.raises(ValueError, match="penalty"):
            replacement_points([4], -1)

    @pytest.mark.parametrize("scores,penalty", [([4.0], 0), ([True], 0), ([4], 1.5), ([4], None)])
    def test_only_whole_numbers(self, scores, penalty):
        with pytest.raises(TypeError):
            replacement_points(scores, penalty)
