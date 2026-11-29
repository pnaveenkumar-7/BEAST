from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.auth.agent_dependencies import get_current_device
from app.core.errors import BEASTError
from app.core.rate_limit import agent_enrol_rate_limiter
from app.database.models import Device
from app.database.session import get_db
from app.devices.schemas import (
    AgentEnrolRequest,
    AgentEnrolResponse,
    DeviceResponse,
    HeartbeatRequest,
)
from app.devices.service import record_heartbeat, redeem_enrolment_code
from app.jobs.schemas import AgentJobResponse, JobResultRequest
from app.jobs.service import acknowledge_job, claim_next_job, complete_job

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post(
    "/enrol",
    response_model=AgentEnrolResponse,
    status_code=status.HTTP_201_CREATED,
)
def enrol_agent(
    payload: AgentEnrolRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AgentEnrolResponse:
    client_host = request.client.host if request.client else "unknown"
    if not agent_enrol_rate_limiter.allow(
        f"agent-enrol:{client_host}", limit=10, window_seconds=60
    ):
        raise BEASTError(
            "Too many enrolment attempts",
            code="RATE_LIMITED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    device, credential = redeem_enrolment_code(db, payload)
    return AgentEnrolResponse(device_id=device.id, credential=credential)


@router.post("/heartbeat", response_model=DeviceResponse)
def heartbeat(
    payload: HeartbeatRequest,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    updated = record_heartbeat(
        db,
        device,
        agent_version=payload.agent_version,
        capabilities=payload.capabilities,
    )
    return DeviceResponse.model_validate(updated)


@router.get("/jobs/next", response_model=AgentJobResponse | None)
def next_job(
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> AgentJobResponse | None:
    job = claim_next_job(db, device.id)
    return AgentJobResponse.model_validate(job) if job is not None else None


@router.post("/jobs/{job_id}/ack", response_model=AgentJobResponse)
def acknowledge(
    job_id: str,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> AgentJobResponse:
    return AgentJobResponse.model_validate(acknowledge_job(db, device.id, job_id))


@router.post("/jobs/{job_id}/result", response_model=AgentJobResponse)
def submit_result(
    job_id: str,
    payload: JobResultRequest,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> AgentJobResponse:
    result = dict(payload.result)
    result["status"] = payload.status
    job = complete_job(
        db,
        device.id,
        job_id,
        result=result,
        error=payload.error,
    )
    return AgentJobResponse.model_validate(job)
