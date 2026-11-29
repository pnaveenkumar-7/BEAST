from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_BASE64URL = r"^[A-Za-z0-9_-]+$"


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    source_id: str | None
    payload: dict[str, Any]
    read_at: datetime | None
    created_at: datetime


class UnreadCountResponse(BaseModel):
    count: int


class NotificationConfigResponse(BaseModel):
    web_push_enabled: bool
    vapid_public_key: str | None
    status: str


class WebPushKeys(BaseModel):
    p256dh: str = Field(min_length=16, max_length=255, pattern=_BASE64URL)
    auth: str = Field(min_length=16, max_length=255, pattern=_BASE64URL)


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(
        min_length=16,
        max_length=2048,
        pattern=r"^https://[^\s]+$",
    )
    keys: WebPushKeys


class PushSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    enabled: bool
