"""CricPro application factory."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask

from app.extensions import csrf, db, limiter, login_manager, migrate, oauth
from app.utils.security import apply_security_headers, load_or_create_secret_key
from config import CONFIG_MAP

GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.environ.get("CRICPRO_ENV", "development")
    config_class = CONFIG_MAP[config_name]

    app = Flask(__name__, instance_path=str(config_class.DATA_DIR))
    app.config.from_object(config_class)

    @app.url_defaults
    def _cache_bust_static(endpoint, values):
        """Append the file's modified time to static URLs so browsers never use a stale copy."""
        filename = values.get("filename")
        if endpoint == "static" and filename and "v" not in values:
            try:
                values["v"] = int((Path(app.static_folder) / filename).stat().st_mtime)
            except OSError:
                pass

    # Data folder and secret key
    config_class.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_or_create_secret_key(config_class.DATA_DIR)

    # Extensions (render_as_batch lets SQLite handle ALTER TABLE changes)
    db.init_app(app)
    migrate.init_app(
        app,
        db,
        directory=str(app.config["BASE_DIR"] / "migrations"),
        render_as_batch=True,
    )
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    _init_oauth(app)

    # Register models so Alembic can see them
    from app import models  # noqa: F401

    # Blueprints
    from app.blueprints.auth.routes import bp as auth_bp
    from app.blueprints.dashboard.routes import bp as dashboard_bp
    from app.blueprints.players.routes import bp as players_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(players_bp)

    # Security headers on every response
    app.after_request(apply_security_headers)

    _configure_logging(app)
    return app


def _init_oauth(app: Flask) -> None:
    """Register Google as an OpenID Connect provider (PKCE enabled)."""
    oauth.init_app(app)
    oauth.register(
        name="google",
        client_id=app.config["GOOGLE_CLIENT_ID"],
        client_secret=app.config["GOOGLE_CLIENT_SECRET"],
        server_metadata_url=GOOGLE_METADATA_URL,
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )


def _configure_logging(app: Flask) -> None:
    if app.testing:
        return
    log_file = app.config["DATA_DIR"] / "cricpro.log"
    handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)