import hashlib
import json
from collections.abc import Callable
from typing import Any, cast
from urllib.parse import urlparse

from pywebpush import WebPushException, webpush
from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.clock import utcnow
from app.core.config import Settings, get_settings
from app.core.errors import BEASTError, NotFoundError
from app.core.ids import new_id
from app.database.models import FcmToken, Notification, PushSubscription, Reminder
from app.database.session import SessionLocal
from app.notifications.providers import build_provider_statuses
from app.notifications.schemas import (
    FcmTokenCreate,
    FcmTokenResponse,
    NotificationConfigResponse,
    NotificationResponse,
    ProviderStatusResponse,
    PushSubscriptionCreate,
    PushSubscriptionResponse,
    UnreadCountResponse,
)

WORKER_CORRELATION_ID = "notification-worker"
PERMANENT_PUSH_ERRORS = {"WEBPUSH_HTTP_404", "WEBPUSH_HTTP_410"}


def _vapid_config(settings: Settings | None = None) -> tuple[str, str, str] | None:
    current = settings or get_settings()
    private_key = (
        current.vapid_private_key.get_secret_value().strip()
        if current.vapid_private_key
        else ""
    )
    public_key = (current.vapid_public_key or "").strip()
    subject = (current.vapid_subject or "").strip()
    if not all((private_key, public_key, subject)):
        return None
    return public_key, private_key, subject


def get_notification_config() -> NotificationConfigResponse:
    settings = get_settings()
    config = _vapid_config(settings)
    fcm_configured = bool(
        (settings.fcm_project_id or "").strip()
        and (settings.fcm_service_account_path or "").strip()
    )
    statuses = build_provider_statuses(
        web_push_configured=config is not None,
        fcm_configured=fcm_configured,
    )
    return NotificationConfigResponse(
        web_push_enabled=config is not None,
        vapid_public_key=config[0] if config else None,
        status="configured" if config else "not_configured",
        providers=[
            ProviderStatusResponse(
                name=status.name, enabled=status.enabled, detail=status.detail
            )
            for status in statuses
        ],
    )


def _endpoint_host(endpoint: str) -> str:
    return urlparse(endpoint).hostname or "unknown"


def _endpoint_allowed(endpoint: str, settings: Settings) -> bool:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower().rstrip(".")
    for allowed in settings.web_push_allowed_hosts:
        normalized = allowed.strip().lower().rstrip(".")
        if normalized and (host == normalized or host.endswith(f".{normalized}")):
            return True
    return False


def register_subscription(
    db: Session,
    owner_id: str,
    payload: PushSubscriptionCreate,
    *,
    correlation_id: str,
) -> PushSubscriptionResponse:
    settings = get_settings()
    if not _endpoint_allowed(payload.endpoint, settings):
        raise BEASTError(
            "Push endpoint is not an allowed HTTPS push service",
            code="PUSH_ENDPOINT_NOT_ALLOWED",
            status_code=422,
        )

    existing = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint)
    )
    if existing is not None and existing.owner_id != owner_id:
        raise BEASTError(
            "Push endpoint is already registered",
            code="PUSH_ENDPOINT_CONFLICT",
            status_code=409,
        )

    if existing is not None:
        subscription = existing
        subscription.p256dh_key = payload.keys.p256dh
        subscription.auth_secret = payload.keys.auth
        subscription.enabled = True
    else:
        subscription = PushSubscription(
            id=new_id(),
            owner_id=owner_id,
            endpoint=payload.endpoint,
            p256dh_key=payload.keys.p256dh,
            auth_secret=payload.keys.auth,
            enabled=True,
        )
        db.add(subscription)
    db.flush()

    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="PUSH_SUBSCRIPTION_SAVED",
        target=subscription.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"host": _endpoint_host(payload.endpoint)},
    )
    db.commit()
    db.refresh(subscription)
    return PushSubscriptionResponse.model_validate(subscription)


def list_subscriptions(db: Session, owner_id: str) -> list[PushSubscriptionResponse]:
    subscriptions = db.scalars(
        select(PushSubscription)
        .where(PushSubscription.owner_id == owner_id)
        .order_by(PushSubscription.created_at.desc())
    )
    return [PushSubscriptionResponse.model_validate(item) for item in subscriptions]


def delete_subscription(
    db: Session,
    owner_id: str,
    subscription_id: str,
    *,
    correlation_id: str,
) -> None:
    subscription = db.scalar(
        select(PushSubscription).where(
            PushSubscription.id == subscription_id,
            PushSubscription.owner_id == owner_id,
        )
    )
    if subscription is None:
        raise NotFoundError("Push subscription not found", code="SUBSCRIPTION_NOT_FOUND")
    db.delete(subscription)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="PUSH_SUBSCRIPTION_REMOVED",
        target=subscription_id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
    )
    db.commit()


def _fcm_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _fcm_label(value: str | None) -> str | None:
    normalized = (value or "").strip()
    return normalized or None


