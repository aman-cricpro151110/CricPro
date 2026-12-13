"""The players list: access, isolation, search, filters, sorting and pagination."""
from app.extensions import db
from app.models import Player, User


def _add(app, email, name, role="batter", archived=False, nickname=None):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        db.session.add(
            Player(
                owner_id=owner.id,
                full_name=name,
                role=role,
                is_archived=archived,
                nickname=nickname,
            )
        )
        db.session.commit()


def test_players_page_requires_login(client):
    response = client.get("/players")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_empty_state_for_a_new_account(client, sign_in):
    sign_in(client)
    response = client.get("/players")
    assert response.status_code == 200
    assert b"No players yet" in response.data


def test_list_shows_only_my_players(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    _add(app, "alice@example.com", "Amy Apple")
    _add(app, "bob@example.com", "Zed Zebra")

    mine = client.get("/players").data
    assert b"Amy Apple" in mine
    assert b"Zed Zebra" not in mine

    theirs = other.get("/players").data
    assert b"Zed Zebra" in theirs
    assert b"Amy Apple" not in theirs


def test_search_by_name_and_nickname(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Arjun Mehta", nickname="Chhotu")
    _add(app, "alice@example.com", "Rohan Verma")

    by_name = client.get("/players?q=meh").data
    assert b"Arjun Mehta" in by_name
    assert b"Rohan Verma" not in by_name

    by_nickname = client.get("/players?q=chhotu").data
    assert b"Arjun Mehta" in by_nickname
    assert b"Rohan Verma" not in by_nickname


def test_search_treats_wildcards_as_plain_text(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Arjun Mehta")
    response = client.get("/players?q=%25")
    assert b"No players match" in response.data
    assert b"Arjun Mehta" not in response.data


def test_role_filter(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Bat Man", role="batter")
    _add(app, "alice@example.com", "Ball Man", role="bowler")
    data = client.get("/players?role=bowler").data
    assert b"Ball Man" in data
    assert b"Bat Man" not in data

def test_sorting_ignores_case(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Zed Zebra")
    _add(app, "alice@example.com", "amy apple")
    _add(app, "alice@example.com", "Bob Banana")

    ascending = client.get("/players?sort=name").data
    positions = [ascending.index(name) for name in (b"amy apple", b"Bob Banana", b"Zed Zebra")]
    assert positions == sorted(positions)

    descending = client.get("/players?sort=name_desc").data
    positions = [descending.index(name) for name in (b"Zed Zebra", b"Bob Banana", b"amy apple")]
    assert positions == sorted(positions)


def test_archived_players_are_hidden_by_default(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Active Andy")
    _add(app, "alice@example.com", "Old Timer", archived=True)

    default = client.get("/players").data
    assert b"Active Andy" in default
    assert b"Old Timer" not in default

    archived = client.get("/players?status=archived").data
    assert b"Old Timer" in archived
    assert b"Active Andy" not in archived

    everyone = client.get("/players?status=all").data
    assert b"Active Andy" in everyone
    assert b"Old Timer" in everyone


def test_pagination(app, client, sign_in):
    sign_in(client)
    for number in range(1, 26):
        _add(app, "alice@example.com", f"Player {number:02d}")

    first = client.get("/players").data
    assert b"Player 20" in first
    assert b"Player 21" not in first
    assert b"Showing 1-20 of 25" in first

    second = client.get("/players?page=2").data
    assert b"Player 21" in second
    assert b"Player 25" in second
    assert b"Player 01" not in second


def test_page_number_beyond_the_end_shows_the_last_page(app, client, sign_in):
    sign_in(client)
    for number in range(1, 26):
        _add(app, "alice@example.com", f"Player {number:02d}")
    response = client.get("/players?page=999")
    assert response.status_code == 200
    assert b"Player 25" in response.data


def test_invalid_query_values_fall_back_safely(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Arjun Mehta")
    response = client.get("/players?role=hacker&sort=zzz&status=nope&page=abc")
    assert response.status_code == 200
    assert b"Arjun Mehta" in response.data


def test_page_uses_no_inline_scripts_or_styles(app, client, sign_in):
    sign_in(client)
    _add(app, "alice@example.com", "Arjun Mehta")
    html = client.get("/players").get_data(as_text=True)
    assert "<script>" not in html
    assert 'style="' not in html