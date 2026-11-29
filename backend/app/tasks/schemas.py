from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.enums import TaskStatus, ToolRisk
from app.domain.schemas import TaskPlan


class TaskCreateRequest(BaseModel):
    request_text: str | None = Field(default=None, max_length=4000)
    plan: TaskPlan
    idempotency_key: str | None = Field(default=None, max_length=120)


class TaskStepResponse(BaseModel):
    id: str
    step_no: int
    tool_name: str
    status: str
    result_json: dict[str, Any] | None


class ApprovalResponse(BaseModel):
    id: str
    decision: str
    plan_hash: str
    approver_id: str
    expires_at: datetime
    decided_at: datetime


class TaskResponse(BaseModel):
    id: str
    target_device_id: str | None
    status: TaskStatus
    risk: ToolRisk
    requires_approval: bool
    plan_hash: str
    created_at: datetime
    updated_at: datetime


class TaskDetailResponse(TaskResponse):
    request_text: str | None
    plan_json: dict[str, Any] | None
    result_json: dict[str, Any] | None
    steps: list[TaskStepResponse]
    approvals: list[ApprovalResponse]


class TaskDispatchResponse(BaseModel):
    task_id: str
    job_id: str
    status: str


class TaskReconciliationResponse(BaseModel):
    task_id: str
    previous_status: str
    status: str
    action: str
    details: dict[str, Any]


class ApprovalDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    expires_in_minutes: int = Field(default=5, ge=1, le=60)
