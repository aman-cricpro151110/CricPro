"""The most important tests: one Google account can never see another's data."""
import pytest
from flask_login import login_user
from werkzeug.exceptions import NotFound

from app.extensions import db
from app.models import OwnerMixin, User


class Note(OwnerMixin, db.Model):
    """A throwaway model that behaves like every future owned table."""

    __tablename__ = "test_notes"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)


def _make_user(sub, email):
    user = User(google_sub=sub, email=email, name=sub)
    db.session.add(user)
    db.session.commit()
    return user.id


def _make_note(owner_id, title):
    note = Note(owner_id=owner_id, title=title)
    db.session.add(note)
    db.session.commit()
    return note.id


def test_scoped_returns_only_the_signed_in_users_rows(app):
    with app.app_context():
        alice = _make_user("sub-a", "a@example.com")
        bob = _make_user("sub-b", "b@example.com")
        _make_note(alice, "A1")
        _make_note(alice, "A2")
        _make_note(bob, "B1")

        with app.test_request_context():
            login_user(db.session.get(User, alice))
            assert {n.title for n in db.session.scalars(Note.scoped())} == {"A1", "A2"}

            login_user(db.session.get(User, bob))
            assert {n.title for n in db.session.scalars(Note.scoped())} == {"B1"}


def test_get_owned_or_404_blocks_other_accounts(app):
    with app.app_context():
        alice = _make_user("sub-a", "a@example.com")
        bob = _make_user("sub-b", "b@example.com")
        alice_note = _make_note(alice, "A1")
        bob_note = _make_note(bob, "B1")

        with app.test_request_context():
            login_user(db.session.get(User, alice))
            assert Note.get_owned_or_404(alice_note).title == "A1"
            with pytest.raises(NotFound):
                Note.get_owned_or_404(bob_note)


def test_deleting_a_user_deletes_only_their_rows(app):
    with app.app_context():
        alice = _make_user("sub-a", "a@example.com")
        bob = _make_user("sub-b", "b@example.com")
        _make_note(alice, "A1")
        _make_note(bob, "B1")

        db.session.execute(db.delete(User).where(User.id == alice))
        db.session.commit()

        remaining = db.session.scalars(db.select(Note)).all()
        assert [n.title for n in remaining] == ["B1"]