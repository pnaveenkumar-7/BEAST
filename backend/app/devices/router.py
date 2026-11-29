from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.devices.schemas import DeviceCreate, DeviceResponse, RootCreate, RootResponse
from app.devices.service import (
    add_allowed_root,
    create_device,
    get_device,
    list_allowed_roots,
    list_devices,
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
