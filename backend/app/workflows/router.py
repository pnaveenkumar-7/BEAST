from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.workflows.schemas import WorkflowCreate, WorkflowResponse, WorkflowRunResponse
from app.workflows.service import (
    create_workflow,
    delete_workflow,
    get_workflow,
    list_runs,
    list_workflows,
    set_workflow_enabled,
    to_response,
)

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.post("", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
def add_workflow(
    payload: WorkflowCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    return create_workflow(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@router.get("", response_model=list[WorkflowResponse])
def get_workflows(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkflowResponse]:
    return list_workflows(db, owner.id)


@router.get("/{workflow_id}", response_model=WorkflowResponse)
def read_workflow(
    workflow_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    return to_response(db, get_workflow(db, owner.id, workflow_id))


@router.get("/{workflow_id}/runs", response_model=list[WorkflowRunResponse])
def get_workflow_runs(
    workflow_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkflowRunResponse]:
    return list_runs(db, owner.id, workflow_id, limit=limit)


@router.post("/{workflow_id}/enable", response_model=WorkflowResponse)
def enable_workflow(
    workflow_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    return set_workflow_enabled(
        db,
        owner.id,
        workflow_id,
        enabled=True,
        correlation_id=request.state.correlation_id,
    )


@router.post("/{workflow_id}/disable", response_model=WorkflowResponse)
def disable_workflow(
    workflow_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    return set_workflow_enabled(
        db,
        owner.id,
        workflow_id,
        enabled=False,
        correlation_id=request.state.correlation_id,
    )


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_workflow(
    workflow_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_workflow(
        db,
        owner.id,
        workflow_id,
        correlation_id=request.state.correlation_id,
    )
