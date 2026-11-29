from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.core.errors import NotFoundError, PolicyDeniedError
from app.database.models import User
from app.database.session import get_db
from app.integrations.browser_policy import enforce_browser_policy
from app.integrations.registry import DEFINITIONS, get_definition, is_enabled
from app.integrations.schemas import (
    IntegrationActionResponse,
    IntegrationPreviewRequest,
    IntegrationPreviewResponse,
    IntegrationResponse,
)

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("", response_model=list[IntegrationResponse])
def list_integrations(
    _: User = Depends(get_current_user),
) -> list[IntegrationResponse]:
    return [
        IntegrationResponse(
            id=item.id,
            name=item.name,
            enabled=is_enabled(item.id),
            execution_enabled=False,
            required_scopes=list(item.required_scopes),
            actions=[
                IntegrationActionResponse.model_validate(action)
                for action in item.actions
            ],
        )
        for item in DEFINITIONS
    ]


@router.post(
    "/{provider_id}/preview",
    response_model=IntegrationPreviewResponse,
    status_code=status.HTTP_200_OK,
)
def preview_integration_action(
    provider_id: str,
    payload: IntegrationPreviewRequest,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IntegrationPreviewResponse:
    definition = get_definition(provider_id)
    if definition is None:
        raise NotFoundError("Integration not found", code="INTEGRATION_NOT_FOUND")

    action = next((item for item in definition.actions if item.name == payload.action), None)
    if action is None:
        raise NotFoundError("Integration action not found", code="ACTION_NOT_FOUND")

    if len(payload.payload) > 20:
        raise PolicyDeniedError(
            "Preview payload has too many fields",
            code="PAYLOAD_TOO_LARGE",
        )
    safe_payload = dict(payload.payload)
    if definition.id == "browser":
        browser_policy = enforce_browser_policy(
            payload.payload,
            action=payload.action,
            allowed_domains=get_settings().browser_allowed_domains,
        )
        safe_payload["url"] = browser_policy["url"]
        safe_payload["browser_policy"] = browser_policy

    enabled = is_enabled(definition.id)
    result = IntegrationPreviewResponse(
        provider=definition.id,
        action=action.name,
        enabled=enabled,
        execution_enabled=False,
        required_scope=action.required_scope,
        summary=(
            f"Would perform {action.name} through {definition.name} "
            f"using scope {action.required_scope}. No external call was made."
        ),
        payload=safe_payload,
        warnings=[
            "No external call was made; previews use policy checks only, and no "
            "browser context is opened.",
            "External content is untrusted and cannot bypass policy or approval.",
        ],
    )
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner.id,
        device_id=None,
        event_type="INTEGRATION_PREVIEWED",
        target=f"{definition.id}:{action.name}",
        outcome="SUCCESS",
        correlation_id=request.state.correlation_id,
        details={"enabled": enabled, "execution_enabled": False},
    )
    db.commit()
    return result
