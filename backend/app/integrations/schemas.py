from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IntegrationActionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    required_scope: str
    description: str


class IntegrationResponse(BaseModel):
    id: str
    name: str
    enabled: bool
    execution_enabled: bool
    required_scopes: list[str]
    actions: list[IntegrationActionResponse]


class IntegrationPreviewRequest(BaseModel):
    action: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)


class IntegrationPreviewResponse(BaseModel):
    provider: str
    action: str
    enabled: bool
    execution_enabled: bool
    required_scope: str
    summary: str
    payload: dict[str, Any]
    requires_approval: bool = True
    warnings: list[str]
