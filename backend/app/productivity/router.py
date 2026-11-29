from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.productivity.schemas import (
    NoteCreate,
    NoteResponse,
    NoteUpdate,
    ReminderCreate,
    ReminderResponse,
    ReminderUpdate,
)
from app.productivity.service import (
    cancel_reminder,
    complete_reminder,
    create_note,
    create_reminder,
    delete_note,
    delete_reminder,
    get_note,
    get_reminder,
    list_notes,
    list_reminders,
    update_note,
    update_reminder,
)

notes_router = APIRouter(prefix="/notes", tags=["productivity"])
reminders_router = APIRouter(prefix="/reminders", tags=["productivity"])


@notes_router.post("", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
def add_note(
    payload: NoteCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NoteResponse:
    return create_note(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@notes_router.get("", response_model=list[NoteResponse])
def get_notes(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NoteResponse]:
    return list_notes(db, owner.id)


@notes_router.get("/{note_id}", response_model=NoteResponse)
def read_note(
    note_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NoteResponse:
    return get_note(db, owner.id, note_id)


@notes_router.patch("/{note_id}", response_model=NoteResponse)
def edit_note(
    note_id: str,
    payload: NoteUpdate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NoteResponse:
    return update_note(
        db,
        owner.id,
        note_id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@notes_router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_note(
    note_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_note(db, owner.id, note_id, correlation_id=request.state.correlation_id)


@reminders_router.post(
    "", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED
)
def add_reminder(
    payload: ReminderCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    return create_reminder(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@reminders_router.get("", response_model=list[ReminderResponse])
def get_reminders(
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    due_only: bool = Query(default=False),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReminderResponse]:
    return list_reminders(db, owner.id, status=status_filter, due_only=due_only)


@reminders_router.get("/{reminder_id}", response_model=ReminderResponse)
def read_reminder(
    reminder_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    return get_reminder(db, owner.id, reminder_id)


@reminders_router.patch("/{reminder_id}", response_model=ReminderResponse)
def edit_reminder(
    reminder_id: str,
    payload: ReminderUpdate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    return update_reminder(
        db,
        owner.id,
        reminder_id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@reminders_router.post("/{reminder_id}/complete", response_model=ReminderResponse)
def finish_reminder(
    reminder_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    return complete_reminder(
        db,
        owner.id,
        reminder_id,
        correlation_id=request.state.correlation_id,
    )


@reminders_router.post("/{reminder_id}/cancel", response_model=ReminderResponse)
def stop_reminder(
    reminder_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    return cancel_reminder(
        db,
        owner.id,
        reminder_id,
        correlation_id=request.state.correlation_id,
    )


@reminders_router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_reminder(
    reminder_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_reminder(
        db,
        owner.id,
        reminder_id,
        correlation_id=request.state.correlation_id,
    )
