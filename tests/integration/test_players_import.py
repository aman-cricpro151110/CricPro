"""Importing players through the web pages, plus the full export round trip."""
import io

import pytest

from app.extensions import db
from app.models import Player, PlayerStatsBaseline, User
from app.services import player_import_service as imp


@pytest.fixture(autouse=True)
def staging_dir(app, tmp_path):
    """Keep staged files out of the real data folder."""
    app.config["DATA_DIR"] = tmp_path


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


def _upload(client, content, name="players.csv"):
    data = content.encode("utf-8") if isinstance(content, str) else content
    return client.post(
        "/players/import",
        data={"file": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


def _token(response):
    return response.headers["Location"].rsplit("/", 1)[-1]


def _players(app):
    with app.app_context():
        return db.session.scalars(db.select(Player).order_by(Player.id)).all()


def _add_player(app, email, name, **fields):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name, **fields)
        db.session.add(player)
        db.session.commit()
        return player.id


def test_import_pages_require_login(client):
    response = client.get("/players/import")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_import_page_renders(client, sign_in):
    sign_in(client)
    response = client.get("/players/import")
    assert response.status_code == 200
    assert b"Choose a file" in response.data


def test_templates_download(client, sign_in):
    sign_in(client)
    csv_response = client.get("/players/import/template?format=csv")
    assert csv_response.mimetype == "text/csv"
    assert csv_response.data.decode("utf-8-sig").startswith("full_name,nickname")
    json_response = client.get("/players/import/template?format=json")
    assert json_response.mimetype == "application/json"


def test_the_csv_template_imports_cleanly(app, client, sign_in):
    sign_in(client)
    template = client.get("/players/import/template").data
    response = _upload(client, template)
    token = _token(response)
    preview = client.get(f"/players/import/{token}")
    assert b"Arjun Mehta" in preview.data
    assert b"Kabir Singh" in preview.data
    client.post(f"/players/import/{token}/confirm")
    assert len(_players(app)) == 2
    with app.app_context():
        assert len(db.session.scalars(db.select(PlayerStatsBaseline)).all()) == 1


def test_the_json_template_imports_cleanly(app, client, sign_in):
    sign_in(client)
    template = client.get("/players/import/template?format=json").data
    token = _token(_upload(client, template, "players.json"))
    client.post(f"/players/import/{token}/confirm")
    assert len(_players(app)) == 2


def test_friendly_values_are_saved_correctly(app, client, sign_in):
    sign_in(client)
    text = "name,role,batting,bowling_arm,bowling_style,dob\n"
    text += "Rohan Verma,All-rounder,Left-hand,Right-arm,Off-spin,15/06/1999\n"
    token = _token(_upload(client, text))
    client.post(f"/players/import/{token}/confirm")
    player = _players(app)[0]
    assert (player.role, player.batting_hand) == ("all_rounder", "left")
    assert (player.bowling_arm, player.bowling_style) == ("right", "off_break")
    assert player.date_of_birth.isoformat() == "1999-06-15"


def test_bad_rows_are_listed_and_skipped(app, client, sign_in):
    sign_in(client)
    text = "full_name,role\nGood Player,batter\nBad Player,umpire\n"
    token = _token(_upload(client, text))
    preview = client.get(f"/players/import/{token}")
    assert b"Needs fixing" in preview.data
    assert b"Choose a role" in preview.data
    client.post(f"/players/import/{token}/confirm")
    assert [p.full_name for p in _players(app)] == ["Good Player"]


def test_duplicates_are_skipped_by_default_and_updated_on_request(app, client, sign_in):
    sign_in(client)
    _add_player(app, "alice@example.com", "Arjun Mehta", nickname="Old")
    text = "full_name,nickname\nArjun Mehta,New\n"

    token = _token(_upload(client, text))
    assert b"Already exists" in client.get(f"/players/import/{token}").data
    client.post(f"/players/import/{token}/confirm")
    assert _players(app)[0].nickname == "Old"

    token = _token(_upload(client, text))
    client.post(f"/players/import/{token}/confirm", data={"duplicates": "update"})
    players = _players(app)
    assert len(players) == 1
    assert players[0].nickname == "New"


def test_same_name_with_a_different_birth_date_is_a_new_player(app, client, sign_in):
    sign_in(client)
    with app.app_context():
        owner = db.session.scalar(db.select(User))
        from datetime import date

        db.session.add(
            Player(owner_id=owner.id, full_name="Arjun Mehta", date_of_birth=date(1990, 1, 1))
        )
        db.session.commit()
    token = _token(_upload(client, "full_name,date_of_birth\nArjun Mehta,1998-04-12\n"))
    client.post(f"/players/import/{token}/confirm")
    assert len(_players(app)) == 2


def test_other_accounts_cannot_see_or_confirm_my_import(app, two_accounts):
    alice, bob = two_accounts
    token = _token(_upload(alice, "full_name\nSecret Player\n"))
    assert bob.get(f"/players/import/{token}").status_code == 404
    assert bob.post(f"/players/import/{token}/confirm").status_code == 404
    assert _players(app) == []
    assert alice.get(f"/players/import/{token}").status_code == 200


def test_unknown_token_is_a_404(client, sign_in):
    sign_in(client)
    assert client.get("/players/import/not-a-real-token-123456").status_code == 404
    assert client.get("/players/import/..%2F..%2Fsecret").status_code == 404


def test_cancel_discards_the_staged_file(app, client, sign_in):
    sign_in(client)
    token = _token(_upload(client, "full_name\nA Bee\n"))
    client.post(f"/players/import/{token}/cancel")
    assert client.get(f"/players/import/{token}").status_code == 404
    assert _players(app) == []


def test_confirming_twice_does_not_import_twice(app, client, sign_in):
    sign_in(client)
    token = _token(_upload(client, "full_name\nA Bee\n"))
    client.post(f"/players/import/{token}/confirm")
    assert client.post(f"/players/import/{token}/confirm").status_code == 404
    assert len(_players(app)) == 1


def test_wrong_file_type_is_refused(client, sign_in):
    sign_in(client)
    response = client.post(
        "/players/import",
        data={"file": (io.BytesIO(b"hello"), "players.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"csv or .json" in response.data


def test_missing_file_is_refused(client, sign_in):
    sign_in(client)
    response = client.post("/players/import", data={}, follow_redirects=True)
    assert b"Choose a file first" in response.data


def test_large_files_are_refused(client, sign_in, monkeypatch):
    sign_in(client)
    monkeypatch.setattr(imp, "MAX_BYTES", 50)
    response = _upload(client, "full_name\n" + "A Very Long Name\n" * 10)
    assert "/players/import" in response.headers["Location"]
    page = client.get(response.headers["Location"])
    assert b"too large" in page.data


def test_export_everything_imports_back_into_another_account(app, two_accounts):
    alice, bob = two_accounts
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == "alice@example.com"))
        player = Player(owner_id=owner.id, full_name="Round Trip", jersey_number=9)
        player.stats.append(
            PlayerStatsBaseline(
                owner_id=owner.id, format_key="t20", matches=12, bat_innings=10,
                bat_runs=300, bat_highest=80, bat_highest_not_out=True,
                bat_fours=20, bat_sixes=5,
            )  # fmt: skip
        )
        player.stats.append(
            PlayerStatsBaseline(owner_id=owner.id, format_key="odi", bat_innings=4, bat_runs=90)
        )
        db.session.add(player)
        db.session.commit()

    exported = alice.get("/players/export/all?format=csv")
    assert exported.status_code == 200
    token = _token(_upload(bob, exported.data))
    bob.post(f"/players/import/{token}/confirm")

    with app.app_context():
        bob_id = db.session.scalar(db.select(User.id).where(User.email == "bob@example.com"))
        copied = db.session.scalar(db.select(Player).where(Player.owner_id == bob_id))
        assert (copied.full_name, copied.jersey_number) == ("Round Trip", 9)
        t20 = next(row for row in copied.stats if row.format_key == "t20")
        assert (t20.bat_runs, t20.bat_highest_not_out) == (300, True)
        assert {row.format_key for row in copied.stats} == {"t20", "odi"}


def test_export_everything_json_round_trip(app, client, sign_in):
    sign_in(client)
    _add_player(app, "alice@example.com", "Json Player", role="bowler",
                bowling_arm="right", bowling_style="fast")  # fmt: skip
    exported = client.get("/players/export/all?format=json")
    assert exported.mimetype == "application/json"
    token = _token(_upload(client, exported.data, "backup.json"))
    preview = client.get(f"/players/import/{token}")
    assert b"Already exists" in preview.data


def test_import_pages_use_no_inline_scripts_or_styles(client, sign_in):
    sign_in(client)
    token = _token(_upload(client, "full_name\nA Bee\n"))
    for url in ("/players/import", f"/players/import/{token}"):
        html = client.get(url).get_data(as_text=True)
        assert "<script>" not in html
        assert 'style="' not in html