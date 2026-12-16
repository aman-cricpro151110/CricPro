"""Recent-form chart data."""
from datetime import date

from app.services.form_chart import BASE_Y, build_form


def _row(runs, balls=None, not_out=False, day=1):
    return {
        "played_on": date(2026, 1, day),
        "runs": runs,
        "balls": runs if balls is None else balls,
        "not_out": not_out,
    }


def test_no_innings_is_an_empty_chart():
    chart = build_form([])
    assert chart.empty and chart.bars == ()


def test_bars_run_oldest_to_newest_and_the_newest_sits_at_the_right():
    chart = build_form([_row(60, day=3), _row(20, day=2), _row(10, day=1)])  # newest first
    assert [b.label for b in chart.bars] == ["10", "20", "60"]
    xs = [b.x for b in chart.bars]
    assert xs == sorted(xs)
    assert chart.bars[-1].cx > 280


def test_a_single_fifty_fills_the_chart_height():
    bar = build_form([_row(50)]).bars[0]
    assert bar.height == 100.0
    assert bar.y == BASE_Y - 100.0
    assert bar.x == 285.0


def test_scores_are_toned_and_not_outs_get_a_star():
    chart = build_form(
        [_row(0), _row(100), _row(55, not_out=True), _row(12), _row(0, not_out=True)]
    )
    tones = {b.label: b.tone for b in chart.bars}
    assert tones["100"] == "hundred"
    assert tones["55*"] == "fifty"
    assert tones["12"] == "normal"
    assert tones["0"] == "duck"
    assert tones["0*"] == "normal"


def test_a_duck_still_draws_a_sliver():
    assert build_form([_row(0)]).bars[0].height == 2.0


def test_average_ignores_not_outs_in_the_divisor():
    chart = build_form([_row(60), _row(20, not_out=True), _row(40)])
    assert chart.avg_text == "60.00"  # 120 runs over 2 dismissals
    assert dict(chart.summary)["Highest"] == "60"


def test_all_not_outs_gives_no_average_line():
    chart = build_form([_row(30, not_out=True), _row(40, not_out=True)])
    assert chart.avg_y is None
    assert chart.avg_text == "-"


def test_strike_rate_and_fifties():
    summary = dict(build_form([_row(50, balls=25), _row(10, balls=25)]).summary)
    assert summary["Strike rate"] == "120.00"
    assert summary["50+ scores"] == "1"


def test_only_the_latest_ten_are_charted():
    rows = [_row(n + 1, day=min(n + 1, 28)) for n in range(15)]
    assert len(build_form(rows).bars) == 10


def test_trend_compares_the_last_five_with_the_five_before():
    rising = [_row(60)] * 5 + [_row(20)] * 5
    falling = [_row(20)] * 5 + [_row(60)] * 5
    steady = [_row(40)] * 10
    assert build_form(rising).trend == "Rising"
    assert build_form(falling).trend == "Falling"
    assert build_form(steady).trend == "Steady"
    assert build_form([_row(40)] * 4).trend == ""