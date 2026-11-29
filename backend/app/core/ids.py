from uuid import uuid4


def new_id() -> str:
    """Return a non-guessable identifier suitable for database primary keys."""
    return str(uuid4())
