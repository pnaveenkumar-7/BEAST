from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.notifications.schemas import (
    FcmTokenCreate,
    FcmTokenResponse,
    NotificationConfigResponse,
    NotificationResponse,
    PushSubscriptionCreate,
    PushSubscriptionResponse,
    UnreadCountResponse,
)
from app.notifications.service import (
    delete_notification,
    delete_subscription,
    get_notification_config,
    list_fcm_tokens,
    list_notifications,
    list_subscriptions,
    mark_all_notifications_read,
    mark_notification_read,
    register_fcm_token,
    register_subscription,
    revoke_fcm_token,
    unread_count,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/config", response_model=NotificationConfigResponse)
def notification_config(
    _: User = Depends(get_current_user),
) -> NotificationConfigResponse:
    return get_notification_config()


@router.get("/unread-count", response_model=UnreadCountResponse)
def notification_unread_count(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnreadCountResponse:
    return unread_count(db, owner.id)


@router.get("/subscriptions", response_model=list[PushSubscriptionResponse])
def get_subscriptions(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PushSubscriptionResponse]:
    return list_subscriptions(db, owner.id)


@router.post(
    "/subscriptions",
    response_model=PushSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_subscription(
    payload: PushSubscriptionCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PushSubscriptionResponse:
    return register_subscription(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@router.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_subscription(
    subscription_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_subscription(
        db,
        owner.id,
        subscription_id,
        correlation_id=request.state.correlation_id,
    )


@router.get("/fcm-tokens", response_model=list[FcmTokenResponse])
def get_fcm_tokens(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FcmTokenResponse]:
    return list_fcm_tokens(db, owner.id)


@router.post(
    "/fcm-tokens",
    response_model=FcmTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_fcm_token(
    payload: FcmTokenCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FcmTokenResponse:
    return register_fcm_token(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@router.delete("/fcm-tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_fcm_token(
    token_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    revoke_fcm_token(
        db,
        owner.id,
        token_id,
        correlation_id=request.state.correlation_id,
    )


@router.post("/read-all")
def read_all_notifications(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return {"updated": mark_all_notifications_read(db, owner.id)}


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_notification(
    notification_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    mark_notification_read(db, owner.id, notification_id)


@router.get("", response_model=list[NotificationResponse])
def get_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    return list_notifications(db, owner.id, unread_only=unread_only, limit=limit)


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_notification(
    notification_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_notification(db, owner.id, notification_id)
