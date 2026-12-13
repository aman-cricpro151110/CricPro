"""The landing page and the dashboard."""


def test_landing_page_is_public(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Get started free" in response.data
    assert b"Sign up" in response.data


def test_landing_redirects_signed_in_users_to_dashboard(client, sign_in):
    sign_in(client)
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_dashboard_renders_for_signed_in_user(client, sign_in):
    sign_in(client, name="Alice Smith")
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert b"Alice" in response.data
    assert b"Getting started" in response.data


def test_login_page_renders_content(client):
    response = client.get("/auth/login")
    assert response.status_code == 200
    assert b"Continue with Google" in response.data


def test_pages_use_no_inline_scripts_or_styles(client, sign_in):
    """The Content-Security-Policy blocks inline code, so templates must not use it."""
    public_pages = ["/", "/auth/login", "/auth/signup"]
    for url in public_pages:
        html = client.get(url).get_data(as_text=True)
        assert "<script>" not in html
        assert 'style="' not in html

    sign_in(client)
    html = client.get("/dashboard").get_data(as_text=True)
    assert "<script>" not in html
    assert 'style="' not in html