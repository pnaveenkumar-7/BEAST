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


class EnrolmentCodeResponse(BaseModel):
    code: str
    expires_at: datetime


class AgentEnrolRequest(BaseModel):
    code: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=160)
    os: str = Field(default="Windows", min_length=1, max_length=80)
    agent_version: str = Field(default="unknown", min_length=1, max_length=40)
    capabilities: list[str] = Field(default_factory=list, max_length=20)


class AgentEnrolResponse(BaseModel):
    device_id: str
    credential: str


class HeartbeatRequest(BaseModel):
    agent_version: str = Field(default="unknown", min_length=1, max_length=40)
    capabilities: list[str] | None = None
