from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_aware(value: datetime) -> datetime:
    """Normalize datetimes loaded from SQLite, which drops timezone info."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value
