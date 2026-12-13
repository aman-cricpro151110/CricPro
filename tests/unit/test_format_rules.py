"""Format rules: one rule set per format."""
import pytest

from app.rules import FORMAT_KEYS, format_choices, get_rules
from app.rules.custom import custom_rules


def test_all_formats_are_registered():
    assert FORMAT_KEYS == ("t20", "odi", "test", "custom")
    assert [label for _, label in format_choices()] == ["T20", "ODI", "Test", "Custom"]


def test_t20_rules():
    rules = get_rules("t20")
    assert rules.overs_per_innings == 20
    assert rules.balls_per_innings == 120
    assert rules.max_overs_per_bowler == 4
    assert rules.max_balls_per_bowler == 24
    assert rules.free_hit_on_no_ball is True
    assert rules.is_limited_overs is True
    assert rules.phase_for(1).label == "Powerplay"
    assert rules.phase_for(7).label == "Middle overs"
    assert rules.phase_for(20).label == "Death overs"
    assert rules.phase_for(21) is None


def test_odi_rules():
    rules = get_rules("odi")
    assert rules.overs_per_innings == 50
    assert rules.balls_per_innings == 300
    assert rules.max_overs_per_bowler == 10
    assert rules.phase_for(10).is_powerplay is True
    assert rules.phase_for(11).is_powerplay is False


def test_test_rules():
    rules = get_rules("test")
    assert rules.overs_per_innings is None
    assert rules.balls_per_innings is None
    assert rules.max_balls_per_bowler is None
    assert rules.is_limited_overs is False
    assert rules.innings_per_side == 2
    assert rules.days == 5
    assert rules.follow_on_lead == 200
    assert rules.declaration_allowed is True
    assert rules.free_hit_on_no_ball is False
    assert rules.phase_for(1) is None


@pytest.mark.parametrize(
    ("overs", "bowler_max"),
    [(1, 1), (5, 1), (6, 2), (10, 2), (20, 4), (25, 5), (50, 10)],
)
def test_custom_bowler_limit_is_a_fifth_of_the_overs(overs, bowler_max):
    rules = get_rules("custom", overs=overs)
    assert rules.overs_per_innings == overs
    assert rules.max_overs_per_bowler == bowler_max


@pytest.mark.parametrize("overs", [1, 2, 5, 10, 20, 50, 100])
def test_custom_phases_cover_every_over_exactly_once(overs):
    rules = custom_rules(overs)
    for over in range(1, overs + 1):
        matches = [p for p in rules.phases if p.contains(over)]
        assert len(matches) == 1
    assert rules.phase_for(1).is_powerplay is True


def test_custom_powerplay_is_thirty_percent_rounded_up():
    assert custom_rules(20).phase_for(6).is_powerplay is True
    assert custom_rules(20).phase_for(7).is_powerplay is False
    assert custom_rules(10).phase_for(3).is_powerplay is True
    assert custom_rules(10).phase_for(4).is_powerplay is False


def test_custom_requires_overs():
    with pytest.raises(ValueError):
        get_rules("custom")


@pytest.mark.parametrize("bad", [0, -1, 101, 2.5, "20", True])
def test_custom_rejects_bad_overs(bad):
    with pytest.raises(ValueError):
        custom_rules(bad)


def test_unknown_format_is_rejected():
    with pytest.raises(ValueError):
        get_rules("hundred")