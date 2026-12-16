"""Add demo players (with jersey numbers and stats) so you can try the Players pages.

Run from the project root:
    python -m scripts.seed_demo_data              first account in the database
    python -m scripts.seed_demo_data rohan_v      a username or email
    python -m scripts.seed_demo_data --clear      remove the demo players again
"""
import sys
from datetime import date, timedelta

from sqlalchemy import or_

from app import create_app
from app.extensions import db
from app.models import Player, PlayerInnings, PlayerStatsBaseline, User

DEMO_NOTE = "demo"

# (name, role, batting hand, bowling arm, bowling style)
DEMO_PLAYERS = [
    ("Arjun Mehta", "batter", "right", "none", "none"),
    ("Rohan Verma", "all_rounder", "right", "right", "medium"),
    ("Kabir Singh", "bowler", "right", "right", "fast"),
    ("Aarav Sharma", "wicketkeeper", "left", "none", "none"),
    ("Vihaan Gupta", "batter", "left", "left", "orthodox"),
    ("Ishaan Rao", "bowler", "right", "right", "off_break"),
    ("Dev Malhotra", "all_rounder", "left", "left", "fast_medium"),
    ("Aditya Nair", "batter", "right", "none", "none"),
    ("Siddharth Iyer", "bowler", "left", "left", "fast"),
    ("Kunal Joshi", "wicketkeeper", "right", "none", "none"),
    ("Yash Patel", "all_rounder", "right", "right", "leg_break"),
    ("Nikhil Reddy", "bowler", "right", "right", "fast_medium"),
    ("Harsh Kapoor", "batter", "left", "none", "none"),
    ("Tarun Bhatia", "bowler", "left", "left", "chinaman"),
    ("Manish Pandey", "batter", "right", "right", "medium"),
    ("Rahul Desai", "all_rounder", "right", "right", "off_break"),
    ("Varun Chopra", "bowler", "right", "right", "fast"),
    ("Pranav Kulkarni", "batter", "right", "none", "none"),
    ("Sahil Khan", "all_rounder", "left", "left", "orthodox"),
    ("Mohit Saxena", "wicketkeeper", "right", "none", "none"),
    ("Naveen Menon", "bowler", "right", "right", "leg_break"),
    ("Ankit Bose", "batter", "left", "none", "none"),
    ("Gaurav Thakur", "bowler", "right", "right", "medium"),
    ("Lakshya Sen", "all_rounder", "right", "right", "fast_medium"),
]

BAT_WEIGHT = {"batter": 34, "wicketkeeper": 28, "all_rounder": 24, "bowler": 8}


