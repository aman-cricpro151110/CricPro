"""Adding, editing and deleting innings, and the form chart on the profile."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Player, PlayerInnings, User
from app.services import innings_service as svc


def _data(**overrides):
    data = {
        "played_on": (date.today() - timedelta(days=5)).isoformat(),
        "format_key": "t20",
        "opponent": "Titans",
        "runs": "45",
        "balls": "30",
        "fours": "4",
        "sixes": "2",
    }
    data.update(overrides)
    return data


def _add_player(app, email, name="Arjun Mehta"):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name)
        db.session.add(player)
        db.session.commit()
        return player.id


def _rows(app):
    with app.app_context():
        items = db.session.scalars(db.select(PlayerInnings).order_by(PlayerInnings.id)).all()
        return [(i.runs, i.balls, i.not_out, i.player_id) for i in items]


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


def test_innings_pages_require_login(client):
    for url in ("/players/1/innings/new", "/players/1/innings/1/edit"):
        response = client.get(url)
        assert response.status_code == 302
        assert "/auth/login" in response.headers["Location"]


def test_add_innings_saves_and_returns_to_the_profile(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    assert client.get(f"/players/{player_id}/innings/new").status_code == 200
    response = client.post(f"/players/{player_id}/innings/new", data=_data(not_out="on"))
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/players/{player_id}#innings")
    assert _rows(app) == [(45, 30, True, player_id)]


def test_add_and_enter_another_returns_to_the_form(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    response = client.post(f"/players/{player_id}/innings/new", data=_data(again="1"))
    assert response.headers["Location"].endswith(f"/players/{player_id}/innings/new")


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"played_on": ""}, b"Enter the match date"),
        ({"played_on": "nonsense"}, b"valid date"),
        ({"played_on": (date.today() + timedelta(days=1)).isoformat()}, b"in the future"),
        ({"format_key": "hundred"}, b"Choose a format"),
        ({"runs": ""}, b"Enter the runs"),
        ({"runs": "-5"}, b"0 to 999"),
        ({"runs": "1000"}, b"0 to 999"),
        ({"balls": ""}, b"Enter the balls faced"),
        ({"balls": "0"}, b"Enter the balls faced"),
        ({"fours": "20"}, b"Boundary runs"),
        ({"runs": "40", "balls": "5", "fours": "6", "sixes": "2"}, b"more than the balls"),
        ({"opponent": "x" * 81}, b"under 80"),
    ],
)
def test_bad_input_is_refused(app, client, sign_in, overrides, fragment):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    response = client.post(f"/players/{player_id}/innings/new", data=_data(**overrides))
    assert response.status_code == 400
    assert fragment in response.data
    assert _rows(app) == []


def test_a_duck_with_no_balls_is_allowed(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    data = _data(runs="0", balls="0", fours="", sixes="")
    assert client.post(f"/players/{player_id}/innings/new", data=data).status_code == 302


def test_the_form_keeps_what_was_typed_after_an_error(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    response = client.post(
        f"/players/{player_id}/innings/new", data=_data(runs="", opponent="Keep Me XI")
    )
    assert b"Keep Me XI" in response.data


def test_edit_updates_the_innings(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    client.post(f"/players/{player_id}/innings/new", data=_data())
    with app.app_context():
        innings_id = db.session.scalar(db.select(PlayerInnings.id))
    url = f"/players/{player_id}/innings/{innings_id}/edit"
    assert client.get(url).status_code == 200
    assert client.post(url, data=_data(runs="80", balls="50", not_out="on")).status_code == 302
    assert _rows(app) == [(80, 50, True, player_id)]


def test_edit_with_errors_changes_nothing(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    client.post(f"/players/{player_id}/innings/new", data=_data())
    with app.app_context():
        innings_id = db.session.scalar(db.select(PlayerInnings.id))
    response = client.post(
        f"/players/{player_id}/innings/{innings_id}/edit", data=_data(runs="")
    )
    assert response.status_code == 400
    assert _rows(app)[0][0] == 45


def test_delete_removes_the_innings(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    client.post(f"/players/{player_id}/innings/new", data=_data())
    with app.app_context():
        innings_id = db.session.scalar(db.select(PlayerInnings.id))
    response = client.post(f"/players/{player_id}/innings/{innings_id}/delete")
    assert response.status_code == 302
    assert _rows(app) == []


def test_profile_shows_the_log_and_the_form_chart(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    client.post(f"/players/{player_id}/innings/new", data=_data())
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert "Recent innings" in html
    assert "Titans" in html
    assert 'class="fm-bar' in html
    assert 'style="' not in html
    assert "<script>" not in html


def test_profile_without_innings_shows_a_hint(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert "No innings logged yet" in html
    assert "Add innings to see your form" in html


def test_other_accounts_cannot_touch_my_innings(app, two_accounts):
    alice, bob = two_accounts
    player_id = _add_player(app, "alice@example.com")
    alice.post(f"/players/{player_id}/innings/new", data=_data())
    with app.app_context():
        innings_id = db.session.scalar(db.select(PlayerInnings.id))

    base = f"/players/{player_id}"
    assert bob.get(f"{base}/innings/new").status_code == 404
    assert bob.post(f"{base}/innings/new", data=_data()).status_code == 404
    assert bob.get(f"{base}/innings/{innings_id}/edit").status_code == 404
    assert bob.post(f"{base}/innings/{innings_id}/delete").status_code == 404
    assert len(_rows(app)) == 1


def test_an_innings_cannot_be_reached_through_a_different_players_url(app, client, sign_in):
    sign_in(client)
    first = _add_player(app, "alice@example.com", "First Player")
    second = _add_player(app, "alice@example.com", "Second Player")
    client.post(f"/players/{first}/innings/new", data=_data())
    with app.app_context():
        innings_id = db.session.scalar(db.select(PlayerInnings.id))
    assert client.get(f"/players/{second}/innings/{innings_id}/edit").status_code == 404
    assert client.post(f"/players/{second}/innings/{innings_id}/delete").status_code == 404
    assert len(_rows(app)) == 1


def test_the_per_player_limit(app, client, sign_in, monkeypatch):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    monkeypatch.setattr(svc, "MAX_PER_PLAYER", 2)
    for _ in range(3):
        client.post(f"/players/{player_id}/innings/new", data=_data())
    assert len(_rows(app)) == 2


def test_deleting_a_player_deletes_their_innings(app, client, sign_in):
    sign_in(client)
    player_id = _add_player(app, "alice@example.com")
    client.post(f"/players/{player_id}/innings/new", data=_data())
    client.post(f"/players/{player_id}/delete")
    assert _rows(app) == []