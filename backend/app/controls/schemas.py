from datetime import datetime

from pydantic import BaseModel, Field


class ControlStateResponse(BaseModel):
    automation_paused: bool
    disabled_tool_categories: list[str]
    available_categories: list[str]
    updated_at: datetime
    updated_by: str | None


class ControlStateUpdate(BaseModel):
    automation_paused: bool | None = None
    disabled_tool_categories: list[str] | None = Field(default=None, max_length=20)
