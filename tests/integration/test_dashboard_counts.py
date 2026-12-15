"""Real numbers on the dashboard, and charts on the profile."""
from app.extensions import db
from app.models import Player, PlayerStatsBaseline, User


def _player(app, email, name, runs=0, wickets=0, archived=False):
    with app.app_context():
        owner = db.session.scalar(db.select(User).where(User.email == email))
        player = Player(owner_id=owner.id, full_name=name, is_archived=archived)
        player.stats.append(
            PlayerStatsBaseline(
                owner_id=owner.id, format_key="t20", bat_runs=runs, bowl_wickets=wickets,
                bat_innings=1, bat_highest=runs,
            )
        )  # fmt: skip
        db.session.add(player)
        db.session.commit()
        return player.id


def test_new_account_shows_zero_counts_and_empty_leaders(client, sign_in):
    sign_in(client)
    html = client.get("/dashboard").get_data(as_text=True)
    assert "Add career stats to a player" in html


def test_counts_runs_and_leaders_for_my_players_only(app, client, sign_in):
    sign_in(client, sub="sub-1", email="alice@example.com", name="Alice")
    other = app.test_client()
    sign_in(other, sub="sub-2", email="bob@example.com", name="Bob")
    _player(app, "alice@example.com", "Top Scorer", runs=500, wickets=2)
    _player(app, "alice@example.com", "Second", runs=300)
    _player(app, "alice@example.com", "Hidden Archived", runs=9999, archived=True)
    _player(app, "bob@example.com", "Bobs Star", runs=7777)

    html = client.get("/dashboard").get_data(as_text=True)
    assert "Top Scorer" in html
    assert "800" in html  # 500 + 300, archived and other accounts excluded
    assert "Hidden Archived" not in html
    assert "Bobs Star" not in html
    assert html.index("Top Scorer") < html.index("Second")


def test_profile_shows_charts_only_when_there_are_stats(app, client, sign_in):
    sign_in(client)
    empty = _player(app, "alice@example.com", "No Stats")
    with app.app_context():
        for row in db.session.scalars(db.select(PlayerStatsBaseline)):
            db.session.delete(row)
        db.session.commit()
    assert "Career charts" not in client.get(f"/players/{empty}").get_data(as_text=True)

    full = _player(app, "alice@example.com", "Has Stats", runs=120)
    html = client.get(f"/players/{full}").get_data(as_text=True)
    assert "Career charts" in html
    assert "Runs by format" in html
    assert 'style="' not in html