"""Reusable model mixins."""
from flask import abort
from flask_login import current_user
from sqlalchemy.orm import declared_attr

from app.extensions import db


class OwnerMixin:
    """Ties every row to the Google account that created it.

    Always read data through `scoped()` or `get_owned_or_404()`
    so one account can never see another account's data.
    """

    @declared_attr
    def owner_id(cls):
        return db.Column(
            db.Integer,
            db.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )

    @classmethod
    def scoped(cls):
        """Select statement limited to the signed-in user's rows."""
        return db.select(cls).where(cls.owner_id == current_user.id)

    @classmethod
    def get_owned_or_404(cls, item_id: int):
        """Fetch one row by id, only if it belongs to the signed-in user."""
        item = db.session.execute(
            cls.scoped().where(cls.id == item_id)
        ).scalar_one_or_none()
        if item is None:
            abort(404)
        return item