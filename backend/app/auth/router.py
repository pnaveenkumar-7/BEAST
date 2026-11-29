from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, get_session_token
from app.auth.schemas import LoginRequest, LoginResponse, UserResponse
from app.auth.service import (
    authenticate_user,
    create_session,
    revoke_session,
    to_user_response,
)
from app.core.config import get_settings
from app.core.errors import BEASTError
from app.core.rate_limit import login_rate_limiter
from app.database.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> LoginResponse:
    client_host = request.client.host if request.client else "unknown"
    if not login_rate_limiter.allow(f"login:{client_host}", limit=20, window_seconds=60):
        raise BEASTError(
            "Too many login attempts",
            code="RATE_LIMITED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    settings = get_settings()
    user = authenticate_user(db, payload.username, payload.password)
    token, expires_at = create_session(
        db,
        user_id=user.id,
        ttl_minutes=settings.access_token_ttl_minutes,
    )
    return LoginResponse(access_token=token, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    token: str = Depends(get_session_token),
    _: object = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    revoke_session(db, token)


@router.get("/me", response_model=UserResponse)
def me(user: object = Depends(get_current_user)) -> UserResponse:
    return to_user_response(user)  # type: ignore[arg-type]
