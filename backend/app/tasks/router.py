import json

from fastapi import APIRouter, Depends, Header, Request, Response, status
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.dependencies import get_current_user
from app.core.errors import BEASTError
from app.database.models import User
from app.database.session import get_db
from app.jobs.service import dispatch_task
from app.tasks.reconciliation import reconcile_task
from app.tasks.schemas import (
    ApprovalDecision,
    TaskCreateRequest,
    TaskDetailResponse,
    TaskDispatchResponse,
    TaskReconciliationResponse,
    TaskResponse,
)
from app.tasks.service import (
    cancel_task,
    create_task,
    decide_task,
    execute_local_task,
    get_task,
    list_tasks,
    to_detail_response,
    to_response,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_new_task(
    payload: TaskCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    key = idempotency_key or payload.idempotency_key
    task = create_task(
        db,
        owner.id,
        request_text=payload.request_text,
        plan=payload.plan,
        correlation_id=request.state.correlation_id,
        idempotency_key=key,
    )
    return to_response(task)


@router.get("", response_model=list[TaskResponse])
def get_tasks(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    return [to_response(task) for task in list_tasks(db, owner.id)]


@router.get("/{task_id}", response_model=TaskDetailResponse)
def get_task_details(
    task_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskDetailResponse:
    return to_detail_response(get_task(db, owner.id, task_id))


@router.get("/{task_id}/result")
def download_task_result(
    task_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    task = get_task(db, owner.id, task_id)
    if not isinstance(task.result_json, dict):
        raise BEASTError(
            "Task result is not ready",
            code="TASK_RESULT_NOT_READY",
            status_code=status.HTTP_409_CONFLICT,
        )
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner.id,
        device_id=task.target_device_id,
        event_type="TASK_RESULT_DOWNLOADED",
        target=task.id,
        outcome="SUCCESS",
        correlation_id=request.state.correlation_id,
        details={"format": "json"},
    )
    db.commit()
    content = json.dumps(task.result_json, ensure_ascii=False, indent=2, sort_keys=True)
    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="task-result.json"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{task_id}/reconcile", response_model=TaskReconciliationResponse)
def reconcile_task_state(
    task_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskReconciliationResponse:
    task = get_task(db, owner.id, task_id)
    return reconcile_task(
        db,
        owner.id,
        task,
        correlation_id=request.state.correlation_id,
    )


@router.post("/{task_id}/approve", response_model=TaskResponse)
def approve_task(
    task_id: str,
    payload: ApprovalDecision,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = get_task(db, owner.id, task_id)
    return to_response(
        decide_task(
            db,
            task,
            approver_id=owner.id,
            decision=payload.decision,
            expires_in_minutes=payload.expires_in_minutes,
            correlation_id=request.state.correlation_id,
        )
    )


@router.post("/{task_id}/reject", response_model=TaskResponse)
def reject_task(
    task_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = get_task(db, owner.id, task_id)
    return to_response(
        decide_task(
            db,
            task,
            approver_id=owner.id,
            decision="REJECTED",
            expires_in_minutes=5,
            correlation_id=request.state.correlation_id,
        )
    )


@router.post("/{task_id}/dispatch", response_model=TaskDispatchResponse)
def dispatch_to_agent(
    task_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskDispatchResponse:
    task = get_task(db, owner.id, task_id)
    job = dispatch_task(db, owner.id, task)
    return TaskDispatchResponse(task_id=task.id, job_id=job.id, status=job.status)


@router.post("/{task_id}/cancel", response_model=TaskResponse)
def cancel_pending_task(
    task_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = get_task(db, owner.id, task_id)
    return to_response(
        cancel_task(
            db,
            owner.id,
            task,
            correlation_id=request.state.correlation_id,
        )
    )


@router.post("/{task_id}/execute", response_model=TaskDetailResponse)
def execute_task(
    task_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskDetailResponse:
    task = get_task(db, owner.id, task_id)
    return to_detail_response(execute_local_task(db, owner.id, task))
