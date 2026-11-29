from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.schemas import SessionResponse, UserResponse
from app.core.clock import utcnow
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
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


def list_sessions(db: Session, user_id: str, current_token_hash: str) -> list[SessionResponse]:
    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user_id)
        .order_by(UserSession.created_at.desc())
    )
    return [
        SessionResponse(
            id=session.id,
            created_at=session.created_at,
            expires_at=session.expires_at,
            revoked_at=session.revoked_at,
            current=session.token_hash == current_token_hash,
        )
        for session in sessions
    ]


def revoke_session_by_id(
    db: Session,
    user_id: str,
    session_id: str,
    correlation_id: str,
) -> None:
    session = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
        )
    )
    if session is None:
        raise NotFoundError("Session not found", code="SESSION_NOT_FOUND")
    already_revoked = session.revoked_at is not None
    if not already_revoked:
        session.revoked_at = utcnow()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=user_id,
        device_id=None,
        event_type="SESSION_REVOKED",
        target=session.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"already_revoked": already_revoked},
    )
    db.commit()


def to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        status=user.status,
        created_at=user.created_at,
    )
