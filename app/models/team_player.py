"""A player's place in a team's squad."""
from app.extensions import db
from app.models.mixins import OwnerMixin
from app.utils.helpers import utcnow


class TeamPlayer(OwnerMixin, db.Model):
    __tablename__ = "team_players"
    __table_args__ = (
        db.UniqueConstraint("team_id", "player_id", name="uq_team_player"),
        db.UniqueConstraint("team_id", "jersey_number", name="uq_team_jersey"),
    )

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(
        db.Integer, db.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jersey_number = db.Column(db.Integer, nullable=True)
    is_captain = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    is_vice_captain = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    is_wicketkeeper = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    team = db.relationship("Team", back_populates="members")
    player = db.relationship("Player", back_populates="team_links")

    @property
    def shirt_number(self) -> str:
        return f"#{self.jersey_number}" if self.jersey_number is not None else "-"