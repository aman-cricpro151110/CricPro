"""CricPro configuration."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Where the SQLite DB and secret key live. Set CRICPRO_DATA_DIR in .env
# to keep them outside OneDrive-synced folders.
DATA_DIR = Path(os.environ.get("CRICPRO_DATA_DIR") or BASE_DIR / "instance")


class Config:
    BASE_DIR = BASE_DIR
    DATA_DIR = DATA_DIR

    SQLALCHEMY_DATABASE_URI = f"sqlite:///{(DATA_DIR / 'cricpro.db').as_posix()}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Sessions and cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False  # True when served over HTTPS
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=30)

    # CSRF token lifetime: 8 hours, so a scorer's tab can stay open all match
    WTF_CSRF_TIME_LIMIT = 8 * 60 * 60

    # Rate limiting (in-memory is fine for a local app)
    RATELIMIT_STORAGE_URI = "memory://"

    # Google OAuth (used from Step 3)
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")

    MAX_CONTENT_LENGTH = 4 * 1024 * 1024


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key"
    RATELIMIT_ENABLED = False


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}