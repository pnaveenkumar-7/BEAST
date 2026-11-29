from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.service import get_user_by_session_token
from app.core.errors import UnauthorizedError
from app.database.models import User
from app.database.session import SessionLocal, get_db

bearer_scheme = HTTPBearer(auto_error=False, description="BEAST owner session token")


def get_session_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Bearer token required")
    return credentials.credentials


def get_current_user(
    request: Request,
    token: str = Depends(get_session_token),
    db: Session = Depends(get_db),
) -> User:
    user = get_user_by_session_token(db, token)
    if user is None:
        raise UnauthorizedError("Invalid or expired session")
    request.state.owner_id = user.id
    return user


def get_db_session() -> Session:
    """Explicit session helper for scripts and tests."""
    return SessionLocal()
