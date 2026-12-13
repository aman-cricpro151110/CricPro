"""Authentication routes: Google sign-in, callback and logout."""
import requests
from authlib.integrations.flask_client import OAuthError
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import limiter, oauth
from app.services.auth_service import AuthError, find_or_create_user, record_audit
from app.utils.security import is_safe_redirect_url

bp = Blueprint("auth", __name__)


@bp.get("/login")
def login():
    """Login page with the 'Sign in with Google' button."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return render_template("auth/login.html", next_url=request.args.get("next"))


@bp.get("/google/login")
@limiter.limit("10 per minute")
def google_login():
    """Send the browser to Google. Authlib stores state, nonce and PKCE in the session."""
    if not current_app.config["GOOGLE_CLIENT_ID"] or not current_app.config["GOOGLE_CLIENT_SECRET"]:
        flash("Google sign-in is not configured. Add the keys to your .env file.", "error")
        return redirect(url_for("auth.login"))

    next_url = request.args.get("next")
    if is_safe_redirect_url(next_url):
        session["login_next"] = next_url

    redirect_uri = url_for("auth.google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@bp.get("/google/callback")
@limiter.limit("10 per minute")
def google_callback():
    """Google sends the user back here. Verify, find or create the user, start a session."""
    ip = request.remote_addr

    try:
        token = oauth.google.authorize_access_token()
    except (OAuthError, requests.RequestException) as exc:
        current_app.logger.warning("Google sign-in failed: %s", exc)
        record_audit("login_failed", details={"reason": "oauth_error"}, ip_address=ip)
        flash("Google sign-in failed or was cancelled. Please try again.", "error")
        return redirect(url_for("auth.login"))

    try:
        user, created = find_or_create_user(token.get("userinfo") or {}, ip_address=ip)
    except AuthError as exc:
        flash(str(exc), "error")
        return redirect(url_for("auth.login"))

    # Fresh session after login (prevents session fixation)
    next_url = session.pop("login_next", None)
    session.clear()
    login_user(user, remember=True)
    session.permanent = True

    flash(f"Welcome, {user.name}!" if created else f"Welcome back, {user.name}.", "success")
    if is_safe_redirect_url(next_url):
        return redirect(next_url)
    return redirect(url_for("dashboard.index"))


@bp.post("/logout")
@login_required
def logout():
    """Logout is a POST (with CSRF token) so a stray link cannot sign you out."""
    record_audit("logout", user_id=current_user.id, ip_address=request.remote_addr)
    logout_user()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))