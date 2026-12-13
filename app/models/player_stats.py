"""Career stats recorded before using CricPro (typed in or imported), one row per format.

Only raw counters are stored. Averages, strike rates and economy are calculated.
Stats from matches scored in CricPro are added on top of these from Phase 6.
"""
from app.extensions import db
from app.models.mixins import OwnerMixin
from app.utils.helpers import utcnow

GENERAL_COUNTERS = ("matches",)

BATTING_COUNTERS = (
    "bat_innings", "bat_not_outs", "bat_runs", "bat_balls", "bat_highest",
    "bat_fours", "bat_sixes", "bat_ducks",
    "bat_30s", "bat_40s", "bat_50s", "bat_60s", "bat_70s", "bat_80s", "bat_90s",
    "bat_100s", "bat_200s", "bat_300s", "bat_400s",
)  # fmt: skip

BOWLING_COUNTERS = (
    "bowl_innings", "bowl_balls", "bowl_runs", "bowl_maidens", "bowl_wickets",
    "bowl_best_wkts", "bowl_best_runs", "bowl_best_match_wkts", "bowl_best_match_runs",
    "bowl_3w", "bowl_4w", "bowl_5w", "bowl_6w", "bowl_7w", "bowl_10w",
    "bowl_wides", "bowl_no_balls", "bowl_dots", "bowl_hat_tricks",
)  # fmt: skip

FIELDING_COUNTERS = (
    "field_innings", "field_catches", "field_keeper_catches", "field_stumpings",
    "field_run_outs", "field_run_out_assists", "field_drops", "field_best_innings",
)  # fmt: skip

ALL_COUNTERS = GENERAL_COUNTERS + BATTING_COUNTERS + BOWLING_COUNTERS + FIELDING_COUNTERS


def _counter() -> db.Column:
    return db.Column(db.Integer, nullable=False, default=0, server_default="0")


class PlayerStatsBaseline(OwnerMixin, db.Model):
    __tablename__ = "player_stats_baseline"
    __table_args__ = (
        db.UniqueConstraint("player_id", "format_key", name="uq_stats_player_format"),
    )

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(
        db.Integer,
        db.ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format_key = db.Column(db.String(10), nullable=False)  # t20, odi, test or custom
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    matches = _counter()

    # Batting. Score brackets are exact: a score of 47 counts only in bat_40s.
    bat_innings = _counter()
    bat_not_outs = _counter()
    bat_runs = _counter()
    bat_balls = _counter()
    bat_highest = _counter()
    bat_highest_not_out = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    bat_fours = _counter()
    bat_sixes = _counter()
    bat_ducks = _counter()
    bat_30s = _counter()
    bat_40s = _counter()
    bat_50s = _counter()
    bat_60s = _counter()
    bat_70s = _counter()
    bat_80s = _counter()
    bat_90s = _counter()
    bat_100s = _counter()
    bat_200s = _counter()
    bat_300s = _counter()
    bat_400s = _counter()

    # Bowling. Hauls are exact (bowl_4w counts innings of exactly 4 wickets);
    # bowl_7w counts 7 or more; bowl_10w counts 10 or more in a match.
    bowl_innings = _counter()
    bowl_balls = _counter()
    bowl_runs = _counter()
    bowl_maidens = _counter()
    bowl_wickets = _counter()
    bowl_best_wkts = _counter()  # best innings figures: wickets
    bowl_best_runs = _counter()  # best innings figures: runs conceded
    bowl_best_match_wkts = _counter()
    bowl_best_match_runs = _counter()
    bowl_3w = _counter()
    bowl_4w = _counter()
    bowl_5w = _counter()
    bowl_6w = _counter()
    bowl_7w = _counter()
    bowl_10w = _counter()
    bowl_wides = _counter()
    bowl_no_balls = _counter()
    bowl_dots = _counter()
    bowl_hat_tricks = _counter()

    # Fielding
    field_innings = _counter()
    field_catches = _counter()  # catches by fielders other than the keeper
    field_keeper_catches = _counter()
    field_stumpings = _counter()
    field_run_outs = _counter()  # direct hits
    field_run_out_assists = _counter()
    field_drops = _counter()
    field_best_innings = _counter()  # most dismissals in one innings

    player = db.relationship("Player", back_populates="stats")

    @property
    def field_dismissals(self) -> int:
        return (
            self.field_catches
            + self.field_keeper_catches
            + self.field_stumpings
            + self.field_run_outs
        )

    def __repr__(self) -> str:
        return f"<PlayerStatsBaseline player={self.player_id} {self.format_key}>"