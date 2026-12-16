"""Team and squad tables: defaults, constraints, cascades, isolation and form checks."""
import pytest
from flask_login import login_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Player, Team, TeamPlayer, User
from app.services.team_service import clean_team_form, name_taken


def _user(sub, email):
    user = User(google_sub=sub, email=email, name=sub)
    db.session.add(user)
    db.session.commit()
    return user.id


def _team(owner, name="Falcons", **fields):
    team = Team(owner_id=owner, name=name, **fields)
    db.session.add(team)
    db.session.commit()
    return team


def _player(owner, name="Arjun Mehta"):
    player = Player(owner_id=owner, full_name=name)
    db.session.add(player)
    db.session.commit()
    return player


def _link(owner, team, player, **fields):
    link = TeamPlayer(owner_id=owner, team_id=team.id, player_id=player.id, **fields)
    db.session.add(link)
    db.session.commit()
    return link


def test_team_defaults(app):
    with app.app_context():
        team = _team(_user("a", "a@example.com"))
        assert team.color == "green"
        assert team.is_archived is False
        assert team.created_at is not None
        assert team.badge_text == "FAL"


def test_badge_prefers_the_short_name(app):
    with app.app_context():
        team = _team(_user("a", "a@example.com"), short_name="FLC")
        assert team.badge_text == "FLC"


def test_team_names_are_unique_per_account_only(app):
    with app.app_context():
        alice = _user("a", "a@example.com")
        bob = _user("b", "b@example.com")
        _team(alice, "Falcons")
        _team(bob, "Falcons")  # a different account may reuse the name
        db.session.add(Team(owner_id=alice, name="Falcons"))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_a_player_joins_a_team_once_but_can_join_several_teams(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        first, second = _team(owner, "First"), _team(owner, "Second")
        player = _player(owner)
        _link(owner, first, player)
        _link(owner, second, player)  # fine
        db.session.add(TeamPlayer(owner_id=owner, team_id=first.id, player_id=player.id))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_jersey_numbers_are_unique_inside_a_team_only(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        first, second = _team(owner, "First"), _team(owner, "Second")
        p1, p2 = _player(owner, "One"), _player(owner, "Two")
        _link(owner, first, p1, jersey_number=7)
        _link(owner, second, p1, jersey_number=7)  # same number in another team is fine
        db.session.add(
            TeamPlayer(owner_id=owner, team_id=first.id, player_id=p2.id, jersey_number=7)
        )
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_many_players_can_have_no_number(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        team = _team(owner)
        for name in ("One", "Two", "Three"):
            _link(owner, team, _player(owner, name))
        assert len(team.members) == 3


def test_shirt_number_text(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        team, player = _team(owner), _player(owner)
        assert _link(owner, team, player).shirt_number == "-"
        assert TeamPlayer(jersey_number=18).shirt_number == "#18"


def test_deleting_a_team_keeps_the_players(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        team, player = _team(owner), _player(owner)
        _link(owner, team, player)
        db.session.delete(team)
        db.session.commit()
        assert db.session.scalars(db.select(TeamPlayer)).all() == []
        assert len(db.session.scalars(db.select(Player)).all()) == 1


def test_deleting_a_player_removes_them_from_squads(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        team, player = _team(owner), _player(owner)
        _link(owner, team, player)
        db.session.delete(player)
        db.session.commit()
        assert db.session.scalars(db.select(TeamPlayer)).all() == []
        assert len(db.session.scalars(db.select(Team)).all()) == 1


def test_deleting_an_account_deletes_only_its_teams_and_squads(app):
    with app.app_context():
        alice = _user("a", "a@example.com")
        bob = _user("b", "b@example.com")
        for owner in (alice, bob):
            _link(owner, _team(owner), _player(owner))
        db.session.execute(db.delete(User).where(User.id == alice))
        db.session.commit()
        assert len(db.session.scalars(db.select(Team)).all()) == 1
        assert len(db.session.scalars(db.select(TeamPlayer)).all()) == 1


def test_teams_are_private_to_their_owner(app):
    with app.app_context():
        alice = _user("a", "a@example.com")
        bob = _user("b", "b@example.com")
        _team(alice, "Alice FC")
        bobs = _team(bob, "Bob FC")
        with app.test_request_context():
            login_user(db.session.get(User, alice))
            assert [t.name for t in db.session.scalars(Team.scoped())] == ["Alice FC"]
            with pytest.raises(Exception) as caught:
                Team.get_owned_or_404(bobs.id)
            assert getattr(caught.value, "code", None) == 404


def _form(**overrides):
    data = {"name": "Mumbai Indians", "color": "blue"}
    data.update(overrides)
    return data


def _signed_in(app, owner_id):
    ctx = app.test_request_context()
    ctx.push()
    login_user(db.session.get(User, owner_id))
    return ctx


def test_form_accepts_a_good_team_and_suggests_a_short_name(app):
    with app.app_context():
        ctx = _signed_in(app, _user("a", "a@example.com"))
        values, _echo, errors = clean_team_form(_form(home_ground="Wankhede", city="Mumbai"))
        ctx.pop()
    assert errors == {}
    assert values["short_name"] == "MI"
    assert values["color"] == "blue"
    assert values["home_ground"] == "Wankhede"
    assert values["city"] == "Mumbai"


@pytest.mark.parametrize(
    ("overrides", "key"),
    [
        ({"name": "A"}, "name"),
        ({"name": "x" * 61}, "name"),
        ({"short_name": "TOOLONG"}, "short_name"),
        ({"short_name": "a!"}, "short_name"),
        ({"color": "#ff0000"}, "color"),
        ({"home_ground": "x" * 81}, "home_ground"),
        ({"city": "x" * 61}, "city"),
        ({"notes": "x" * 1001}, "notes"),
    ],
)
def test_form_rejects_bad_input(app, overrides, key):
    with app.app_context():
        ctx = _signed_in(app, _user("a", "a@example.com"))
        _values, _echo, errors = clean_team_form(_form(**overrides))
        ctx.pop()
    assert key in errors


def test_duplicate_names_are_caught_ignoring_case_and_can_be_excluded(app):
    with app.app_context():
        owner = _user("a", "a@example.com")
        team = _team(owner, "Falcons")
        ctx = _signed_in(app, owner)
        assert name_taken("FALCONS") is True
        assert name_taken("falcons", exclude_id=team.id) is False
        _values, _echo, errors = clean_team_form(_form(name="  falcons "))
        ctx.pop()
    assert errors["name"].startswith("You already have")