"""The selection bar needs the right script and stylesheet. These tests catch stale copies."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"


def test_players_script_drives_the_selection_bar():
    script = (STATIC / "js" / "players.js").read_text(encoding="utf-8")
    assert "data-selbar" in script
    assert "data-bulk-bar" not in script  # the old, broken version


def test_stylesheet_defines_the_selection_bar_and_stats_tables():
    css = (STATIC / "css" / "ui.css").read_text(encoding="utf-8")
    assert ".selbar.is-open" in css
    assert ".stats-table" in css


def test_static_urls_are_cache_busted(client):
    html = client.get("/").get_data(as_text=True)
    assert "/static/js/main.js?v=" in html