"""Derived stats, checked against the career figures in the reference table."""
from app.services import stat_calculations as sc


def test_batting_average_and_strike_rate_match_the_reference_table():
    assert sc.batting_average(9230, 210, 13) == 46.85
    assert sc.strike_rate(9230, 16608) == 55.58
    assert sc.batting_average(15331, 310, 48) == 58.52


def test_batting_stats_are_undefined_without_data():
    assert sc.batting_average(100, 5, 5) is None  # never dismissed
    assert sc.batting_average(0, 0, 0) is None
    assert sc.strike_rate(10, 0) is None


def test_boundary_runs_percent():
    assert sc.boundary_runs_percent(10, 5, 100) == 70.0
    assert sc.boundary_runs_percent(1, 1, 0) is None


def test_bowling_stats_match_the_reference_table():
    assert sc.bowling_average(680, 5) == 136.0
    assert sc.bowling_strike_rate(662, 5) == 132.4
    assert sc.economy(680, 662) == 6.16
    assert sc.economy(204, 152) == 8.05


def test_bowling_stats_are_undefined_without_wickets_or_balls():
    assert sc.bowling_average(84, 0) is None
    assert sc.bowling_strike_rate(175, 0) is None
    assert sc.economy(10, 0) is None


def test_overs_text():
    assert sc.overs_text(175) == "29.1"
    assert sc.overs_text(0) == "0.0"
    assert sc.overs_text(120) == "20.0"
    assert sc.overs_text(25, balls_per_over=5) == "5.0"


def test_figures_and_highest_score_text():
    assert sc.format_figures(5, 23) == "5/23"
    assert sc.format_figures(0, 0) == "0/0"
    assert sc.format_highest(254, False) == "254"
    assert sc.format_highest(183, True) == "183*"


def test_display_helper():
    assert sc.display(None) == "-"
    assert sc.display(46.8) == "46.80"
    assert sc.display(12) == "12"
    assert sc.display("5/23") == "5/23"

def test_percentage_and_per_unit():
    assert sc.percentage(1, 3) == 33.33
    assert sc.percentage(5, 0) is None
    assert sc.per_unit(15, 10) == 1.5
    assert sc.per_unit(3, 0) is None