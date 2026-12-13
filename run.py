"""Entry point: python run.py"""
import os
import sys

from flask_migrate import upgrade

from app import create_app

app = create_app()


def apply_migrations() -> None:
    """Bring the database schema up to date before serving requests."""
    with app.app_context():
        try:
            upgrade()
        except Exception as exc:
            app.logger.exception("Database migration failed")
            sys.exit(f"Database migration failed: {exc}")


if __name__ == "__main__":
    apply_migrations()
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=app.debug,
    )