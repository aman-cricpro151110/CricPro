"""Exporting selected players, plus the new list and form markup."""
import json

import pytest

from app.extensions import db
from app.models import Player, User


def _add(app, email, name, **fields):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name, **fields)
        db.session.add(player)
        db.session.commit()
        return player.id


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


def test_export_requires_login(client):
    response = client.post("/players/export", data={"ids": ["1"]})
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_csv_export_contains_only_selected_players(app, client, sign_in):
    sign_in(client)
    first = _add(app, "alice@example.com", "Arjun Mehta", nickname="AJ")
    _add(app, "alice@example.com", "Not Selected")
    response = client.post("/players/export", data={"ids": [str(first)], "format": "csv"})
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.headers["Content-Disposition"].endswith('.csv"')
    text = response.data.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("full_name,nickname")
    assert "Arjun Mehta" in text
    assert "Not Selected" not in text


def test_json_export(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta", role="bowler")
    response = client.post("/players/export", data={"ids": [str(player_id)], "format": "json"})
    assert response.mimetype == "application/json"
    data = json.loads(response.data)
    assert data["players"][0]["full_name"] == "Arjun Mehta"
    assert data["players"][0]["role"] == "bowler"


def test_export_never_includes_another_accounts_players(app, two_accounts):
    alice, _bob = two_accounts
    mine = _add(app, "alice@example.com", "Mine")
    theirs = _add(app, "bob@example.com", "Theirs")
    response = alice.post("/players/export", data={"ids": [str(mine), str(theirs)]})
    text = response.data.decode("utf-8-sig")
    assert "Mine" in text
    assert "Theirs" not in text


def test_csv_export_neutralises_spreadsheet_formulas(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "=SUM(1+1)")
    response = client.post("/players/export", data={"ids": [str(player_id)]})
    assert "'=SUM(1+1)" in response.data.decode("utf-8-sig")


def test_export_without_a_selection_is_refused(client, sign_in):
    sign_in(client)
    response = client.post("/players/export", data={}, follow_redirects=True)
    assert b"Select at least one" in response.data


def test_list_page_has_the_action_bar_and_confirm_dialog(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Arjun Mehta")
    html = client.get("/players").get_data(as_text=True)
    assert "data-selbar" in html
    assert "data-sel-toggle" in html
    assert "Export CSV" in html
    assert 'id="confirm-dialog"' in html


def test_form_has_role_cards_and_live_preview(client, sign_in):
    sign_in(client)
    html = client.get("/players/new").get_data(as_text=True)
    assert "role-card" in html
    assert "data-pv-name" in html
    assert "Basic details" in html