"""User model: one row per account (Google or username/password)."""
from flask_login import UserMixin

from app.extensions import db, login_manager
from app.utils.helpers import utcnow


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    # Google accounts
    google_sub = db.Column(db.String(64), unique=True, nullable=True, index=True)
    # Username/password accounts
    username = db.Column(db.String(30), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=True)
    failed_login_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    locked_until = db.Column(db.DateTime, nullable=True)

    email = db.Column(db.String(255), unique=True, nullable=True)
    name = db.Column(db.String(150), nullable=False, default="")
    picture_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime, nullable=True)

    @property
    def contact(self) -> str:
        """Email for Google accounts, @username for local accounts."""
        if self.email:
            return self.email
        return f"@{self.username}" if self.username else ""

    @property
    def auth_label(self) -> str:
        return "Google" if self.google_sub else "Username and password"

    def __repr__(self) -> str:
        return f"<User {self.username or self.email}>"


@login_manager.user_loader
def load_user(user_id: str):
    """Reload the user from the session. Deactivated users are rejected."""
    user = db.session.get(User, int(user_id))
    if user is None or not user.is_active:
        return None
    return user