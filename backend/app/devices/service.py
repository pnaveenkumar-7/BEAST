from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation.path_policy import resolve_root
from app.core.errors import ConflictError, NotFoundError
from app.core.ids import new_id
from app.database.models import AllowedRoot, Device, DeviceCapability
from app.devices.schemas import DeviceCreate, RootCreate
from app.tools.handlers import ToolExecutionContext

DEFAULT_CAPABILITIES = ("files.read", "files.write", "system.read")


def create_device(db: Session, owner_id: str, payload: DeviceCreate) -> Device:
    device = Device(
        id=new_id(),
        owner_id=owner_id,
        name=payload.name.strip(),
        os=payload.os.strip(),
        status="ONLINE",
    )
    db.add(device)
    db.flush()
    for capability in DEFAULT_CAPABILITIES:
        db.add(
            DeviceCapability(
                id=new_id(),
                device_id=device.id,
                capability=capability,
                enabled=True,
                config_json={},
            )
        )
    db.commit()
    db.refresh(device)
    return device


def get_device(db: Session, owner_id: str, device_id: str) -> Device:
    device = db.scalar(
        select(Device).where(Device.id == device_id, Device.owner_id == owner_id)
    )
    if device is None:
        raise NotFoundError("Device not found", code="DEVICE_NOT_FOUND")
    return device


def list_devices(db: Session, owner_id: str) -> list[Device]:
    return list(
        db.scalars(
            select(Device)
            .where(Device.owner_id == owner_id)
            .order_by(Device.name)
        )
    )


def add_allowed_root(db: Session, device: Device, payload: RootCreate) -> AllowedRoot:
    canonical = resolve_root(payload.path)
    existing = db.scalar(
        select(AllowedRoot).where(
            AllowedRoot.device_id == device.id,
            AllowedRoot.canonical_path == str(canonical),
        )
    )
    if existing is not None:
        raise ConflictError("Root already approved for this device", code="ROOT_EXISTS")

    root = AllowedRoot(
        id=new_id(),
        device_id=device.id,
        label=payload.label.strip(),
        canonical_path=str(canonical),
        permissions=payload.permissions,
        enabled=True,
    )
    db.add(root)
    db.commit()
    db.refresh(root)
    return root


def list_allowed_roots(db: Session, device: Device) -> list[AllowedRoot]:
    return list(
        db.scalars(
            select(AllowedRoot)
            .where(AllowedRoot.device_id == device.id)
            .order_by(AllowedRoot.label)
        )
    )


def execution_context(db: Session, device: Device) -> ToolExecutionContext:
    roots = {
        root.id: Path(root.canonical_path)
        for root in list_allowed_roots(db, device)
        if root.enabled
    }
    return ToolExecutionContext(roots)