def demo_counters(index: int, role: str, fmt: str) -> dict:
    """Believable career figures that also pass the stats form's consistency checks."""
    odi = fmt == "odi"
    innings = 24 + index * 2 + (10 if odi else 0)
    runs = innings * BAT_WEIGHT[role]
    strong_bat = BAT_WEIGHT[role] >= 24
    data = {
        "matches": innings + 2,
        "bat_innings": innings,
        "bat_not_outs": innings // 7,
        "bat_runs": runs,
        "bat_balls": runs * 100 // (88 if odi else 132),
        "bat_highest": min(runs, 40 + index * 4 + (20 if odi else 0)),
        "bat_highest_not_out": index % 3 == 0,
        "bat_fours": runs // 11,
        "bat_sixes": runs // 45,
        "bat_ducks": innings // 10 + 1 if strong_bat else innings // 4,
        "bat_30s": innings // 8 if strong_bat else innings // 15,
        "bat_40s": innings // 10 if strong_bat else 0,
        "bat_50s": innings // 14 if strong_bat else 0,
        "bat_60s": innings // 20 if strong_bat else 0,
        "bat_70s": innings // 30 if strong_bat else 0,
        "bat_80s": innings // 40 if strong_bat else 0,
        "bat_90s": innings // 60 if strong_bat else 0,
        "bat_100s": innings // 80 if strong_bat else 0,
        "field_innings": innings,
        "field_catches": 0 if role == "wicketkeeper" else innings // 4,
        "field_keeper_catches": innings // 2 if role == "wicketkeeper" else 0,
        "field_stumpings": innings // 6 if role == "wicketkeeper" else 0,
        "field_run_outs": innings // 12,
        "field_run_out_assists": innings // 10,
        "field_drops": innings // 15,
        "field_best_innings": 3 if role == "wicketkeeper" else 2,
    }

    bowl_innings = {"bowler": innings, "all_rounder": innings // 2}.get(role, 0)
    if bowl_innings:
        balls = bowl_innings * (40 if odi else 22)
        wickets = bowl_innings * (5 if role == "bowler" else 3) // 4
        best = min(wickets, 4 + index % 3)
        data.update(
            bowl_innings=bowl_innings,
            bowl_balls=balls,
            bowl_runs=balls * (5 if odi else 8) // 6,
            bowl_maidens=bowl_innings // 12,
            bowl_wickets=wickets,
            bowl_best_wkts=best,
            bowl_best_runs=18 + index,
            bowl_best_match_wkts=min(wickets, best + 1),
            bowl_best_match_runs=32 + index,
            bowl_3w=bowl_innings // 6,
            bowl_4w=bowl_innings // 12,
            bowl_5w=bowl_innings // 30,
            bowl_wides=bowl_innings * 2,
            bowl_no_balls=bowl_innings // 3,
            bowl_dots=balls * 4 // 10,
            bowl_hat_tricks=1 if index % 11 == 0 else 0,
        )
    return data


def find_user(identifier: str | None):
    if identifier:
        value = identifier.lower()
        stmt = db.select(User).where(or_(User.username == value, User.email == value))
    else:
        stmt = db.select(User).order_by(User.id)
    return db.session.scalars(stmt).first()


def main() -> None:
    flags = {arg for arg in sys.argv[1:] if arg.startswith("--")}
    names = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    app = create_app()
    with app.app_context():
        user = find_user(names[0] if names else None)
        if user is None:
            sys.exit("No matching account found. Sign in to CricPro once first.")

        demo = db.select(Player).where(Player.owner_id == user.id, Player.notes == DEMO_NOTE)
        existing = db.session.scalars(demo).all()

        if "--clear" in flags:
            for player in existing:
                db.session.delete(player)
            db.session.commit()
            print(f"Removed {len(existing)} demo players for {user.contact}.")
            return

        if existing:
            print(f"{user.contact} already has {len(existing)} demo players. Use --clear first.")
            return

        for index, (name, role, hand, arm, style) in enumerate(DEMO_PLAYERS):
            player = Player(
                owner_id=user.id,
                full_name=name,
                role=role,
                batting_hand=hand,
                bowling_arm=arm,
                bowling_style=style,
                jersey_number=(index * 11) % 97 + 1,
                notes=DEMO_NOTE,
            )
            for fmt in ("t20", "odi"):
                counters = demo_counters(index, role, fmt)
                player.stats.append(
                    PlayerStatsBaseline(owner_id=user.id, format_key=fmt, **counters)
                )
            for k in range(12):
                runs = (index * 7 + k * 13) % 90
                player.innings.append(
                    PlayerInnings(
                        owner_id=user.id,
                        played_on=date.today() - timedelta(days=7 * (12 - k)),
                        format_key="t20",
                        opponent=f"Team {k + 1}",
                        runs=runs,
                        balls=runs * 100 // 135 + 2,
                        fours=runs // 12,
                        sixes=runs // 40,
                        not_out=k % 5 == 4,
                    )
                )
            db.session.add(player)
        db.session.commit()
        print(f"Added {len(DEMO_PLAYERS)} demo players with stats for {user.contact}.")


if __name__ == "__main__":
    main()