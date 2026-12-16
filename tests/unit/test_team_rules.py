"""Pure team rules: short names and the colour palette."""
import pytest

from app.services.team_service import COLOR_KEYS, PALETTE, suggest_short_name


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Mumbai Indians", "MI"),
        ("Falcons", "FAL"),
        ("Royal Challengers Bangalore United XI", "RCBU"),
        ("  chennai   super kings ", "CSK"),
        ("St. Xavier's", "SX"),
        ("X", "X"),
        ("???", ""),
        ("", ""),
    ],
)
def test_suggest_short_name(name, expected):
    assert suggest_short_name(name) == expected


def test_palette_keys_are_unique_and_match_the_labels():
    assert len(COLOR_KEYS) == len(set(COLOR_KEYS)) == 12
    assert [key for key, _ in PALETTE] == list(COLOR_KEYS)
    assert "green" in COLOR_KEYS