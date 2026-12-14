"""Downloading a player's stats tables."""
import json

import pytest

from app.extensions import db
from app.models import Player, User


def _add(app, email, name="Arjun Mehta"):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name)
        db.session.add(player)
        db.session.commit()
        return player.id


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


def test_download_requires_login(client):
    response = client.get("/players/1/stats/download")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_each_table_downloads_as_csv(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    for table in ("batting", "bowling", "fielding"):
        response = client.get(f"/players/{player_id}/stats/download?table={table}")
        assert response.status_code == 200
        assert response.mimetype == "text/csv"
        assert f"{table}-stats.csv" in response.headers["Content-Disposition"]


def test_json_and_all_tables(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    response = client.get(f"/players/{player_id}/stats/download?format=json")
    data = json.loads(response.data)
    assert len(data["tables"]) == 3


def test_unknown_table_is_a_404(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    assert client.get(f"/players/{player_id}/stats/download?table=hacks").status_code == 404


def test_other_accounts_cannot_download(app, two_accounts):
    alice, _bob = two_accounts
    bobs_player = _add(app, "bob@example.com", "Bob's Player")
    assert alice.get(f"/players/{bobs_player}/stats/download").status_code == 404


def test_profile_shows_the_download_buttons(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert html.count("/stats/download?") >= 9  # CSV, JSON and all-tables, in 3 panels