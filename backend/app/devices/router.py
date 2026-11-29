from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.errors import BEASTError
from app.core.rate_limit import enrolment_rate_limiter
from app.database.models import User
from app.database.session import get_db
from app.devices.schemas import (
    DeviceCreate,
    DeviceResponse,
    EnrolmentCodeResponse,
    RootCreate,
    RootResponse,
)
from app.devices.service import (
    add_allowed_root,
    create_device,
    create_enrolment_code,
    get_device,
    list_allowed_roots,
    list_devices,
    pause_device,
    revoke_device,
)

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceCreate,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    device = create_device(db, owner.id, payload)
    return DeviceResponse.model_validate(device)


@router.get("", response_model=list[DeviceResponse])
def get_devices(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeviceResponse]:
    return [DeviceResponse.model_validate(device) for device in list_devices(db, owner.id)]


@router.post(
    "/enrolment-codes",
    response_model=EnrolmentCodeResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_enrolment_code(
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EnrolmentCodeResponse:
    client_host = request.client.host if request.client else "unknown"
    if not enrolment_rate_limiter.allow(
        f"enrolment-code:{client_host}", limit=5, window_seconds=60
    ):
        raise BEASTError(
            "Too many enrolment code requests",
            code="RATE_LIMITED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    code, record = create_enrolment_code(db, owner.id)
    return EnrolmentCodeResponse(code=code, expires_at=record.expires_at)


@router.post("/{device_id}/pause", response_model=DeviceResponse)
def pause_registered_device(
    device_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    device = get_device(db, owner.id, device_id)
    return DeviceResponse.model_validate(pause_device(db, device))


@router.post("/{device_id}/revoke", response_model=DeviceResponse)
def revoke_registered_device(
    device_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    device = get_device(db, owner.id, device_id)
    return DeviceResponse.model_validate(revoke_device(db, device))


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device_details(
    device_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    return DeviceResponse.model_validate(get_device(db, owner.id, device_id))


@router.post(
    "/{device_id}/roots",
    response_model=RootResponse,
    status_code=status.HTTP_201_CREATED,
)
def approve_root(
    device_id: str,
    payload: RootCreate,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RootResponse:
    device = get_device(db, owner.id, device_id)
    return RootResponse.model_validate(add_allowed_root(db, device, payload))


@router.get("/{device_id}/roots", response_model=list[RootResponse])
def get_roots(
    device_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RootResponse]:
    device = get_device(db, owner.id, device_id)
    return [RootResponse.model_validate(root) for root in list_allowed_roots(db, device)]
