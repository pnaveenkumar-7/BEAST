from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.schemas import TaskPlan

WorkflowCondition = Literal["ALWAYS", "ON_SUCCESS", "ON_FAILURE"]


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    plan: TaskPlan
    interval_seconds: int = Field(default=3600, ge=60, le=604800)
    max_runs: int = Field(default=10, ge=1, le=1000)
    max_retries: int = Field(default=1, ge=0, le=3)
    condition: WorkflowCondition = "ALWAYS"
    auto_dispatch: bool = False
    start_at: datetime | None = None


class WorkflowRunResponse(BaseModel):
    id: str
    workflow_id: str
    task_id: str | None
    run_number: int
    status: str
    correlation_id: str
    created_at: datetime
    completed_at: datetime | None


class WorkflowResponse(BaseModel):
    id: str
    name: str
    enabled: bool
    interval_seconds: int
    condition: WorkflowCondition
    max_runs: int
    max_retries: int
    run_count: int
    last_status: str | None
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime


class WorkflowTemplate(BaseModel):
    schema_version: int = 1
    name: str = Field(min_length=1, max_length=120)
    plan: TaskPlan
    condition: WorkflowCondition
    max_runs: int = Field(ge=1, le=1000)
    max_retries: int = Field(ge=0, le=3)
    auto_dispatch: bool
