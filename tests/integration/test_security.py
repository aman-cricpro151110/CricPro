"""Security headers, CSRF, safe redirects and the secret key."""
import pytest

from app.utils.security import is_safe_redirect_url, load_or_create_secret_key


def test_security_headers_are_sent(client):
    response = client.get("/auth/login")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "Referrer-Policy" in response.headers


def test_post_without_csrf_token_is_rejected(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    assert client.post("/auth/logout").status_code == 400


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("/profile", True),
        ("/matches?page=2", True),
        ("https://evil.com", False),
        ("//evil.com", False),
        ("javascript:alert(1)", False),
        ("", False),
        (None, False),
    ],
)
def test_safe_redirect_check(app, target, expected):
    with app.test_request_context("/"):
        assert is_safe_redirect_url(target) is expected


def test_login_returns_to_the_requested_page(client, google_configured, sign_in):
    client.get("/auth/google/login?next=/profile")
    response = sign_in(client)
    assert response.headers["Location"].endswith("/profile")


def test_login_ignores_an_external_next_url(client, google_configured, sign_in):
    client.get("/auth/google/login?next=https://evil.com")
    response = sign_in(client)
    assert "evil.com" not in response.headers["Location"]


def test_secret_key_is_generated_once_and_reused(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    first = load_or_create_secret_key(tmp_path)
    second = load_or_create_secret_key(tmp_path)
    assert first == second
    assert len(first) >= 32
    assert (tmp_path / "secret_key").exists()


def test_health_endpoint_reports_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"