"""Player and stats models: defaults, constraints, cascades and account isolation."""
from datetime import date

import pytest
from flask_login import login_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Player, PlayerStatsBaseline, User
from app.models.player_stats import ALL_COUNTERS


def _user(sub, email):
    user = User(google_sub=sub, email=email, name=sub)
    db.session.add(user)
    db.session.commit()
    return user.id


def _player(owner_id, name="Arjun Mehta"):
    player = Player(owner_id=owner_id, full_name=name)
    db.session.add(player)
    db.session.commit()
    return player


def test_player_defaults(app):
    with app.app_context():
        player = _player(_user("sub-a", "a@example.com"))
        assert player.role == "batter"
        assert player.batting_hand == "right"
        assert player.bowling_arm == "none"
        assert player.bowling_style == "none"
        assert player.is_archived is False
        assert player.created_at is not None
        assert player.bowling_label == "Does not bowl"


def test_initials(app):
    with app.app_context():
        assert Player(full_name="Arjun Mehta").initials == "AM"
        assert Player(full_name="Arjun Kumar Mehta").initials == "AM"
        assert Player(full_name="Dhoni").initials == "DH"


def test_bowling_label_combines_arm_and_style(app):
    with app.app_context():
        player = Player(full_name="X", bowling_arm="left", bowling_style="orthodox")
        assert player.bowling_label == "Left-arm Orthodox spin"


def test_age_on_a_given_date(app):
    with app.app_context():
        player = Player(full_name="X", date_of_birth=date(2000, 6, 15))
        assert player.age_on(date(2026, 6, 14)) == 25
        assert player.age_on(date(2026, 6, 15)) == 26
        assert Player(full_name="Y").age_on(date(2026, 1, 1)) is None


def test_stats_counters_default_to_zero(app):
    with app.app_context():
        owner = _user("sub-a", "a@example.com")
        player = _player(owner)
        db.session.add(PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="t20"))
        db.session.commit()
        stats = db.session.scalar(db.select(PlayerStatsBaseline))
        assert all(getattr(stats, name) == 0 for name in ALL_COUNTERS)
        assert stats.bat_highest_not_out is False
        assert stats.field_dismissals == 0


def test_every_listed_counter_is_a_real_column():
    for name in ALL_COUNTERS:
        assert hasattr(PlayerStatsBaseline, name), name


def test_one_stats_row_per_player_and_format(app):
    with app.app_context():
        owner = _user("sub-a", "a@example.com")
        player = _player(owner)
        db.session.add(PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="odi"))
        db.session.commit()
        db.session.add(PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="odi"))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        db.session.add(PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="t20"))
        db.session.commit()


def test_deleting_a_player_deletes_their_stats(app):
    with app.app_context():
        owner = _user("sub-a", "a@example.com")
        player = _player(owner)
        db.session.add(PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="t20"))
        db.session.commit()
        db.session.delete(player)
        db.session.commit()
        assert db.session.scalars(db.select(PlayerStatsBaseline)).all() == []


def test_deleting_an_account_deletes_its_players_and_stats(app):
    with app.app_context():
        alice = _user("sub-a", "a@example.com")
        bob = _user("sub-b", "b@example.com")
        alice_player = _player(alice, "Alice Player")
        bob_player = _player(bob, "Bob Player")
        for owner, player in ((alice, alice_player), (bob, bob_player)):
            db.session.add(
                PlayerStatsBaseline(owner_id=owner, player_id=player.id, format_key="t20")
            )
        db.session.commit()

        db.session.execute(db.delete(User).where(User.id == alice))
        db.session.commit()

        assert [p.full_name for p in db.session.scalars(db.select(Player))] == ["Bob Player"]
        assert len(db.session.scalars(db.select(PlayerStatsBaseline)).all()) == 1


def test_players_are_private_to_their_owner(app):
    with app.app_context():
        alice = _user("sub-a", "a@example.com")
        bob = _user("sub-b", "b@example.com")
        _player(alice, "Alice Player")
        bob_player = _player(bob, "Bob Player")

        with app.test_request_context():
            login_user(db.session.get(User, alice))
            names = [p.full_name for p in db.session.scalars(Player.scoped())]
            assert names == ["Alice Player"]
            with pytest.raises(Exception) as caught:
                Player.get_owned_or_404(bob_player.id)
            assert getattr(caught.value, "code", None) == 404