"""Sign-in, sign-out and account rules."""
from authlib.integrations.flask_client import OAuthError

from app.extensions import db
from app.models import AuditLog, User


def _users():
    return db.session.scalars(db.select(User)).all()


def _actions():
    return [a.action for a in db.session.scalars(db.select(AuditLog).order_by(AuditLog.id))]


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_login_page_is_public(client):
    assert client.get("/auth/login").status_code == 200


def test_first_login_creates_user_and_audit_entries(app, client, sign_in):
    response = sign_in(client)
    assert response.status_code == 302
    with app.app_context():
        users = _users()
        assert len(users) == 1
        assert users[0].email == "alice@example.com"
        assert users[0].last_login_at is not None
        assert _actions() == ["user_created", "login_success"]
    assert client.get("/dashboard").status_code == 200


def test_second_login_does_not_create_a_duplicate(app, client, sign_in):
    sign_in(client)
    sign_in(client)
    with app.app_context():
        assert len(_users()) == 1
        assert _actions().count("user_created") == 1
        assert _actions().count("login_success") == 2


def test_profile_details_sync_from_google(app, client, sign_in):
    sign_in(client, name="Alice")
    sign_in(client, name="Alice Renamed")
    with app.app_context():
        assert _users()[0].name == "Alice Renamed"


def test_unverified_email_is_rejected(app, client, sign_in):
    response = sign_in(client, verified=False)
    assert "/auth/login" in response.headers["Location"]
    with app.app_context():
        assert _users() == []
        assert "login_failed" in _actions()
    assert client.get("/dashboard").status_code == 302


def test_missing_google_id_is_rejected(app, client, sign_in):
    response = sign_in(client, sub="")
    assert "/auth/login" in response.headers["Location"]
    with app.app_context():
        assert _users() == []


def test_oauth_error_is_handled(app, client, fake_oauth):
    fake_oauth.google.error = OAuthError("mismatching_state")
    response = client.get("/auth/google/callback")
    assert "/auth/login" in response.headers["Location"]
    with app.app_context():
        assert _users() == []
        assert "login_failed" in _actions()


def test_email_belonging_to_another_google_account_is_rejected(app, client, sign_in):
    with app.app_context():
        db.session.add(User(google_sub="old-sub", email="alice@example.com", name="Old"))
        db.session.commit()
    response = sign_in(client, sub="new-sub", email="alice@example.com")
    assert "/auth/login" in response.headers["Location"]
    with app.app_context():
        assert len(_users()) == 1


def test_deactivated_account_cannot_sign_in(app, client, sign_in):
    sign_in(client)
    client.post("/auth/logout")
    with app.app_context():
        user = _users()[0]
        user.is_active = False
        db.session.commit()
    response = sign_in(client)
    assert "/auth/login" in response.headers["Location"]
    with app.app_context():
        assert "login_blocked" in _actions()
    assert client.get("/dashboard").status_code == 302


def test_deactivating_an_account_ends_an_open_session(app, client, sign_in):
    sign_in(client)
    assert client.get("/dashboard").status_code == 200
    with app.app_context():
        user = _users()[0]
        user.is_active = False
        db.session.commit()
    assert client.get("/dashboard").status_code == 302


def test_logout_ends_the_session(app, client, sign_in):
    sign_in(client)
    response = client.post("/auth/logout")
    assert response.status_code == 302
    assert client.get("/dashboard").status_code == 302
    with app.app_context():
        assert "logout" in _actions()


def test_logout_rejects_get_requests(client, sign_in):
    sign_in(client)
    assert client.get("/auth/logout").status_code == 405


def test_two_accounts_get_separate_users(app, sign_in, client):
    other = client.application.test_client()
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    with app.app_context():
        assert {u.email for u in _users()} == {"alice@example.com", "bob@example.com"}


def test_google_login_without_keys_shows_a_helpful_message(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "GOOGLE_CLIENT_ID", "")
    monkeypatch.setitem(app.config, "GOOGLE_CLIENT_SECRET", "")
    response = client.get("/auth/google/login", follow_redirects=True)
    assert b"not configured" in response.data