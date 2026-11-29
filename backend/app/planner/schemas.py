from typing import Any

from pydantic import BaseModel

from app.domain.schemas import TaskPlan


class PlanProposal(BaseModel):
    message: str
    plan: TaskPlan | None = None
    preview_operations: list[dict[str, Any]] = []
    warnings: list[str] = []
    memory_hits: list[dict[str, Any]] = []
    document_hits: list[dict[str, Any]] = []
