from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    os: str = Field(default="Windows", min_length=1, max_length=80)


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    os: str
    status: str
    agent_version: str | None
    last_seen_at: datetime | None
    created_at: datetime


class RootCreate(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    path: str = Field(min_length=1)
    permissions: str = Field(default="files.read", min_length=1, max_length=80)


class RootResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    canonical_path: str
    permissions: str
    enabled: bool
