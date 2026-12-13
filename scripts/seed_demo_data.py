"""Add demo players so you can try the Players page.

Run from the project root:
    python -m scripts.seed_demo_data              first account in the database
    python -m scripts.seed_demo_data rohan_v      a username or email
    python -m scripts.seed_demo_data --clear      remove the demo players again
"""
import sys

from sqlalchemy import or_

from app import create_app
from app.extensions import db
from app.models import Player, User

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
            print(f"{user.contact} already has {len(existing)} demo players.")
            return

        for name, role, hand, arm, style in DEMO_PLAYERS:
            db.session.add(
                Player(
                    owner_id=user.id,
                    full_name=name,
                    role=role,
                    batting_hand=hand,
                    bowling_arm=arm,
                    bowling_style=style,
                    notes=DEMO_NOTE,
                )
            )
        db.session.commit()
        print(f"Added {len(DEMO_PLAYERS)} demo players for {user.contact}.")


if __name__ == "__main__":
    main()