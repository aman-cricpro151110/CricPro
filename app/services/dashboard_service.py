"""Numbers for the dashboard. Everything is limited to the signed-in account."""
from dataclasses import dataclass

from flask_login import current_user
from sqlalchemy import desc, func

from app.extensions import db
from app.models import Player, PlayerStatsBaseline

Stats = PlayerStatsBaseline


@dataclass(frozen=True)
class Summary:
    players: int
    runs: int
    wickets: int


def summary() -> Summary:
    uid = current_user.id
    players = db.session.scalar(
        db.select(func.count(Player.id)).where(
            Player.owner_id == uid, Player.is_archived.is_(False)
        )
    )
    runs, wickets = db.session.execute(
        db.select(
            func.coalesce(func.sum(Stats.bat_runs), 0),
            func.coalesce(func.sum(Stats.bowl_wickets), 0),
        )
        .join(Player, Player.id == Stats.player_id)
        .where(Stats.owner_id == uid, Player.is_archived.is_(False))
    ).one()
    return Summary(int(players or 0), int(runs), int(wickets))

def _leaders(column, limit: int) -> list[dict]:
    total = func.sum(column).label("total")
    rows = db.session.execute(
        db.select(Player.id, Player.full_name, total)
        .join(Stats, Stats.player_id == Player.id)
        .where(Player.owner_id == current_user.id, Player.is_archived.is_(False))
        .group_by(Player.id, Player.full_name)
        .having(total > 0)
        .order_by(desc(total), Player.id)
        .limit(limit)
    ).all()
    return [{"id": pid, "name": name, "value": int(value)} for pid, name, value in rows]


def top_run_scorers(limit: int = 3) -> list[dict]:
    return _leaders(Stats.bat_runs, limit)


def top_wicket_takers(limit: int = 3) -> list[dict]:
    return _leaders(Stats.bowl_wickets, limit)