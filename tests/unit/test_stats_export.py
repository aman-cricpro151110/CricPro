"""CSV and JSON output for the stats tables."""
import csv
import io
import json

from app.services import stats_export, stats_tables

DATA = {
    "test": {
        "matches": 123, "bat_innings": 210, "bat_not_outs": 13, "bat_runs": 9230,
        "bat_balls": 16608, "bat_highest": 254,
    }
}  # fmt: skip


def _tables():
    return stats_tables.build_player_tables(DATA)


def _parse(text):
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


def test_single_table_csv_has_stat_and_format_columns():
    rows = _parse(stats_export.tables_to_csv([_tables()[0]]))
    assert rows[0] == ["Stat", "T20", "ODI", "Test", "Custom", "All"]
    average = next(row for row in rows if row[0] == "Average")
    assert average[3] == "46.85"


def test_group_headings_are_left_out():
    rows = _parse(stats_export.tables_to_csv([_tables()[0]]))
    assert all(row[0] != "Milestones" for row in rows)


def test_all_tables_csv_adds_a_table_column():
    rows = _parse(stats_export.tables_to_csv(_tables()))
    assert rows[0][:2] == ["Table", "Stat"]
    assert {row[0] for row in rows[1:]} == {"Batting", "Bowling", "Fielding"}


def test_json_structure():
    data = json.loads(stats_export.tables_to_json("Arjun Mehta", _tables()))
    assert data["player"] == "Arjun Mehta"
    assert [t["table"] for t in data["tables"]] == ["batting", "bowling", "fielding"]
    runs = next(r for r in data["tables"][0]["rows"] if r["stat"] == "Runs")
    assert runs["values"]["Test"] == "9230"


def test_safe_slug():
    assert stats_export.safe_slug("Arjun K. Mehta") == "arjun-k-mehta"
    assert stats_export.safe_slug("../../etc/passwd") == "etc-passwd"
    assert stats_export.safe_slug("???") == "player"