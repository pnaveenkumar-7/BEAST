from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation.path_policy import resolve_root
from app.core.clock import ensure_aware, utcnow
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
from app.core.ids import new_id
from app.core.security import (
    generate_agent_secret,
    generate_enrolment_code,
    hash_secret,
)
from app.database.models import (
    AllowedRoot,
    Device,
    DeviceCapability,
    DeviceCredential,
    EnrolmentCode,
)
from app.devices.schemas import AgentEnrolRequest, DeviceCreate, RootCreate
from app.jobs.service import cancel_pending_jobs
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


def create_enrolment_code(
    db: Session,
    owner_id: str,
    *,
    expires_in_minutes: int = 15,
) -> tuple[str, EnrolmentCode]:
    if expires_in_minutes < 1 or expires_in_minutes > 60:
        raise ValueError("expires_in_minutes must be between 1 and 60")
    code, code_hash = generate_enrolment_code()
    record = EnrolmentCode(
        id=new_id(),
        code_hash=code_hash,
        created_by=owner_id,
        expires_at=utcnow() + timedelta(minutes=expires_in_minutes),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return code, record


def redeem_enrolment_code(
    db: Session,
    payload: AgentEnrolRequest,
) -> tuple[Device, str]:
    code_hash = hash_secret(payload.code.strip())
    record = db.scalar(select(EnrolmentCode).where(EnrolmentCode.code_hash == code_hash))
    if (
        record is None
        or record.used_at is not None
        or ensure_aware(record.expires_at) <= utcnow()
    ):
        raise UnauthorizedError("Invalid or expired enrolment code", code="ENROLMENT_INVALID")

    device = Device(
        id=new_id(),
        owner_id=record.created_by,
        name=payload.name.strip(),
        os=payload.os.strip(),
        status="ONLINE",
        agent_version=payload.agent_version,
        last_seen_at=utcnow(),
    )
    db.add(device)
    db.flush()

    requested = set(payload.capabilities) & set(DEFAULT_CAPABILITIES)
    for capability in requested or set(DEFAULT_CAPABILITIES):
        db.add(
            DeviceCapability(
                id=new_id(),
                device_id=device.id,
                capability=capability,
                enabled=True,
                config_json={},
            )
        )

    secret, secret_hash = generate_agent_secret()
    db.add(
        DeviceCredential(
            id=new_id(),
            device_id=device.id,
            secret_hash=secret_hash,
        )
    )
    record.used_at = utcnow()
    db.commit()
    db.refresh(device)
    return device, secret


def get_device_by_credential(db: Session, secret: str) -> Device:
    secret_hash = hash_secret(secret)
    device = db.scalar(
        select(Device)
        .join(DeviceCredential, DeviceCredential.device_id == Device.id)
        .where(
            DeviceCredential.secret_hash == secret_hash,
            DeviceCredential.revoked_at.is_(None),
            Device.status.in_(["ONLINE", "PAUSED", "INCOMPATIBLE"]),
        )
    )
    if device is None:
        raise UnauthorizedError("Invalid or revoked device credential")
    return device


def record_heartbeat(
    db: Session,
    device: Device,
    *,
    agent_version: str,
    capabilities: list[str] | None = None,
) -> Device:
    device.last_seen_at = utcnow()
    device.agent_version = agent_version
    if capabilities is not None:
        enabled = set(capabilities) & set(DEFAULT_CAPABILITIES)
        existing = {
            item.capability: item
            for item in db.scalars(
                select(DeviceCapability).where(DeviceCapability.device_id == device.id)
            )
        }
        for capability in enabled:
            if capability not in existing:
                db.add(
                    DeviceCapability(
                        id=new_id(),
                        device_id=device.id,
                        capability=capability,
                        enabled=True,
                        config_json={},
                    )
                )
    if device.status == "OFFLINE":
        device.status = "ONLINE"
    db.commit()
    db.refresh(device)
    return device


def pause_device(db: Session, device: Device) -> Device:
    device.status = "PAUSED"
    db.commit()
    db.refresh(device)
    return device


def revoke_device(db: Session, device: Device) -> Device:
    device.status = "REVOKED"
    now = utcnow()
    for credential in device.credentials:
        credential.revoked_at = now
    cancel_pending_jobs(db, device.id)
    db.commit()
    db.refresh(device)
    return device


def execution_context(db: Session, device: Device) -> ToolExecutionContext:
    roots = {
        root.id: Path(root.canonical_path)
        for root in list_allowed_roots(db, device)
        if root.enabled
    }
    return ToolExecutionContext(roots)
