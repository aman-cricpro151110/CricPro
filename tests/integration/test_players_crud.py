"""Add, edit, profile, archive, delete and bulk actions, including account isolation."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import AuditLog, Player, User


def _data(**overrides):
    data = {
        "full_name": "Arjun Mehta",
        "nickname": "AJ",
        "date_of_birth": "1998-04-12",
        "role": "batter",
        "batting_hand": "right",
        "bowling_arm": "none",
        "bowling_style": "none",
        "notes": "",
    }
    data.update(overrides)
    return data


def _rows(app):
    with app.app_context():
        players = db.session.scalars(db.select(Player).order_by(Player.id)).all()
        return [(p.id, p.full_name, p.role, p.is_archived) for p in players]


def _add(app, email, name):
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


def test_pages_require_login(client):
    for url in ("/players/new", "/players/1", "/players/1/edit"):
        response = client.get(url)
        assert response.status_code == 302
        assert "/auth/login" in response.headers["Location"]


def test_add_page_renders(client, sign_in):
    sign_in(client)
    response = client.get("/players/new")
    assert response.status_code == 200
    assert b"Basic details" in response.data


def test_add_player_saves_and_opens_the_profile(app, client, sign_in):
    sign_in(client)
    response = client.post("/players/new", data=_data())
    assert response.status_code == 302
    player_id = _rows(app)[0][0]
    assert response.headers["Location"].endswith(f"/players/{player_id}")
    page = client.get(f"/players/{player_id}")
    assert b"Arjun Mehta" in page.data
    with app.app_context():
        actions = [a.action for a in db.session.scalars(db.select(AuditLog))]
        assert "player_created" in actions


def test_add_and_create_another_returns_to_the_form(app, client, sign_in):
    sign_in(client)
    response = client.post("/players/new", data=_data(again="1"))
    assert response.headers["Location"].endswith("/players/new")
    assert len(_rows(app)) == 1


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"full_name": "A"}, b"2 to 100"),
        ({"role": "umpire"}, b"Choose a role"),
        ({"date_of_birth": "not-a-date"}, b"valid date"),
        ({"date_of_birth": (date.today() + timedelta(days=1)).isoformat()}, b"realistic"),
        ({"role": "bowler"}, b"need a bowling arm"),
        ({"role": "all_rounder"}, b"need a bowling arm"),
        ({"bowling_arm": "right", "bowling_style": "none"}, b"Choose a bowling style"),
        ({"bowling_arm": "sideways"}, b"Choose a bowling arm"),
        ({"batting_hand": "both"}, b"Choose a batting hand"),
        ({"notes": "x" * 1001}, b"under 1000"),
    ],
)
def test_add_rejects_bad_input(app, client, sign_in, overrides, fragment):
    sign_in(client)
    response = client.post("/players/new", data=_data(**overrides))
    assert response.status_code == 400
    assert fragment in response.data
    assert _rows(app) == []


def test_form_keeps_what_was_typed_when_there_is_an_error(client, sign_in):
    sign_in(client)
    response = client.post("/players/new", data=_data(full_name="Z", nickname="Keep me"))
    assert b"Keep me" in response.data


def test_a_batter_may_also_bowl(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data(bowling_arm="left", bowling_style="orthodox"))
    with app.app_context():
        player = db.session.scalar(db.select(Player))
        assert (player.bowling_arm, player.bowling_style) == ("left", "orthodox")


def test_no_bowling_arm_clears_the_style(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data(bowling_arm="none", bowling_style="fast"))
    with app.app_context():
        assert db.session.scalar(db.select(Player)).bowling_style == "none"


def test_missing_style_field_is_treated_as_none(app, client, sign_in):
    sign_in(client)
    data = _data()
    del data["bowling_style"]  # a disabled select is not submitted
    assert client.post("/players/new", data=data).status_code == 302


def test_edit_updates_the_player(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data())
    player_id = _rows(app)[0][0]
    assert client.get(f"/players/{player_id}/edit").status_code == 200
    response = client.post(
        f"/players/{player_id}/edit",
        data=_data(full_name="Arjun Kumar Mehta", role="wicketkeeper"),
    )
    assert response.status_code == 302
    assert _rows(app)[0][1:3] == ("Arjun Kumar Mehta", "wicketkeeper")


def test_edit_with_errors_changes_nothing(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data())
    player_id = _rows(app)[0][0]
    response = client.post(f"/players/{player_id}/edit", data=_data(full_name=""))
    assert response.status_code == 400
    assert _rows(app)[0][1] == "Arjun Mehta"


def test_archive_and_restore(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data())
    player_id = _rows(app)[0][0]
    client.post(f"/players/{player_id}/archive")
    assert _rows(app)[0][3] is True
    client.post(f"/players/{player_id}/restore")
    assert _rows(app)[0][3] is False


def test_delete_removes_the_player(app, client, sign_in):
    sign_in(client)
    client.post("/players/new", data=_data())
    player_id = _rows(app)[0][0]
    response = client.post(f"/players/{player_id}/delete")
    assert response.status_code == 302
    assert _rows(app) == []


def test_other_accounts_players_are_invisible_and_untouchable(app, two_accounts):
    alice, bob = two_accounts
    bobs_player = _add(app, "bob@example.com", "Bob's Player")

    assert alice.get(f"/players/{bobs_player}").status_code == 404
    assert alice.get(f"/players/{bobs_player}/edit").status_code == 404
    assert alice.post(f"/players/{bobs_player}/edit", data=_data()).status_code == 404
    assert alice.post(f"/players/{bobs_player}/archive").status_code == 404
    assert alice.post(f"/players/{bobs_player}/restore").status_code == 404
    assert alice.post(f"/players/{bobs_player}/delete").status_code == 404

    assert _rows(app) == [(bobs_player, "Bob's Player", "batter", False)]
    assert bob.get(f"/players/{bobs_player}").status_code == 200


def test_list_has_checkboxes_select_all_and_row_actions(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    html = client.get("/players").get_data(as_text=True)
    assert "data-select-all" in html
    assert "data-select-row" in html
    assert f"/players/{player_id}/edit" in html
    assert f"/players/{player_id}/delete" in html
    assert f'data-href="/players/{player_id}"' in html


def test_bulk_delete_removes_only_my_selected_players(app, two_accounts):
    alice, _bob = two_accounts
    mine = [_add(app, "alice@example.com", f"Mine {n}") for n in range(3)]
    theirs = _add(app, "bob@example.com", "Theirs")

    # Alice selects two of her own players and forges Bob's id as well.
    response = alice.post(
        "/players/bulk",
        data={"action": "delete", "ids": [str(mine[0]), str(mine[1]), str(theirs)]},
    )
    assert response.status_code == 302
    remaining = {row[0] for row in _rows(app)}
    assert remaining == {mine[2], theirs}


def test_bulk_archive_then_restore(app, client, sign_in):
    sign_in(client)
    ids = [_add(app, "alice@example.com", f"P{n}") for n in range(2)]
    client.post("/players/bulk", data={"action": "archive", "ids": [str(i) for i in ids]})
    assert all(row[3] for row in _rows(app))
    client.post("/players/bulk", data={"action": "restore", "ids": [str(i) for i in ids]})
    assert not any(row[3] for row in _rows(app))


def test_bulk_without_a_selection_changes_nothing(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Keep")
    response = client.post("/players/bulk", data={"action": "delete"}, follow_redirects=True)
    assert b"Select at least one" in response.data
    assert len(_rows(app)) == 1


def test_bulk_with_unknown_action_or_junk_ids_is_harmless(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Keep")
    client.post("/players/bulk", data={"action": "explode", "ids": [str(player_id)]})
    client.post("/players/bulk", data={"action": "delete", "ids": ["abc", "-1", "9" * 40]})
    assert len(_rows(app)) == 1


def test_bulk_redirect_ignores_external_next_urls(client, sign_in):
    sign_in(client)
    response = client.post("/players/bulk", data={"action": "delete", "next": "https://evil.com"})
    assert "evil.com" not in response.headers["Location"]


def test_new_and_profile_pages_use_no_inline_scripts_or_styles(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com", "Arjun Mehta")
    for url in ("/players/new", f"/players/{player_id}", f"/players/{player_id}/edit"):
        html = client.get(url).get_data(as_text=True)
        assert "<script>" not in html
        assert 'style="' not in html