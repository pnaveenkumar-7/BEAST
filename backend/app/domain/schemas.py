from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.enums import ToolRisk


class PlanStep(BaseModel):
    tool: str = Field(min_length=1, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)


class TaskPlan(BaseModel):
    target_device_id: str = Field(min_length=1, max_length=36)
    steps: list[PlanStep] = Field(min_length=1, max_length=100)
    risk: ToolRisk
    requires_approval: bool = False
    plan_version: int = Field(default=1, ge=1)


class ApprovalRecord(BaseModel):
    plan_hash: str = Field(min_length=64, max_length=64)
    decision: Literal["APPROVED"]
    approver_id: str = Field(min_length=1, max_length=36)
    expires_at: datetime
