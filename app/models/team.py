"""Team model: a named side owned by one account."""
from app.extensions import db
from app.models.mixins import OwnerMixin
from app.utils.helpers import utcnow


class Team(OwnerMixin, db.Model):
    __tablename__ = "teams"
    __table_args__ = (db.UniqueConstraint("owner_id", "name", name="uq_teams_owner_name"),)

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), nullable=False)
    short_name = db.Column(db.String(4), nullable=True)
    color = db.Column(db.String(20), nullable=False, default="green", server_default="green")
    home_ground = db.Column(db.String(80), nullable=True)
    city = db.Column(db.String(60), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    members = db.relationship(
        "TeamPlayer",
        back_populates="team",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def badge_text(self) -> str:
        """Text shown inside the coloured badge."""
        return self.short_name or self.name[:3].upper()

    def __repr__(self) -> str:
        return f"<Team {self.name}>"