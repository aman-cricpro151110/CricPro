"""Uploading, showing, replacing and removing player photos."""
import io

import pytest
from PIL import Image

from app.extensions import db
from app.models import Player, User


@pytest.fixture(autouse=True)
def photo_dir(app, tmp_path):
    app.config["DATA_DIR"] = tmp_path
    return tmp_path / "photos"


@pytest.fixture
def two_accounts(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    return client, other


def _png(size=(600, 400)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (20, 120, 60)).save(buffer, "PNG")
    return buffer.getvalue()


def _add(app, email, name="Arjun Mehta"):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name)
        db.session.add(player)
        db.session.commit()
        return player.id


def _upload(client, player_id, data, name="me.png"):
    return client.post(
        f"/players/{player_id}/photo",
        data={"photo": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


def _stored(app, player_id):
    with app.app_context():
        return db.session.get(Player, player_id).photo_filename


def _files(photo_dir):
    return list(photo_dir.glob("*.jpg")) if photo_dir.exists() else []


def test_photo_routes_require_login(client):
    assert client.get("/players/1/photo").status_code == 302
    assert client.post("/players/1/photo").status_code == 302


def test_upload_saves_a_square_jpeg_and_serves_it_to_the_owner(app, client, sign_in, photo_dir):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    assert _upload(client, player_id, _png()).status_code == 302

    assert len(_files(photo_dir)) == 1
    response = client.get(f"/players/{player_id}/photo")
    assert response.status_code == 200
    assert response.mimetype == "image/jpeg"
    assert "private" in response.headers["Cache-Control"]
    assert Image.open(io.BytesIO(response.data)).size == (400, 400)


def test_profile_and_list_show_the_picture(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    _upload(client, player_id, _png())
    assert f"/players/{player_id}/photo" in client.get("/players").get_data(as_text=True)
    profile = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert f"/players/{player_id}/photo" in profile
    assert "Change photo" in profile


def test_players_without_a_photo_show_initials_and_404_on_the_photo_url(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    assert "Add photo" in client.get(f"/players/{player_id}").get_data(as_text=True)
    assert client.get(f"/players/{player_id}/photo").status_code == 404


def test_bad_uploads_are_refused_and_nothing_is_stored(app, client, sign_in, photo_dir):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    response = _upload(client, player_id, b"just text", "fake.png")
    assert response.status_code == 302
    page = client.get(f"/players/{player_id}")
    assert b"not a valid picture" in page.data
    assert _stored(app, player_id) is None
    assert _files(photo_dir) == []


def test_replacing_a_photo_deletes_the_old_file(app, client, sign_in, photo_dir):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    _upload(client, player_id, _png())
    first = _stored(app, player_id)
    _upload(client, player_id, _png((300, 300)))
    assert _stored(app, player_id) != first
    assert len(_files(photo_dir)) == 1


def test_removing_a_photo_deletes_the_file(app, client, sign_in, photo_dir):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    _upload(client, player_id, _png())
    client.post(f"/players/{player_id}/photo/remove")
    assert _stored(app, player_id) is None
    assert _files(photo_dir) == []


def test_deleting_a_player_deletes_their_photo(app, client, sign_in, photo_dir):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    _upload(client, player_id, _png())
    client.post(f"/players/{player_id}/delete")
    assert _files(photo_dir) == []


def test_bulk_delete_deletes_photos_too(app, client, sign_in, photo_dir):
    sign_in(client)
    ids = [_add(app, "alice@example.com", f"P{n}") for n in range(2)]
    for player_id in ids:
        _upload(client, player_id, _png())
    client.post("/players/bulk", data={"action": "delete", "ids": [str(i) for i in ids]})
    assert _files(photo_dir) == []


def test_other_accounts_cannot_see_change_or_remove_a_photo(app, two_accounts, photo_dir):
    alice, bob = two_accounts
    player_id = _add(app, "alice@example.com")
    _upload(alice, player_id, _png())

    assert bob.get(f"/players/{player_id}/photo").status_code == 404
    assert _upload(bob, player_id, _png()).status_code == 404
    assert bob.post(f"/players/{player_id}/photo/remove").status_code == 404
    assert alice.get(f"/players/{player_id}/photo").status_code == 200
    assert len(_files(photo_dir)) == 1


def test_profile_with_a_photo_uses_no_inline_scripts_or_styles(app, client, sign_in):
    sign_in(client)
    player_id = _add(app, "alice@example.com")
    _upload(client, player_id, _png())
    html = client.get(f"/players/{player_id}").get_data(as_text=True)
    assert "<script>" not in html
    assert 'style="' not in html