from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    device_id: str
    status: str
    attempts: int
    payload_json: dict[str, Any]
    created_at: datetime
    dispatched_at: datetime | None


class JobResultRequest(BaseModel):
    status: Literal["SUCCEEDED", "FAILED"]
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = Field(default=None, max_length=2000)
