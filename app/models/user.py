"""User model: one row per Google account."""
from flask_login import UserMixin

from app.extensions import db, login_manager
from app.utils.helpers import utcnow


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    google_sub = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False, default="")
    picture_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<User {self.email}>"


@login_manager.user_loader
def load_user(user_id: str):
    """Reload the user from the session. Deactivated users are rejected."""
    user = db.session.get(User, int(user_id))
    if user is None or not user.is_active:
        return None
    return user