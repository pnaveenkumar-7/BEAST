from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.schemas import UserResponse
from app.core.clock import utcnow
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.database.models import User, UserSession


def normalize_username(username: str) -> str:
    return username.strip().lower()


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == normalize_username(username)))


def create_user(db: Session, username: str, password: str) -> User:
    normalized = normalize_username(username)
    if not normalized:
        raise ValueError("Username cannot be empty")
    if get_user_by_username(db, normalized):
        raise ConflictError("Username already exists", code="USERNAME_EXISTS")

    user = User(username=normalized, password_hash=hash_password(password), status="ACTIVE")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, username: str, password: str) -> User:
    user = get_user_by_username(db, username)
    if user is None or user.status != "ACTIVE" or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid username or password")
    return user


def create_session(db: Session, user_id: str, ttl_minutes: int) -> tuple[str, datetime]:
    token, token_hash = generate_session_token()
    expires_at = utcnow() + timedelta(minutes=ttl_minutes)
    session = UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    db.add(session)
    db.commit()
    db.refresh(session)
    return token, expires_at


def get_user_by_session_token(db: Session, token: str) -> User | None:
    token_hash = hash_session_token(token)
    return db.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
            User.status == "ACTIVE",
        )
    )


def revoke_session(db: Session, token: str) -> None:
    token_hash = hash_session_token(token)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if session is not None:
        session.revoked_at = utcnow()
        db.commit()


def to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        status=user.status,
        created_at=user.created_at,
    )
