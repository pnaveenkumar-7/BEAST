import hashlib
import io
import re
from typing import Any

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.errors import BEASTError, ConflictError, NotFoundError
from app.core.ids import new_id
from app.database.models import Document, DocumentChunk
from app.memory.schemas import (
    ChunkResponse,
    DocumentDetailResponse,
    DocumentHit,
    DocumentResponse,
)
from app.memory.search import relevance_score, snippet

MAX_UPLOAD_BYTES = 2_000_000
MAX_TEXT_CHARS = 1_000_000
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize_text(text: str) -> str:
    """Strip control characters and standardise line endings."""
    cleaned = _CONTROL.sub(" ", text.replace("\r\n", "\n").replace("\r", "\n"))
    return re.sub(r"[ \t]+", " ", cleaned).strip()


def chunk_text(text: str, *, page_ref: str | None = None) -> list[tuple[str, str | None]]:
    """Split text into bounded overlapping chunks on word boundaries."""
    clean = normalize_text(text)
    if not clean:
        return []

    chunks: list[tuple[str, str | None]] = []
    start = 0
    while start < len(clean):
        end = min(start + CHUNK_CHARS, len(clean))
        if end < len(clean):
            boundary = clean.rfind(" ", start + CHUNK_CHARS // 2, end)
            if boundary > start:
                end = boundary
        piece = clean[start:end].strip()
        if piece:
            chunks.append((piece, page_ref))
        if end >= len(clean):
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks


def _pdf_chunks(data: bytes) -> list[tuple[str, str | None]]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise BEASTError(
                "Encrypted PDFs are not supported",
                code="DOCUMENT_UNREADABLE",
                status_code=400,
            )
        chunks: list[tuple[str, str | None]] = []
        for page_no, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            chunks.extend(chunk_text(text, page_ref=f"p{page_no}"))
        return chunks
    except BEASTError:
        raise
    except Exception as exc:
        raise BEASTError(
            "PDF could not be read",
            code="DOCUMENT_UNREADABLE",
            status_code=400,
        ) from exc


def _get_document(db: Session, owner_id: str, document_id: str) -> Document:
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == owner_id)
    )
    if document is None:
        raise NotFoundError("Document not found", code="DOCUMENT_NOT_FOUND")
    return document


def ingest_document(
    db: Session,
    owner_id: str,
    *,
    source_ref: str,
    data: bytes,
    correlation_id: str,
    device_id: str | None = None,
    is_pdf: bool = False,
) -> DocumentResponse:
    if not data:
        raise BEASTError("Document is empty", code="DOCUMENT_EMPTY", status_code=400)
    if len(data) > MAX_UPLOAD_BYTES:
        raise BEASTError(
            f"Document exceeds {MAX_UPLOAD_BYTES} bytes",
            code="DOCUMENT_TOO_LARGE",
            status_code=413,
        )

    checksum = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.owner_id == owner_id,
            Document.checksum == checksum,
            Document.source_ref == source_ref,
        )
    )
    if existing is not None:
        raise ConflictError(
            "This document has already been ingested",
            code="DOCUMENT_EXISTS",
        )

    if is_pdf:
        chunks = _pdf_chunks(data)
    else:
        text = data.decode("utf-8", errors="replace")
        if len(text) > MAX_TEXT_CHARS:
            raise BEASTError(
                f"Document exceeds {MAX_TEXT_CHARS} characters",
                code="DOCUMENT_TOO_LARGE",
                status_code=413,
            )
        chunks = chunk_text(text)

    if not chunks:
        raise BEASTError(
            "No readable text was found in the document",
            code="DOCUMENT_EMPTY",
            status_code=400,
        )

    document = Document(
        id=new_id(),
        owner_id=owner_id,
        device_id=device_id,
        source_ref=source_ref.strip(),
        checksum=checksum,
        status="INDEXED",
    )
    for chunk_no, (text, page_ref) in enumerate(chunks):
        document.chunks.append(
            DocumentChunk(
                id=new_id(),
                chunk_no=chunk_no,
                text=text,
                page_ref=page_ref,
            )
        )
    db.add(document)
    db.commit()
    db.refresh(document)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=device_id,
        event_type="DOCUMENT_INGESTED",
        target=document.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"chunks": len(chunks), "checksum": checksum},
    )
    db.commit()
    return DocumentResponse(
        id=document.id,
        source_ref=document.source_ref,
        device_id=document.device_id,
        checksum=document.checksum,
        status=document.status,
        chunk_count=len(document.chunks),
        created_at=document.created_at,
    )


def list_documents(db: Session, owner_id: str) -> list[DocumentResponse]:
    documents = db.scalars(
        select(Document)
        .where(Document.owner_id == owner_id)
        .order_by(Document.created_at.desc())
    )
    return [_to_response(document) for document in documents]


def _to_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        source_ref=document.source_ref,
        device_id=document.device_id,
        checksum=document.checksum,
        status=document.status,
        chunk_count=len(document.chunks),
        created_at=document.created_at,
    )


def get_document(db: Session, owner_id: str, document_id: str) -> DocumentDetailResponse:
    document = _get_document(db, owner_id, document_id)
    return DocumentDetailResponse(
        id=document.id,
        source_ref=document.source_ref,
        device_id=document.device_id,
        checksum=document.checksum,
        status=document.status,
        chunk_count=len(document.chunks),
        created_at=document.created_at,
        chunks=[ChunkResponse.model_validate(chunk) for chunk in document.chunks],
    )


def delete_document(
    db: Session,
    owner_id: str,
    document_id: str,
    *,
    correlation_id: str,
) -> None:
    document = _get_document(db, owner_id, document_id)
    db.delete(document)
    db.commit()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=document.device_id,
        event_type="DOCUMENT_DELETED",
        target=document_id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"derived_chunks_removed": True},
    )
    db.commit()


def search_documents(
    db: Session,
    owner_id: str,
    query: str,
    *,
    limit: int = 10,
) -> list[DocumentHit]:
    statement = (
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(Document.owner_id == owner_id)
        .limit(5000)
    )
    hits: list[DocumentHit] = []
    for chunk, document in db.execute(statement):
        score = relevance_score(query, chunk.text)
        if score > 0:
            hits.append(
                DocumentHit(
                    document_id=document.id,
                    source_ref=document.source_ref,
                    chunk_no=chunk.chunk_no,
                    page_ref=chunk.page_ref,
                    snippet=snippet(chunk.text, query),
                    score=score,
                )
            )
    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[: max(1, min(limit, 50))]


def document_context_for_chat(hits: list[DocumentHit]) -> list[dict[str, Any]]:
    """Return retrieval results as inert data for the planner and UI."""
    return [hit.model_dump() for hit in hits]
