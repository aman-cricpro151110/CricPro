"""Derived cricket statistics. Pure functions: no Flask, no database.

Every function returns None when the result is undefined (for example an average
with no dismissals). Use display() to turn None into a dash for tables.
"""


def _ratio(numerator: float, denominator: float, places: int = 2) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, places)


def batting_average(runs: int, innings: int, not_outs: int) -> float | None:
    return _ratio(runs, innings - not_outs)


def strike_rate(runs: int, balls: int) -> float | None:
    return _ratio(runs * 100, balls)


def boundary_runs_percent(fours: int, sixes: int, runs: int) -> float | None:
    """Share of a batter's runs that came from boundaries."""
    return _ratio((fours * 4 + sixes * 6) * 100, runs)


def bowling_average(runs: int, wickets: int) -> float | None:
    return _ratio(runs, wickets)


def economy(runs: int, balls: int, balls_per_over: int = 6) -> float | None:
    return _ratio(runs * balls_per_over, balls)


def bowling_strike_rate(balls: int, wickets: int) -> float | None:
    return _ratio(balls, wickets)


def overs_text(balls: int, balls_per_over: int = 6) -> str:
    """175 balls -> '29.1' (29 overs and 1 ball)."""
    return f"{balls // balls_per_over}.{balls % balls_per_over}"


def format_figures(wickets: int, runs: int) -> str:
    """Bowling figures such as '5/23'."""
    return f"{wickets}/{runs}"


def format_highest(score: int, not_out: bool) -> str:
    """Highest score such as '254' or '183*'."""
    return f"{score}*" if not_out else str(score)


def display(value: float | int | str | None, dash: str = "-") -> str:
    """Table-friendly text: a dash for undefined values, two decimals for floats."""
    if value is None:
        return dash
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)

def percentage(part: int, whole: int) -> float | None:
    """`part` as a percentage of `whole` (None when `whole` is zero)."""
    return _ratio(part * 100, whole)


def per_unit(total: int, units: int) -> float | None:
    """An average such as dismissals per match."""
    return _ratio(total, units)