def register_fcm_token(
    db: Session,
    owner_id: str,
    payload: FcmTokenCreate,
    *,
    correlation_id: str,
) -> FcmTokenResponse:
    token_hash = _fcm_token_hash(payload.token)
    existing = db.scalar(select(FcmToken).where(FcmToken.token_hash == token_hash))
    if existing is not None and existing.owner_id != owner_id:
        raise BEASTError(
            "FCM token is registered to another owner",
            code="FCM_TOKEN_CONFLICT",
            status_code=409,
        )

    refreshed = existing is not None
    if existing is None:
        record = FcmToken(
            id=new_id(),
            owner_id=owner_id,
            token_hash=token_hash,
            token=payload.token,
            device_label=_fcm_label(payload.device_label),
            enabled=True,
        )
        db.add(record)
    else:
        record = existing
        record.token = payload.token
        record.device_label = _fcm_label(payload.device_label)
        record.enabled = True
        record.updated_at = utcnow()
    db.flush()

    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="FCM_TOKEN_SAVED",
        target=record.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"refreshed": refreshed, "device_label": record.device_label},
    )
    db.commit()
    db.refresh(record)
    return FcmTokenResponse(
        id=record.id,
        device_label=record.device_label,
        enabled=record.enabled,
        created_at=record.created_at,
        updated_at=record.updated_at,
        last_used_at=record.last_used_at,
    )


def list_fcm_tokens(db: Session, owner_id: str) -> list[FcmTokenResponse]:
    tokens = db.scalars(
        select(FcmToken)
        .where(FcmToken.owner_id == owner_id)
        .order_by(FcmToken.updated_at.desc())
    )
    return [
        FcmTokenResponse(
            id=token.id,
            device_label=token.device_label,
            enabled=token.enabled,
            created_at=token.created_at,
            updated_at=token.updated_at,
            last_used_at=token.last_used_at,
        )
        for token in tokens
    ]


def revoke_fcm_token(
    db: Session,
    owner_id: str,
    token_id: str,
    *,
    correlation_id: str,
) -> None:
    token = db.scalar(
        select(FcmToken).where(FcmToken.id == token_id, FcmToken.owner_id == owner_id)
    )
    if token is None:
        raise NotFoundError("FCM token not found", code="FCM_TOKEN_NOT_FOUND")
    db.delete(token)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="FCM_TOKEN_REVOKED",
        target=token.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"device_label": token.device_label},
    )
    db.commit()


def list_notifications(
    db: Session,
    owner_id: str,
    *,
    unread_only: bool = False,
    limit: int = 50,
) -> list[NotificationResponse]:
    statement = select(Notification).where(Notification.owner_id == owner_id)
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    notifications = db.scalars(
        statement.order_by(Notification.created_at.desc()).limit(limit)
    )
    return [NotificationResponse.model_validate(item) for item in notifications]


def unread_count(db: Session, owner_id: str) -> UnreadCountResponse:
    count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.owner_id == owner_id, Notification.read_at.is_(None))
    )
    return UnreadCountResponse(count=int(count or 0))


def _get_notification(db: Session, owner_id: str, notification_id: str) -> Notification:
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.owner_id == owner_id,
        )
    )
    if notification is None:
        raise NotFoundError("Notification not found", code="NOTIFICATION_NOT_FOUND")
    return notification


def mark_notification_read(db: Session, owner_id: str, notification_id: str) -> None:
    notification = _get_notification(db, owner_id, notification_id)
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.commit()


def mark_all_notifications_read(db: Session, owner_id: str) -> int:
    result = cast(
        CursorResult[Any],
        db.execute(
            update(Notification)
            .where(Notification.owner_id == owner_id, Notification.read_at.is_(None))
            .values(read_at=utcnow())
        ),
    )
    db.commit()
    return int(result.rowcount or 0)


def delete_notification(db: Session, owner_id: str, notification_id: str) -> None:
    notification = _get_notification(db, owner_id, notification_id)
    db.delete(notification)
    db.commit()


def queue_notification(
    db: Session,
    owner_id: str,
    *,
    type: str,
    payload: dict[str, Any],
    source_id: str | None = None,
) -> Notification:
    """Add a notification to the caller's transaction without committing it."""
    notification = Notification(
        id=new_id(),
        owner_id=owner_id,
        type=type[:80],
        source_id=source_id,
        payload=payload,
        push_status="PENDING",
    )
    db.add(notification)
    db.flush()
    return notification


