import base64
import binascii
import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.models.document import Document

MAX_PAGE_SIZE = 100
MAX_CURSOR_LENGTH = 512


@dataclass(frozen=True)
class EmbeddingProvenance:
    model: str
    revision: str
    dimension: int
    prefix: str
    token_count: int
    input_hash: str


@dataclass(frozen=True)
class ChunkRead:
    id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    allowed_roles: list[str]
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    source_start: int
    source_end: int
    block_types: list[str]
    content_token_count: int
    embedding_token_count: int
    parser_version: str
    chunker_version: str
    content_hash: str
    embedding: EmbeddingProvenance


@dataclass(frozen=True)
class _ChunkCursor:
    chunk_index: int
    chunk_id: UUID


def _encode_cursor(chunk: Chunk) -> str:
    payload = {"chunk_index": chunk.chunk_index, "id": str(chunk.id)}
    encoded = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(encoded).decode()


def _decode_cursor(cursor: str) -> _ChunkCursor:
    if len(cursor) > MAX_CURSOR_LENGTH:
        raise AppError("invalid_cursor", "The cursor is invalid.", 422)
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
        chunk_index = payload["chunk_index"]
        if isinstance(chunk_index, bool) or not isinstance(chunk_index, int):
            raise ValueError("chunk_index must be an integer")
        if chunk_index < 0:
            raise ValueError("chunk_index must be non-negative")
        return _ChunkCursor(chunk_index, UUID(payload["id"]))
    except (
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        binascii.Error,
        UnicodeError,
    ) as error:
        raise AppError("invalid_cursor", "The cursor is invalid.", 422) from error


def document_content_predicate(principal: Principal):
    """Build the SQL visibility predicate for content-bearing document reads."""
    return and_(
        Document.tenant_id == principal.tenant_id,
        Document.allowed_roles.overlap(list(principal.acl_roles)),
    )


def chunk_content_predicate(principal: Principal):
    """Build the SQL visibility predicate for chunk content reads."""
    return and_(
        Chunk.tenant_id == principal.tenant_id,
        Chunk.allowed_roles.overlap(list(principal.acl_roles)),
    )


def is_document_content_visible(
    db: Session, *, principal: Principal, document_id: UUID
) -> bool:
    return (
        db.scalar(
            select(Document.id).where(
                Document.id == document_id,
                document_content_predicate(principal),
            )
        )
        is not None
    )


def _chunk_query(*, principal: Principal, document_id: UUID | None = None):
    conditions = [
        chunk_content_predicate(principal),
        document_content_predicate(principal),
        Document.status == "ready",
    ]
    if document_id is not None:
        conditions.append(Chunk.document_id == document_id)
    return (
        select(Chunk)
        .join(
            Document,
            and_(
                Document.id == Chunk.document_id,
                Document.tenant_id == Chunk.tenant_id,
            ),
        )
        .where(*conditions)
    )


def list_chunks(
    db: Session,
    *,
    principal: Principal,
    document_id: UUID,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[ChunkRead], str | None]:
    page_size = min(max(limit, 1), MAX_PAGE_SIZE)
    chunk_cursor = _decode_cursor(cursor) if cursor else None
    tenant_document = db.scalar(
        select(Document.id).where(
            Document.id == document_id,
            Document.tenant_id == principal.tenant_id,
        )
    )
    if tenant_document is None:
        raise AppError("not_found", "Document not found.", 404)
    if not is_document_content_visible(
        db, principal=principal, document_id=document_id
    ):
        return [], None
    document_status = db.scalar(
        select(Document.status).where(
            Document.id == document_id,
            Document.tenant_id == principal.tenant_id,
        )
    )
    if document_status != "ready":
        return [], None
    query = _chunk_query(principal=principal, document_id=document_id)
    if chunk_cursor:
        query = query.where(
            or_(
                Chunk.chunk_index > chunk_cursor.chunk_index,
                and_(
                    Chunk.chunk_index == chunk_cursor.chunk_index,
                    Chunk.id > chunk_cursor.chunk_id,
                ),
            )
        )

    chunks = list(
        db.scalars(
            query.order_by(Chunk.chunk_index, Chunk.id).limit(page_size + 1)
        ).all()
    )
    next_cursor = None
    if len(chunks) > page_size:
        chunks = chunks[:page_size]
        next_cursor = _encode_cursor(chunks[-1])
    return [map_chunk(chunk) for chunk in chunks], next_cursor


def get_chunk(
    db: Session,
    *,
    principal: Principal,
    chunk_id: UUID,
    document_id: UUID | None = None,
) -> ChunkRead:
    query = _chunk_query(principal=principal).where(Chunk.id == chunk_id)
    if document_id is not None:
        query = query.where(Chunk.document_id == document_id)
    chunk = db.scalar(query)
    if chunk is None:
        raise AppError("not_found", "Chunk not found.", 404)
    return map_chunk(chunk)


def map_chunk(chunk: Chunk) -> ChunkRead:
    """Map only fields safe for the public chunk contract."""
    return ChunkRead(
        id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
        allowed_roles=list(chunk.allowed_roles),
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        heading_path=list(chunk.heading_path),
        source_start=chunk.source_start,
        source_end=chunk.source_end,
        block_types=list(chunk.block_types),
        content_token_count=chunk.content_token_count,
        embedding_token_count=chunk.embedding_token_count,
        parser_version=chunk.parser_version,
        chunker_version=chunk.chunker_version,
        content_hash=chunk.content_hash,
        embedding=EmbeddingProvenance(
            model=chunk.embedding_model,
            revision=chunk.embedding_revision,
            dimension=chunk.embedding_dimension,
            prefix=chunk.embedding_prefix,
            token_count=chunk.embedding_token_count,
            input_hash=chunk.embedding_input_hash,
        ),
    )
