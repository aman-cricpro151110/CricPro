"""Shared test fixtures: an isolated app and a fake Google."""
import pytest
from flask import redirect

from app import create_app
from app.extensions import db


class FakeGoogle:
    """Stands in for Authlib's Google client. No network calls."""

    def __init__(self):
        self.userinfo = {}
        self.error = None

    def authorize_redirect(self, redirect_uri):
        return redirect("https://accounts.google.com/fake-consent")

    def authorize_access_token(self):
        if self.error is not None:
            raise self.error
        return {"userinfo": self.userinfo}


class FakeOAuth:
    def __init__(self):
        self.google = FakeGoogle()


@pytest.fixture
def app():
    """A fresh app with an empty in-memory database for every test."""
    app = create_app("testing")
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """A browser-like client with its own cookie jar."""
    return app.test_client()


@pytest.fixture
def fake_oauth(monkeypatch):
    fake = FakeOAuth()
    monkeypatch.setattr("app.blueprints.auth.routes.oauth", fake)
    return fake


@pytest.fixture
def google_configured(app, monkeypatch):
    """Pretend the Google keys exist (your real .env keys are not used in tests)."""
    monkeypatch.setitem(app.config, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setitem(app.config, "GOOGLE_CLIENT_SECRET", "test-client-secret")


@pytest.fixture
def sign_in(fake_oauth):
    """Complete a fake Google login for the given client."""

    def _sign_in(
        client,
        sub="sub-1",
        email="alice@example.com",
        name="Alice",
        verified=True,
    ):
        fake_oauth.google.userinfo = {
            "sub": sub,
            "email": email,
            "name": name,
            "email_verified": verified,
            "picture": "https://lh3.googleusercontent.com/photo",
        }
        return client.get("/auth/google/callback")

    return _sign_in