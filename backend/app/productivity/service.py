from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.clock import utcnow
from app.core.errors import NotFoundError
from app.core.ids import new_id
from app.database.models import Note, Reminder
from app.productivity.schemas import (
    NoteCreate,
    NoteResponse,
    NoteUpdate,
    ReminderCreate,
    ReminderResponse,
    ReminderUpdate,
)


def _get_note(db: Session, owner_id: str, note_id: str) -> Note:
    note = db.scalar(select(Note).where(Note.id == note_id, Note.owner_id == owner_id))
    if note is None:
        raise NotFoundError("Note not found", code="NOTE_NOT_FOUND")
    return note


def _get_reminder(db: Session, owner_id: str, reminder_id: str) -> Reminder:
    reminder = db.scalar(
        select(Reminder).where(Reminder.id == reminder_id, Reminder.owner_id == owner_id)
    )
    if reminder is None:
        raise NotFoundError("Reminder not found", code="REMINDER_NOT_FOUND")
    return reminder


def _audit(
    db: Session,
    owner_id: str,
    correlation_id: str,
    event_type: str,
    target: str,
    details: dict[str, object] | None = None,
) -> None:
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type=event_type,
        target=target,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details=details,
    )
    db.commit()


def create_note(
    db: Session,
    owner_id: str,
    payload: NoteCreate,
    *,
    correlation_id: str,
) -> NoteResponse:
    note = Note(
        id=new_id(),
        owner_id=owner_id,
        title=payload.title.strip(),
        content=payload.content.strip(),
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    _audit(db, owner_id, correlation_id, "NOTE_CREATED", note.id)
    return NoteResponse.model_validate(note)


def list_notes(db: Session, owner_id: str) -> list[NoteResponse]:
    notes = db.scalars(
        select(Note).where(Note.owner_id == owner_id).order_by(Note.updated_at.desc())
    )
    return [NoteResponse.model_validate(note) for note in notes]


def get_note(db: Session, owner_id: str, note_id: str) -> NoteResponse:
    return NoteResponse.model_validate(_get_note(db, owner_id, note_id))


def update_note(
    db: Session,
    owner_id: str,
    note_id: str,
    payload: NoteUpdate,
    *,
    correlation_id: str,
) -> NoteResponse:
    note = _get_note(db, owner_id, note_id)
    if payload.title is not None:
        note.title = payload.title.strip()
    if payload.content is not None:
        note.content = payload.content.strip()
    note.updated_at = utcnow()
    db.commit()
    db.refresh(note)
    _audit(db, owner_id, correlation_id, "NOTE_UPDATED", note.id)
    return NoteResponse.model_validate(note)


def delete_note(
    db: Session,
    owner_id: str,
    note_id: str,
    *,
    correlation_id: str,
) -> None:
    note = _get_note(db, owner_id, note_id)
    db.delete(note)
    db.commit()
    _audit(db, owner_id, correlation_id, "NOTE_DELETED", note_id)


def create_reminder(
    db: Session,
    owner_id: str,
    payload: ReminderCreate,
    *,
    correlation_id: str,
) -> ReminderResponse:
    reminder = Reminder(
        id=new_id(),
        owner_id=owner_id,
        title=payload.title.strip(),
        body=payload.body,
        due_at=payload.due_at,
        status="PENDING",
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    _audit(db, owner_id, correlation_id, "REMINDER_CREATED", reminder.id)
    return ReminderResponse.model_validate(reminder)


def list_reminders(
    db: Session,
    owner_id: str,
    *,
    status: str | None = None,
    due_only: bool = False,
) -> list[ReminderResponse]:
    statement = select(Reminder).where(Reminder.owner_id == owner_id)
    if status:
        statement = statement.where(Reminder.status == status)
    if due_only:
        statement = statement.where(
            Reminder.status == "PENDING", Reminder.due_at <= utcnow()
        )
    reminders = db.scalars(statement.order_by(Reminder.due_at))
    return [ReminderResponse.model_validate(item) for item in reminders]


def get_reminder(db: Session, owner_id: str, reminder_id: str) -> ReminderResponse:
    return ReminderResponse.model_validate(_get_reminder(db, owner_id, reminder_id))


def update_reminder(
    db: Session,
    owner_id: str,
    reminder_id: str,
    payload: ReminderUpdate,
    *,
    correlation_id: str,
) -> ReminderResponse:
    reminder = _get_reminder(db, owner_id, reminder_id)
    if payload.title is not None:
        reminder.title = payload.title.strip()
    if payload.body is not None:
        reminder.body = payload.body
    if payload.due_at is not None:
        reminder.due_at = payload.due_at
    if payload.status is not None:
        _apply_status(reminder, payload.status)
    reminder.updated_at = utcnow()
    db.commit()
    db.refresh(reminder)
    _audit(db, owner_id, correlation_id, "REMINDER_UPDATED", reminder.id)
    return ReminderResponse.model_validate(reminder)


def _apply_status(reminder: Reminder, status: str) -> None:
    if status not in {"PENDING", "COMPLETED", "CANCELLED"}:
        raise NotFoundError("Unknown reminder status", code="REMINDER_STATUS_INVALID")
    reminder.status = status
    reminder.completed_at = utcnow() if status in {"COMPLETED", "CANCELLED"} else None


def complete_reminder(
    db: Session,
    owner_id: str,
    reminder_id: str,
    *,
    correlation_id: str,
) -> ReminderResponse:
    reminder = _get_reminder(db, owner_id, reminder_id)
    _apply_status(reminder, "COMPLETED")
    reminder.updated_at = utcnow()
    db.commit()
    db.refresh(reminder)
    _audit(db, owner_id, correlation_id, "REMINDER_COMPLETED", reminder.id)
    return ReminderResponse.model_validate(reminder)


def cancel_reminder(
    db: Session,
    owner_id: str,
    reminder_id: str,
    *,
    correlation_id: str,
) -> ReminderResponse:
    reminder = _get_reminder(db, owner_id, reminder_id)
    _apply_status(reminder, "CANCELLED")
    reminder.updated_at = utcnow()
    db.commit()
    db.refresh(reminder)
    _audit(db, owner_id, correlation_id, "REMINDER_CANCELLED", reminder.id)
    return ReminderResponse.model_validate(reminder)


def delete_reminder(
    db: Session,
    owner_id: str,
    reminder_id: str,
    *,
    correlation_id: str,
) -> None:
    reminder = _get_reminder(db, owner_id, reminder_id)
    db.delete(reminder)
    db.commit()
    _audit(db, owner_id, correlation_id, "REMINDER_DELETED", reminder_id)
