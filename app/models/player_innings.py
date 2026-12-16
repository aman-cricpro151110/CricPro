"""One batting innings in a player's recent-innings log."""
from app.extensions import db
from app.models.mixins import OwnerMixin
from app.utils.helpers import utcnow


def _counter() -> db.Column:
    return db.Column(db.Integer, nullable=False, default=0, server_default="0")


class PlayerInnings(OwnerMixin, db.Model):
    __tablename__ = "player_innings"
    __table_args__ = (db.Index("ix_innings_player_date", "player_id", "played_on"),)

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    played_on = db.Column(db.Date, nullable=False)
    format_key = db.Column(db.String(10), nullable=False)
    opponent = db.Column(db.String(80), nullable=True)
    runs = _counter()
    balls = _counter()
    fours = _counter()
    sixes = _counter()
    not_out = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    player = db.relationship("Player", back_populates="innings")

    @property
    def strike_rate(self) -> float | None:
        return round(self.runs * 100 / self.balls, 2) if self.balls > 0 else None

    @property
    def score_label(self) -> str:
        return f"{self.runs}*" if self.not_out else str(self.runs)