"""Jersey numbers, the stats editor and the profile tables."""
import pytest

from app.extensions import db
from app.models import Player, PlayerStatsBaseline, User
from app.models.player_stats import ALL_COUNTERS
from app.services.player_stats_service import EDIT_SECTIONS

STATS = {
    "matches": "50", "bat_innings": "40", "bat_not_outs": "5", "bat_runs": "1200",
    "bat_balls": "900", "bat_highest": "102", "bat_100s": "1", "bowl_innings": "10",
    "bowl_balls": "120", "bowl_runs": "100", "bowl_wickets": "8",
}  # fmt: skip


def _player_data(**overrides):
    data = {
        "full_name": "Arjun Mehta", "role": "batter", "batting_hand": "right",
        "bowling_arm": "none", "bowling_style": "none",
    }  # fmt: skip
    data.update(overrides)
    return data


def _add(app, email, name, **fields):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name, **fields)
        db.session.add(player)
        db.session.commit()
        return player.id


def _stat_rows(app):
    with app.app_context():
        return db.session.scalars(db.select(PlayerStatsBaseline)).all()


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


# ------------------------------------------------------------------ jersey


def test_jersey_number_is_saved_and_shown_in_the_list(app, client, sign_in):
    sign_in(client)
    response = client.post("/players/new", data=_player_data(jersey_number="18"))
    assert response.status_code == 302
    with app.app_context():
        assert db.session.scalar(db.select(Player)).jersey_number == 18
    assert b'<span class="jersey">18</span>' in client.get("/players").data


def test_jersey_number_is_optional(app, client, sign_in):
    sign_in(client)
    assert client.post("/players/new", data=_player_data()).status_code == 302
    with app.app_context():
        assert db.session.scalar(db.select(Player)).jersey_number is None


@pytest.mark.parametrize("bad", ["abc", "1000", "-5", "1.5", "\u00b2"])
def test_bad_jersey_numbers_are_rejected(app, client, sign_in, bad):
    sign_in(client)
    response = client.post("/players/new", data=_player_data(jersey_number=bad))
    assert response.status_code == 400
    assert b"0 to 999" in response.data


def test_search_finds_a_jersey_number(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Has Seven", jersey_number=7)
    _add(app, "alice@example.com", "Has Nine", jersey_number=9)
    data = client.get("/players?q=7").data
    assert b"Has Seven" in data
    assert b"Has Nine" not in data


def test_sort_by_jersey_puts_missing_numbers_last(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Aaa Ten", jersey_number=10)
    _add(app, "alice@example.com", "Bbb Two", jersey_number=2)
    _add(app, "alice@example.com", "Ccc None")
    data = client.get("/players?sort=jersey").data
    positions = [data.index(name) for name in (b"Bbb Two", b"Aaa Ten", b"Ccc None")]
    assert positions == sorted(positions)


# ------------------------------------------------------------- stats editor


def test_every_counter_has_exactly_one_input_field():
    fields = [name for _, group in EDIT_SECTIONS for name, _ in group]
    assert sorted(fields) == sorted(ALL_COUNTERS)


def test_stats_pages_require_login(client):
    response = client.get("/players/1/stats")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_stats_form_renders(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    response = client.get(f"/players/{player_id}/stats?format=odi")
    assert response.status_code == 200
    assert b"Scores by bracket" in response.data
    assert b'name="bowl_3w"' in response.data


def test_unknown_format_is_a_404(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    assert client.get(f"/players/{player_id}/stats?format=hundred").status_code == 404


def test_saving_stats_creates_one_row_and_updates_it_next_time(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    url = f"/players/{player_id}/stats?format=t20"
    assert client.post(url, data=STATS).status_code == 302
    assert client.post(url, data={**STATS, "bat_runs": "1300"}).status_code == 302
    rows = _stat_rows(app)
    assert len(rows) == 1
    assert (rows[0].format_key, rows[0].bat_runs, rows[0].bowl_wickets) == ("t20", 1300, 8)


def test_profile_shows_the_three_tables_with_calculated_values(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta", jersey_number=18)
    client.post(f"/players/{player_id}/stats?format=t20", data=STATS)
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert html.count('class="stats-table"') == 3
    assert "34.29" in html  # 1200 runs / 35 dismissals
    assert "12.50" in html  # 100 runs / 8 wickets
    assert "#18" in html


def test_profile_without_stats_shows_a_hint_and_still_renders_tables(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert "No career figures yet" in html
    assert html.count('class="stats-table"') == 3


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"bat_innings": "5", "bat_not_outs": "9"}, b"more than innings"),
        ({"bat_runs": "50", "bat_highest": "80"}, b"more than total runs"),
        ({"bat_runs": "abc"}, b"whole number"),
        ({"bat_runs": "-4"}, b"whole number"),
        ({"bowl_wickets": "2", "bowl_best_wkts": "5"}, b"more than total wickets"),
        ({"bowl_balls": "10", "bowl_maidens": "5"}, b"six balls"),
    ],
)
def test_stats_validation(app, client, sign_in, overrides, fragment):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    response = client.post(f"/players/{player_id}/stats?format=t20", data=overrides)
    assert response.status_code == 400
    assert fragment in response.data
    assert _stat_rows(app) == []


def test_clearing_stats_removes_only_that_format(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    client.post(f"/players/{player_id}/stats?format=t20", data=STATS)
    client.post(f"/players/{player_id}/stats?format=odi", data=STATS)
    client.post(f"/players/{player_id}/stats/clear?format=t20")
    assert [row.format_key for row in _stat_rows(app)] == ["odi"]


def test_other_accounts_cannot_see_or_change_stats(app, two_accounts):
    alice, _bob = two_accounts
    bobs_player = _add(app, "bob@example.com", "Bob's Player")
    assert alice.get(f"/players/{bobs_player}/stats").status_code == 404
    assert alice.post(f"/players/{bobs_player}/stats?format=t20", data=STATS).status_code == 404
    assert alice.post(f"/players/{bobs_player}/stats/clear?format=t20").status_code == 404
    assert _stat_rows(app) == []


def test_deleting_a_player_deletes_their_stats(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    client.post(f"/players/{player_id}/stats?format=t20", data=STATS)
    client.post(f"/players/{player_id}/delete")
    assert _stat_rows(app) == []


def test_stats_pages_use_no_inline_scripts_or_styles(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    for url in (f"/players/{player_id}", f"/players/{player_id}/stats"):
        html = client.get(url).get_data(as_text=True)
        assert "<script>" not in html
        assert 'style="' not in html