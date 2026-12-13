"""Authentication routes: Google sign-in, username/password, signup and logout."""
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
from app.services.auth_service import (
    AuthError,
    ValidationError,
    authenticate_local,
    find_or_create_user,
    record_audit,
    register_local_user,
)
from app.utils.security import is_safe_redirect_url

bp = Blueprint("auth", __name__)


def _finish_login(user, message: str, next_url: str | None = None):
    """Start a fresh session (prevents session fixation) and redirect."""
    session.clear()
    login_user(user, remember=True)
    session.permanent = True
    flash(message, "success")
    if is_safe_redirect_url(next_url):
        return redirect(next_url)
    return redirect(url_for("dashboard.index"))


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    """Sign in with a username and password (or choose Google)."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    next_url = request.values.get("next")
    if not is_safe_redirect_url(next_url):
        next_url = None

    if request.method == "POST":
        username = request.form.get("username", "")
        try:
            user = authenticate_local(
                username, request.form.get("password", ""), ip_address=request.remote_addr
            )
        except AuthError as exc:
            return (
                render_template(
                    "auth/login.html", next_url=next_url, username=username, error=str(exc)
                ),
                401,
            )
        return _finish_login(user, f"Welcome back, {user.name}.", next_url)

    return render_template("auth/login.html", next_url=next_url, username="", error=None)


@bp.route("/signup", methods=["GET", "POST"])
@limiter.limit("20 per hour", methods=["POST"])
def signup():
    """Create a username/password account."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = {"full_name": "", "username": ""}
    if request.method == "POST":
        form = {
            "full_name": request.form.get("full_name", "").strip(),
            "username": request.form.get("username", "").strip(),
        }
        try:
            user = register_local_user(
                form["full_name"],
                form["username"],
                request.form.get("password", ""),
                request.form.get("confirm", ""),
                ip_address=request.remote_addr,
            )
        except ValidationError as exc:
            return render_template("auth/signup.html", form=form, errors=exc.errors), 400
        return _finish_login(user, f"Welcome to CricPro, {user.name}!")

    return render_template("auth/signup.html", form=form, errors={})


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

    next_url = session.pop("login_next", None)
    message = f"Welcome, {user.name}!" if created else f"Welcome back, {user.name}."
    return _finish_login(user, message, next_url)


@bp.post("/logout")
@login_required
def logout():
    """Logout is a POST (with CSRF token) so a stray link cannot sign you out."""
    record_audit("logout", user_id=current_user.id, ip_address=request.remote_addr)
    logout_user()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))