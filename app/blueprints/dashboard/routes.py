"""Dashboard blueprint (placeholder until Step 6)."""
from flask import Blueprint, jsonify
from sqlalchemy import text

from app.extensions import db

bp = Blueprint("dashboard", __name__)


@bp.get("/")
def index():
    return "<h1>CricPro is running 🏏</h1>"


@bp.get("/health")
def health():
    """Quick self-check: DB reachable, WAL on, foreign keys on."""
    journal = db.session.execute(text("PRAGMA journal_mode")).scalar()
    fks = db.session.execute(text("PRAGMA foreign_keys")).scalar()
    return jsonify(status="ok", journal_mode=journal, foreign_keys=fks)