"""Chart data for the profile."""
from app.services.player_charts import BAR_MAX, build_charts

DATA = {
    "test": {"bat_runs": 9230, "bat_fours": 1027, "bat_sixes": 30, "bat_30s": 4, "bat_100s": 30},
    "odi": {"bat_runs": 4615, "bowl_wickets": 5, "bat_50s": 3, "bat_90s": 2, "bat_200s": 1},
}


def test_longest_bar_fills_the_track_and_others_scale():
    charts = build_charts(DATA)
    bars = {bar.label: bar for bar in charts.runs.bars}
    assert bars["Test"].length == BAR_MAX
    assert bars["ODI"].length == BAR_MAX / 2
    assert bars["T20"].length == 0


def test_tiny_values_still_show_a_sliver():
    charts = build_charts({"t20": {"bat_runs": 1}, "odi": {"bat_runs": 100000}})
    assert {b.label: b for b in charts.runs.bars}["T20"].length >= 4


def test_scoring_slices_add_up_to_total_runs():
    scoring = build_charts(DATA).scoring
    assert scoring.total == 9230 + 4615
    assert sum(s.value for s in scoring.slices) == scoring.total
    assert round(sum(s.share for s in scoring.slices)) == 100
    assert scoring.slices[0].offset == 0


def test_milestones_group_brackets():
    bars = {b.label: b.value for b in build_charts(DATA).milestones.bars}
    assert bars == {"30s": 4, "40s": 0, "50-99": 5, "100+": 31}


def test_empty_input_marks_every_chart_empty():
    charts = build_charts({})
    assert charts.runs.empty and charts.wickets.empty
    assert charts.milestones.empty and charts.scoring.empty