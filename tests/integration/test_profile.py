"""The profile page."""


def test_profile_requires_login(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_profile_shows_account_details_and_activity(client, sign_in):
    sign_in(client, email="alice@example.com", name="Alice")
    response = client.get("/profile")
    assert response.status_code == 200
    assert b"alice@example.com" in response.data
    assert b"Login success" in response.data


def test_profile_shows_only_my_own_activity(client, sign_in):
    other = client.application.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    response = client.get("/profile")
    assert b"bob@example.com" not in response.data