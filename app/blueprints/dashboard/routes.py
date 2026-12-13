"""Dashboard blueprint (placeholder until Step 6)."""
from flask import Blueprint, jsonify, render_template
from flask_login import login_required
from sqlalchemy import text

from app.extensions import db

bp = Blueprint("dashboard", __name__)


@bp.get("/")
@login_required
def index():
    return render_template("dashboard/index.html")


@bp.get("/health")
def health():
    """Quick self-check: DB reachable, WAL on, foreign keys on."""
    journal = db.session.execute(text("PRAGMA journal_mode")).scalar()
    fks = db.session.execute(text("PRAGMA foreign_keys")).scalar()
    return jsonify(status="ok", journal_mode=journal, foreign_keys=fks)