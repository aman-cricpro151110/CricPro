"""Landing page, dashboard and profile pages."""
from datetime import datetime

from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import text

from app.extensions import db
from app.models.audit import AuditLog
from app.services import dashboard_service

bp = Blueprint("dashboard", __name__)


def _greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


@bp.get("/")
def landing():
    """Public landing page. Signed-in users go straight to their dashboard."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return render_template("landing.html")


@bp.get("/dashboard")
@login_required
def index():
    # Real counts arrive in Phase 2/3 (Team.scoped(), Player.scoped(), ...).
    totals = dashboard_service.summary()
    stats = [
        {"label": "Matches", "value": 0, "icon": "matches", "tone": "green"},
        {"label": "Teams", "value": 0, "icon": "teams", "tone": "blue"},
        {"label": "Players", "value": totals.players, "icon": "players", "tone": "amber"},
        {"label": "Career runs", "value": totals.runs, "icon": "target", "tone": "red"},
    ]
    actions = [
        {
            "title": "Add a team",
            "text": "Create your squad",
            "icon": "teams",
            "phase": "Phase 2",
        },
        {
            "title": "Add players",
            "text": "Build player profiles",
            "icon": "players",
            "phase": "Ready",
            "url": "url_for(players.new)",
        },
        {
            "title": "New tournament",
            "text": "Leagues and knockouts",
            "icon": "trophy",
            "phase": "Phase 2",
        },
        {
            "title": "Start a match",
            "text": "Toss, XI and live scoring",
            "icon": "matches",
            "phase": "Phase 3",
        },
    ]
    checklist = [
        {
            "title": "Sign in with Google",
            "text": "Your private workspace is ready",
            "done": True,
        },
        {
            "title": "Create your first team",
            "text": "Name it and pick a colour",
            "done": False,
        },
        {
            "title": "Add your players",
            "text": "Roles, batting and bowling style",
            "done": totals.players > 0,
        },
        {
            "title": "Score your first match",
            "text": "Ball by ball, with live stats",
            "done": False,
        },
    ]
    return render_template(
        "dashboard/index.html",
        greeting=_greeting(),
        today=datetime.now().strftime("%A, %d %B %Y"),
        stats=stats,
        actions=actions,
        checklist=checklist,
        done_count=sum(1 for item in checklist if item["done"]),
        top_runs=dashboard_service.top_run_scorers(),
        top_wickets=dashboard_service.top_wicket_takers(),
    )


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