def dispatch_due_reminders(db: Session, *, limit: int = 50) -> int:
    reminders = list(
        db.scalars(
            select(Reminder).where(
                Reminder.status == "PENDING",
                Reminder.notified_at.is_(None),
                Reminder.due_at <= utcnow(),
            )
            .order_by(Reminder.due_at)
            .limit(limit)
        )
    )
    for reminder in reminders:
        queue_notification(
            db,
            reminder.owner_id,
            type="REMINDER_DUE",
            payload={
                "title": reminder.title[:200],
                "body": (reminder.body or "")[:500],
                "url": "/dashboard",
            },
            source_id=reminder.id,
        )
        reminder.notified_at = utcnow()
        record_audit(
            db,
            actor_type="SERVER",
            actor_id=reminder.owner_id,
            device_id=None,
            event_type="REMINDER_DUE_NOTIFIED",
            target=reminder.id,
            outcome="SUCCESS",
            correlation_id=WORKER_CORRELATION_ID,
        )
    if reminders:
        db.commit()
    return len(reminders)


def _push_payload(notification: Notification) -> str:
    payload = notification.payload if isinstance(notification.payload, dict) else {}
    title = str(payload.get("title") or "BEAST")[:200]
    body = str(payload.get("body") or "")[:500]
    url = payload.get("url")
    if not isinstance(url, str) or not url.startswith("/") or url.startswith("//"):
        url = "/dashboard"
    return json.dumps(
        {
            "title": title,
            "body": body,
            "url": url,
            "data": {"url": url},
            "tag": f"beast-{notification.type}-{notification.source_id or notification.id}"[:100],
        },
        ensure_ascii=False,
    )


def _error_code(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    status_code = getattr(response, "status_code", None)
    if isinstance(status_code, int):
        return f"WEBPUSH_HTTP_{status_code}"
    return type(exc).__name__[:80]


def dispatch_pending_notifications(db: Session, *, limit: int = 25) -> dict[str, int]:
    pending = list(
        db.scalars(
            select(Notification)
            .where(Notification.push_status == "PENDING")
            .order_by(Notification.created_at)
            .limit(limit)
        )
    )
    settings = get_settings()
    config = _vapid_config(settings)
    if config is None:
        if pending:
            db.execute(
                update(Notification)
                .where(Notification.push_status == "PENDING")
                .values(push_status="NOT_APPLICABLE")
            )
            db.commit()
        return {"attempted": 0, "delivered": 0, "failed": 0, "skipped": len(pending)}

    _, private_key, subject = config
    attempted = 0
    delivered = 0
    failed = 0
    for notification in pending:
        subscriptions = list(
            db.scalars(
                select(PushSubscription).where(
                    PushSubscription.owner_id == notification.owner_id,
                    PushSubscription.enabled.is_(True),
                )
            )
        )
        if not subscriptions:
            notification.push_status = "NOT_APPLICABLE"
            continue

        data = _push_payload(notification)
        errors: list[str] = []
        successes = 0
        for subscription in subscriptions:
            attempted += 1
            subscription_info = {
                "endpoint": subscription.endpoint,
                "keys": {
                    "p256dh": subscription.p256dh_key,
                    "auth": subscription.auth_secret,
                },
            }
            try:
                webpush(
                    subscription_info=subscription_info,
                    data=data,
                    vapid_private_key=private_key,
                    vapid_claims={"sub": subject},
                    timeout=10,
                )
            except WebPushException as exc:
                error_code = _error_code(exc)
                errors.append(error_code)
                if error_code in PERMANENT_PUSH_ERRORS:
                    subscription.enabled = False
            except Exception as exc:  # noqa: BLE001 - one bad subscription must not stop the batch
                errors.append(_error_code(exc))
            else:
                successes += 1
                subscription.last_used_at = utcnow()

        if successes:
            delivered += 1
            notification.push_status = "DELIVERED"
            notification.delivered_at = utcnow()
            notification.delivery_error = None
        else:
            failed += 1
            notification.push_status = "FAILED"
            notification.delivery_error = (
                ",".join(sorted(set(errors)))[:80] or "WEBPUSH_FAILED"
            )
        record_audit(
            db,
            actor_type="SERVER",
            actor_id=notification.owner_id,
            device_id=None,
            event_type="NOTIFICATION_PUSH_ATTEMPT",
            target=notification.id,
            outcome="SUCCESS" if successes else "FAILURE",
            correlation_id=WORKER_CORRELATION_ID,
            details={
                "subscriptions": len(subscriptions),
                "delivered": successes,
                "providers": [
                    status.name
                    for status in build_provider_statuses(
                        web_push_configured=config is not None,
                        fcm_configured=bool(
                            (settings.fcm_project_id or "").strip()
                            and (settings.fcm_service_account_path or "").strip()
                        ),
                    )
                    if status.enabled
                ],
            },
        )
    if pending:
        db.commit()
    return {"attempted": attempted, "delivered": delivered, "failed": failed}


def run_notification_cycle(
    session_factory: Callable[[], Session] = SessionLocal,
) -> dict[str, int]:
    with session_factory() as db:
        reminder_count = dispatch_due_reminders(db)
        delivery_counts = dispatch_pending_notifications(db)
    return {"due_reminders": reminder_count, **delivery_counts}
