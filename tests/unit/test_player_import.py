"""Reading, cleaning and validating import files. No database needed."""
import pytest

from app.services import player_import_service as imp


def _rows(text):
    records, _ignored = imp.parse_csv(text)
    return imp.validate_records(imp.merge_records(records))


def test_headers_aliases_and_semicolon_delimiter():
    rows = _rows("Name;Role;Batting\nArjun Mehta;WK;Left-hand\n")
    assert rows[0]["errors"] == []
    assert rows[0]["values"]["role"] == "wicketkeeper"
    assert rows[0]["values"]["batting_hand"] == "left"


def test_friendly_bowling_values():
    text = "name,role,bowling_arm,bowling_style\nRohan,All-rounder,Right-arm,Off-spin\n"
    values = _rows(text)[0]["values"]
    assert (values["role"], values["bowling_arm"], values["bowling_style"]) == (
        "all_rounder", "right", "off_break",
    )  # fmt: skip


def test_day_first_dates_are_understood():
    assert _rows("name,dob\nA Bee,15/06/1999\n")[0]["values"]["date_of_birth"] == "1999-06-15"
    assert _rows("name,dob\nA Bee,1999-06-15\n")[0]["values"]["date_of_birth"] == "1999-06-15"


def test_blank_role_and_hand_get_defaults():
    values = _rows("name\nA Bee\n")[0]["values"]
    assert (values["role"], values["batting_hand"]) == ("batter", "right")


def test_row_errors_are_reported_in_plain_words():
    errors = _rows("full_name,role,jersey_number\n,umpire,1000\n")[0]["errors"]
    assert any(e.startswith("Name:") for e in errors)
    assert any(e.startswith("Role:") for e in errors)
    assert any(e.startswith("Jersey number:") for e in errors)


def test_rows_for_one_player_merge_into_several_formats():
    text = (
        "full_name,date_of_birth,format,matches,bat_innings,bat_runs\n"
        "Arjun Mehta,1998-04-12,t20,10,10,300\n"
        "Arjun Mehta,1998-04-12,odi,5,5,150\n"
    )
    rows = _rows(text)
    assert len(rows) == 1
    assert set(rows[0]["stats"]) == {"t20", "odi"}
    assert rows[0]["errors"] == []


def test_the_same_player_twice_in_one_format_is_flagged():
    text = (
        "full_name,date_of_birth,format,bat_innings,bat_runs\n"
        "Arjun Mehta,1998-04-12,t20,10,300\n"
        "Arjun Mehta,1998-04-12,t20,10,300\n"
    )
    rows = _rows(text)
    assert len(rows) == 2
    assert any("Repeated" in e for e in rows[1]["errors"])


def test_stat_cross_checks_are_applied():
    errors = _rows("full_name,format,bat_innings,bat_not_outs\nA Bee,t20,2,5\n")[0]["errors"]
    assert any("more than innings" in e for e in errors)


def test_stats_without_a_format_are_an_error():
    errors = _rows("full_name,bat_runs\nA Bee,50\n")[0]["errors"]
    assert any("format" in e for e in errors)


def test_unknown_format_is_an_error():
    errors = _rows("full_name,format,bat_runs\nA Bee,hundred,50\n")[0]["errors"]
    assert any("hundred" in e for e in errors)


def test_json_with_nested_stats():
    text = (
        '{"players":[{"name":"Arjun Mehta","role":"Bowler","bowling_arm":"left",'
        '"bowling_style":"Orthodox spin","stats":{"t20":{"bowl_innings":5,'
        '"bowl_balls":60,"bowl_runs":50,"bowl_wickets":4}}}]}'
    )
    records, _ = imp.parse_json(text)
    row = imp.validate_records(imp.merge_records(records))[0]
    assert row["errors"] == []
    assert row["values"]["bowling_style"] == "orthodox"
    assert row["stats"]["t20"]["bowl_wickets"] == 4


def test_unknown_columns_are_reported_not_fatal():
    records, ignored = imp.parse_csv("full_name,favourite_colour\nA Bee,blue\n")
    assert ignored == ["favourite_colour"]
    assert len(records) == 1


def test_export_apostrophe_is_removed_on_import():
    assert _rows("full_name\n'=Bob\n")[0]["name"] == "=Bob"


def test_file_without_a_name_column_is_refused():
    with pytest.raises(imp.ImportFileError):
        imp.parse_csv("role,jersey\nbatter,7\n")


def test_bad_json_is_refused():
    with pytest.raises(imp.ImportFileError):
        imp.parse_json("{not json")
    with pytest.raises(imp.ImportFileError):
        imp.parse_json('{"people": []}')


def test_empty_csv_has_no_records():
    assert imp.parse_csv("") == ([], [])