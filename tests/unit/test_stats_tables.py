"""The table builder, checked against the career figures in the reference image."""
from app.services import stats_tables as st

TEST = {
    "matches": 123, "bat_innings": 210, "bat_not_outs": 13, "bat_runs": 9230,
    "bat_balls": 16608, "bat_highest": 254, "bat_fours": 1027, "bat_sixes": 30,
}  # fmt: skip
ODI = {
    "matches": 322, "bat_innings": 310, "bat_not_outs": 48, "bat_runs": 15331,
    "bat_balls": 16176, "bat_highest": 183, "bat_highest_not_out": True,
    "bowl_innings": 50, "bowl_balls": 662, "bowl_runs": 680, "bowl_wickets": 5,
    "bowl_best_wkts": 1, "bowl_best_runs": 13, "bowl_best_match_wkts": 1,
    "bowl_best_match_runs": 13,
}  # fmt: skip
DATA = {"test": TEST, "odi": ODI}


def _tables(data=DATA):
    batting, bowling, fielding = st.build_player_tables(data)
    return batting, bowling, fielding


def _cell(table, row_label, column_label):
    index = [column.label for column in table.columns].index(column_label)
    row = next(row for row in table.rows if row.label == row_label)
    return row.cells[index]


def test_there_are_three_tables_with_a_column_per_format_plus_all():
    batting, bowling, fielding = _tables()
    assert [t.key for t in (batting, bowling, fielding)] == ["batting", "bowling", "fielding"]
    assert [c.label for c in batting.columns] == ["T20", "ODI", "Test", "Custom", "All"]
    assert batting.columns[-1].is_total is True


def test_batting_figures_match_the_reference_table():
    batting, _, _ = _tables()
    assert _cell(batting, "Average", "Test") == "46.85"
    assert _cell(batting, "Strike rate", "Test") == "55.58"
    assert _cell(batting, "Average", "ODI") == "58.52"
    assert _cell(batting, "Strike rate", "ODI") == "94.78"
    assert _cell(batting, "Highest", "Test") == "254"
    assert _cell(batting, "Highest", "ODI") == "183*"
    assert _cell(batting, "Not outs", "Test") == "13"


def test_bowling_figures_match_the_reference_table():
    _, bowling, _ = _tables()
    assert _cell(bowling, "Average", "ODI") == "136.00"
    assert _cell(bowling, "Economy", "ODI") == "6.16"
    assert _cell(bowling, "Strike rate", "ODI") == "132.40"
    assert _cell(bowling, "Overs", "ODI") == "110.2"
    assert _cell(bowling, "Best innings (BBI)", "ODI") == "1/13"


def test_undefined_values_show_a_dash_and_counts_show_zero():
    batting, bowling, _ = _tables()
    assert _cell(batting, "Average", "T20") == "-"
    assert _cell(batting, "Highest", "T20") == "-"
    assert _cell(batting, "Runs", "T20") == "0"
    assert _cell(bowling, "Best innings (BBI)", "T20") == "-"
    assert _cell(bowling, "Average", "Test") == "-"


def test_the_all_column_combines_formats():
    batting, bowling, _ = _tables()
    assert _cell(batting, "Runs", "All") == str(9230 + 15331)
    assert _cell(batting, "Matches", "All") == "445"
    assert _cell(batting, "Highest", "All") == "254"
    assert _cell(bowling, "Wickets", "All") == "5"


def test_empty_formats_are_flagged():
    batting, _, _ = _tables()
    flags = {c.label: c.has_data for c in batting.columns}
    assert flags == {"T20": False, "ODI": True, "Test": True, "Custom": False, "All": True}


def test_fifties_add_up_the_brackets_from_50_to_99():
    data = {"t20": {"bat_innings": 20, "bat_50s": 2, "bat_60s": 1, "bat_90s": 3, "bat_100s": 4}}
    batting, _, _ = _tables(data)
    assert _cell(batting, "50s", "T20") == "6"
    assert _cell(batting, "100s", "T20") == "4"
    assert _cell(batting, "90-99", "T20") == "3"


def test_group_rows_have_no_cells():
    batting, _, _ = _tables()
    groups = [row for row in batting.rows if row.is_group]
    assert groups
    assert all(row.cells == () for row in groups)


def test_fielding_totals():
    data = {
        "t20": {
            "matches": 10, "field_catches": 6, "field_keeper_catches": 4,
            "field_stumpings": 2, "field_run_outs": 3, "field_drops": 5,
        }
    }  # fmt: skip
    _, _, fielding = _tables(data)
    assert _cell(fielding, "Total catches", "T20") == "10"
    assert _cell(fielding, "Total dismissals", "T20") == "15"
    assert _cell(fielding, "Dismissals per match", "T20") == "1.50"
    assert _cell(fielding, "Catch success %", "T20") == "66.67"


def test_combine_prefers_the_higher_score_and_not_out_on_a_tie():
    total = st.combine([{"bat_highest": 100}, {"bat_highest": 100, "bat_highest_not_out": True}])
    assert total["bat_highest"] == 100
    assert total["bat_highest_not_out"] is True


def test_combine_takes_the_best_bowling_figures():
    lines = [
        {"bowl_best_wkts": 4, "bowl_best_runs": 30},
        {"bowl_best_wkts": 4, "bowl_best_runs": 25},
        {"bowl_best_wkts": 3, "bowl_best_runs": 10},
    ]
    total = st.combine(lines)
    assert (total["bowl_best_wkts"], total["bowl_best_runs"]) == (4, 25)


def test_empty_input_does_not_crash():
    tables = st.build_player_tables({})
    assert len(tables) == 3
    assert st.any_data({}) is False
    assert len(st.headline_stats({})) == 4


def test_headline_tiles():
    tiles = {t["label"]: t for t in st.headline_stats(DATA)}
    assert tiles["Runs"]["value"] == str(9230 + 15331)
    assert tiles["Wickets"]["value"] == "5"
    assert tiles["Matches"]["value"] == "445"