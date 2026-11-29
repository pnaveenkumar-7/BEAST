from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ReminderStatus = Literal["PENDING", "COMPLETED", "CANCELLED"]


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20_000)


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=20_000)

    @model_validator(mode="after")
    def require_change(self) -> "NoteUpdate":
        if self.title is None and self.content is None:
            raise ValueError("Provide at least one field to update")
        return self


class NoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime


class ReminderCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=2000)
    due_at: datetime


class ReminderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None
    status: ReminderStatus | None = None

    @model_validator(mode="after")
    def require_change(self) -> "ReminderUpdate":
        if all(
            value is None
            for value in (self.title, self.body, self.due_at, self.status)
        ):
            raise ValueError("Provide at least one field to update")
        return self


class ReminderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    body: str | None
    due_at: datetime
    status: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
