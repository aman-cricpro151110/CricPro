"""Dashboard and profile pages."""
from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required
from sqlalchemy import text

from app.extensions import db
from app.models.audit import AuditLog

bp = Blueprint("dashboard", __name__)


@bp.get("/")
@login_required
def index():
    return render_template("dashboard/index.html")


@bp.get("/profile")
@login_required
def profile():
    """The signed-in user's details and their own recent activity."""
    recent_activity = db.session.scalars(
        db.select(AuditLog)
        .where(AuditLog.user_id == current_user.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(10)
    ).all()
    return render_template("dashboard/profile.html", recent_activity=recent_activity)


@bp.get("/health")
def health():
    """Quick self-check: DB reachable, WAL on, foreign keys on."""
    journal = db.session.execute(text("PRAGMA journal_mode")).scalar()
    fks = db.session.execute(text("PRAGMA foreign_keys")).scalar()
    return jsonify(status="ok", journal_mode=journal, foreign_keys=fks)