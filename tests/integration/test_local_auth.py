"""Username/password sign-up and sign-in."""
from datetime import UTC, datetime, timedelta

import pytest

from app.extensions import db
from app.models import AuditLog, User

STRONG = "Wicket-keeper-42"


def _signup(client, **overrides):
    data = {
        "full_name": "Rohan Verma",
        "username": "rohan_v",
        "password": STRONG,
        "confirm": STRONG,
    }
    data.update(overrides)
    return client.post("/auth/signup", data=data)


def _login(client, username="rohan_v", password=STRONG, **extra):
    return client.post(
        "/auth/login", data={"username": username, "password": password, **extra}
    )


def _signed_up_and_out(client):
    _signup(client)
    client.post("/auth/logout")


def test_signup_page_renders(client):
    response = client.get("/auth/signup")
    assert response.status_code == 200
    assert b"Create account" in response.data


def test_signup_creates_account_and_signs_in(app, client):
    response = _signup(client)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user.username == "rohan_v"
        assert user.name == "Rohan Verma"
        assert user.email is None
        assert user.google_sub is None
        assert user.password_hash
        assert user.password_hash != STRONG
        assert STRONG not in user.password_hash


def test_username_is_unique_ignoring_case(app, client):
    _signup(client)
    response = _signup(app.test_client(), username="ROHAN_V")
    assert response.status_code == 400
    assert b"taken" in response.data
    with app.app_context():
        assert len(db.session.scalars(db.select(User)).all()) == 1


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"username": "ab"}, b"3 to 30"),
        ({"username": "bad name!"}, b"3 to 30"),
        ({"password": "short", "confirm": "short"}, b"at least 8"),
        ({"password": "password123", "confirm": "password123"}, b"too common"),
        ({"password": "rohan_v", "confirm": "rohan_v"}, b"at least 8"),
        ({"confirm": "different-pass-1"}, b"do not match"),
        ({"full_name": " "}, b"Enter your name"),
    ],
)
def test_signup_rejects_bad_input(app, client, overrides, fragment):
    response = _signup(client, **overrides)
    assert response.status_code == 400
    assert fragment in response.data
    with app.app_context():
        assert db.session.scalars(db.select(User)).all() == []


def test_password_equal_to_username_is_rejected(app, client):
    response = _signup(
        client,
        username="cricketfan1",
        password="cricketfan1",
        confirm="cricketfan1",
    )
    assert response.status_code == 400
    assert b"same as your username" in response.data


def test_login_with_username_and_password(client):
    _signed_up_and_out(client)
    response = _login(client, username="Rohan_V")  # case-insensitive
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200


def test_wrong_password_and_unknown_user_give_the_same_message(client):
    _signed_up_and_out(client)
    wrong_password = _login(client, password="not-the-password")
    unknown_user = _login(client, username="nobody_here")
    assert wrong_password.status_code == 401
    assert unknown_user.status_code == 401
    assert b"Invalid username or password" in wrong_password.data
    assert b"Invalid username or password" in unknown_user.data


def test_account_locks_after_repeated_failures(app, client):
    _signed_up_and_out(client)
    for _ in range(5):
        _login(client, password="wrong-pass-1")
    response = _login(client)  # even the right password is refused while locked
    assert response.status_code == 401
    assert b"Too many failed attempts" in response.data
    with app.app_context():
        assert "login_blocked" in [a.action for a in db.session.scalars(db.select(AuditLog))]


def test_lock_expires(app, client):
    _signed_up_and_out(client)
    for _ in range(5):
        _login(client, password="wrong-pass-1")
    with app.app_context():
        user = db.session.scalar(db.select(User))
        user.locked_until = datetime.now(UTC) - timedelta(minutes=1)
        db.session.commit()
    assert _login(client).status_code == 302


def test_successful_login_resets_the_failure_counter(app, client):
    _signed_up_and_out(client)
    for _ in range(3):
        _login(client, password="wrong-pass-1")
    assert _login(client).status_code == 302
    with app.app_context():
        assert db.session.scalar(db.select(User)).failed_login_count == 0


def test_deactivated_account_cannot_sign_in(app, client):
    _signed_up_and_out(client)
    with app.app_context():
        user = db.session.scalar(db.select(User))
        user.is_active = False
        db.session.commit()
    response = _login(client)
    assert response.status_code == 401
    assert b"deactivated" in response.data


def test_account_without_a_password_cannot_use_the_password_form(app, client):
    with app.app_context():
        db.session.add(User(username="ghost_user", name="Ghost", password_hash=None))
        db.session.commit()
    assert _login(client, username="ghost_user", password="anything-123").status_code == 401


def test_login_returns_to_the_requested_page(client):
    _signed_up_and_out(client)
    response = _login(client, next="/profile")
    assert response.headers["Location"].endswith("/profile")


def test_login_ignores_an_external_next_url(client):
    _signed_up_and_out(client)
    response = _login(client, next="https://evil.com")
    assert "evil.com" not in response.headers["Location"]


def test_signed_in_users_are_sent_away_from_login_and_signup(client):
    _signup(client)
    assert client.get("/auth/login").status_code == 302
    assert client.get("/auth/signup").status_code == 302


def test_audit_log_never_contains_the_password(app, client):
    _signup(client)
    with app.app_context():
        for entry in db.session.scalars(db.select(AuditLog)):
            assert STRONG not in (entry.details or "")