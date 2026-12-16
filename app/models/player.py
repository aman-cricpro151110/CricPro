"""Player model: a standalone person record owned by one account."""
from datetime import date

from app.extensions import db
from app.models.mixins import OwnerMixin
from app.utils.helpers import utcnow

ROLES = (
    ("batter", "Batter"),
    ("bowler", "Bowler"),
    ("all_rounder", "All-rounder"),
    ("wicketkeeper", "Wicketkeeper"),
)
BATTING_HANDS = (("right", "Right-hand"), ("left", "Left-hand"))
BOWLING_ARMS = (("none", "Does not bowl"), ("right", "Right-arm"), ("left", "Left-arm"))
BOWLING_STYLES = (
    ("none", "-"),
    ("fast", "Fast"),
    ("fast_medium", "Fast-medium"),
    ("medium", "Medium"),
    ("off_break", "Off-break"),
    ("leg_break", "Leg-break"),
    ("orthodox", "Orthodox spin"),
    ("chinaman", "Wrist spin (left-arm)"),
)

ROLE_LABELS = dict(ROLES)
HAND_LABELS = dict(BATTING_HANDS)
ARM_LABELS = dict(BOWLING_ARMS)
STYLE_LABELS = dict(BOWLING_STYLES)


class Player(OwnerMixin, db.Model):
    __tablename__ = "players"
    __table_args__ = (db.Index("ix_players_owner_name", "owner_id", "full_name"),)

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    nickname = db.Column(db.String(50), nullable=True)
    jersey_number = db.Column(db.Integer, nullable=True)
    photo_filename = db.Column(db.String(64), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)
    role = db.Column(db.String(20), nullable=False, default="batter")
    batting_hand = db.Column(db.String(10), nullable=False, default="right")
    bowling_arm = db.Column(db.String(10), nullable=False, default="none")
    bowling_style = db.Column(db.String(20), nullable=False, default="none")
    notes = db.Column(db.Text, nullable=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    stats = db.relationship(
        "PlayerStatsBaseline",
        back_populates="player",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    innings = db.relationship(
        "PlayerInnings",
        back_populates="player",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    team_links = db.relationship(
        "TeamPlayer",
        back_populates="player",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def initials(self) -> str:
        parts = self.full_name.split()
        if not parts:
            return "?"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def age_on(self, on: date) -> int | None:
        dob = self.date_of_birth
        if dob is None:
            return None
        before_birthday = (on.month, on.day) < (dob.month, dob.day)
        return on.year - dob.year - int(before_birthday)

    @property
    def age(self) -> int | None:
        return self.age_on(date.today())

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def batting_label(self) -> str:
        return HAND_LABELS.get(self.batting_hand, self.batting_hand)

    @property
    def bowling_label(self) -> str:
        if self.bowling_arm == "none" or self.bowling_style == "none":
            return "Does not bowl"
        arm = ARM_LABELS.get(self.bowling_arm, self.bowling_arm)
        style = STYLE_LABELS.get(self.bowling_style, self.bowling_style)
        return f"{arm} {style}"

    @property
    def jersey_label(self) -> str:
        return f"#{self.jersey_number}" if self.jersey_number is not None else "-"

    def __repr__(self) -> str:
        return f"<Player {self.full_name}>"