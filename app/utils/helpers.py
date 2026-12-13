"""Small shared helpers."""
from datetime import UTC, datetime


def utcnow() -> datetime:
    """Current UTC time (timezone-aware)."""
    return datetime.now(UTC)