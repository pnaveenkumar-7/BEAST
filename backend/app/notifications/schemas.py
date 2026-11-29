from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_BASE64URL = r"^[A-Za-z0-9_-]+$"
_FCM_TOKEN = r"^[A-Za-z0-9._:-]{64,4096}$"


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


class ProviderStatusResponse(BaseModel):
    name: str
    enabled: bool
    detail: str


class NotificationConfigResponse(BaseModel):
    web_push_enabled: bool
    vapid_public_key: str | None
    status: str
    providers: list[ProviderStatusResponse]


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


class FcmTokenCreate(BaseModel):
    token: str = Field(pattern=_FCM_TOKEN)
    device_label: str | None = Field(default=None, max_length=120)


class FcmTokenResponse(BaseModel):
    id: str
    device_label: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime
    last_used_at: datetime | None
