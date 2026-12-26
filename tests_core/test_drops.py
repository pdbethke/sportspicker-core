"""
Dropped rounds: a contest that forgives each member's worst rounds.

What is defended: nothing drops until more rounds have finished than are
dropped (else a season opens with everybody on nothing), and the choice
between two equal rounds is fixed, so the same results always drop the same
rounds.
"""
import pytest

from sportspicker_core import RoundTotal, dropped_rounds


def _rounds(*points_and_wins):
    return [RoundTotal(round_id=i + 1, points=p, wins=w) for i, (p, w) in enumerate(points_and_wins)]


def test_the_lowest_round_is_dropped():
    assert dropped_rounds(_rounds((5, 5), (2, 2), (7, 7)), 1) == (2,)


def test_several_are_named_in_the_order_the_rounds_were_given():
    assert dropped_rounds(_rounds((3, 3), (9, 9), (1, 1), (8, 8)), 2) == (1, 3)


def test_nothing_drops_until_more_rounds_have_finished_than_are_dropped():
    assert dropped_rounds(_rounds((3, 3)), 1) == ()
    assert dropped_rounds(_rounds((3, 3), (1, 1)), 2) == ()
    assert dropped_rounds(_rounds((3, 3), (1, 1), (2, 2)), 2) == (2, 3)


def test_no_rounds_and_no_drops_drop_nothing():
    assert dropped_rounds([], 0) == ()
    assert dropped_rounds([], 3) == ()
    assert dropped_rounds(_rounds((3, 3), (0, 0)), 0) == ()


def test_equal_points_drop_the_round_with_fewer_wins():
    assert dropped_rounds(_rounds((4, 2), (4, 1), (9, 9)), 1) == (2,)


def test_equal_in_both_drops_the_earlier_round():
    assert dropped_rounds(_rounds((9, 9), (4, 2), (4, 2)), 1) == (2,)


def test_a_missed_round_is_a_zero_and_goes_first():
    assert dropped_rounds(_rounds((1, 1), (0, 0), (6, 6)), 1) == (2,)


def test_a_round_given_twice_is_refused():
    twice = [RoundTotal(1, 3, 3), RoundTotal(1, 2, 2)]
    with pytest.raises(ValueError, match="more than once"):
        dropped_rounds(twice, 1)


@pytest.mark.parametrize("drop", [-1, True, 1.0, "1", None])
def test_a_count_that_is_not_one_is_refused(drop):
    with pytest.raises((TypeError, ValueError)):
        dropped_rounds(_rounds((1, 1), (2, 2)), drop)
