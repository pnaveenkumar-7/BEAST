from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MemoryCategory = Literal["preference", "project", "fact", "note"]


class MemoryCreate(BaseModel):
    category: MemoryCategory = "note"
    content: str = Field(min_length=1, max_length=4000)
    source: str | None = Field(default=None, max_length=200)


class MemoryUpdate(BaseModel):
    category: MemoryCategory | None = None
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    source: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def require_change(self) -> "MemoryUpdate":
        if self.category is None and self.content is None and self.source is None:
            raise ValueError("Provide at least one field to update")
        return self


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category: str
    content: str
    source: str | None
    created_at: datetime
    updated_at: datetime


class MemoryHit(BaseModel):
    id: str
    category: str
    content: str
    score: float
    source: str | None = None


class DocumentCreate(BaseModel):
    source_ref: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=1_000_000)
    device_id: str | None = Field(default=None, max_length=36)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_ref: str
    device_id: str | None
    checksum: str
    status: str
    chunk_count: int
    created_at: datetime


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    chunk_no: int
    text: str
    page_ref: str | None


class DocumentDetailResponse(DocumentResponse):
    chunks: list[ChunkResponse]


class DocumentHit(BaseModel):
    document_id: str
    source_ref: str
    chunk_no: int
    page_ref: str | None
    snippet: str
    score: float
