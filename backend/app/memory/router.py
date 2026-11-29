from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.devices.service import get_device
from app.memory.documents import (
    MAX_UPLOAD_BYTES,
    delete_document,
    get_document,
    ingest_document,
    list_documents,
    search_documents,
)
from app.memory.schemas import (
    DocumentCreate,
    DocumentDetailResponse,
    DocumentHit,
    DocumentResponse,
    MemoryCreate,
    MemoryHit,
    MemoryResponse,
    MemoryUpdate,
)
from app.memory.service import (
    create_memory,
    delete_memory,
    get_memory,
    list_memories,
    search_memories,
    update_memory,
)

memory_router = APIRouter(prefix="/memories", tags=["memories"])
documents_router = APIRouter(prefix="/documents", tags=["documents"])


@memory_router.post(
    "", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED
)
def add_memory(
    payload: MemoryCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    return create_memory(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@memory_router.get("", response_model=list[MemoryResponse])
def get_memories(
    category: str | None = Query(default=None, max_length=80),
    q: str | None = Query(default=None, max_length=500),
    limit: int = Query(default=100, ge=1, le=500),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MemoryResponse]:
    return list_memories(db, owner.id, category=category, query=q, limit=limit)


@memory_router.get("/search", response_model=list[MemoryHit])
def find_memories(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=50),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MemoryHit]:
    return search_memories(db, owner.id, q, limit=limit)


@memory_router.get("/{memory_id}", response_model=MemoryResponse)
def read_memory(
    memory_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    return get_memory(db, owner.id, memory_id)


@memory_router.patch("/{memory_id}", response_model=MemoryResponse)
def correct_memory(
    memory_id: str,
    payload: MemoryUpdate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    return update_memory(
        db,
        owner.id,
        memory_id,
        payload,
        correlation_id=request.state.correlation_id,
    )


@memory_router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_memory(
    memory_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_memory(
        db,
        owner.id,
        memory_id,
        correlation_id=request.state.correlation_id,
    )


@documents_router.post(
    "", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED
)
def ingest_text_document(
    payload: DocumentCreate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    if payload.device_id:
        get_device(db, owner.id, payload.device_id)
    return ingest_document(
        db,
        owner.id,
        source_ref=payload.source_ref,
        data=payload.text.encode("utf-8"),
        device_id=payload.device_id,
        correlation_id=request.state.correlation_id,
    )


@documents_router.post(
    "/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    source_ref: str | None = Form(default=None, max_length=300),
    device_id: str | None = Form(default=None, max_length=36),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if device_id:
        get_device(db, owner.id, device_id)
    filename = source_ref or file.filename or "uploaded-document"
    is_pdf = (file.filename or "").lower().endswith(".pdf")
    return ingest_document(
        db,
        owner.id,
        source_ref=filename,
        data=data,
        device_id=device_id,
        correlation_id=request.state.correlation_id,
        is_pdf=is_pdf,
    )


@documents_router.get("", response_model=list[DocumentResponse])
def get_documents(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    return list_documents(db, owner.id)


@documents_router.get("/search", response_model=list[DocumentHit])
def find_documents(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=50),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentHit]:
    return search_documents(db, owner.id, q, limit=limit)


@documents_router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_details(
    document_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    return get_document(db, owner.id, document_id)


@documents_router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    document_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_document(
        db,
        owner.id,
        document_id,
        correlation_id=request.state.correlation_id,
    )
