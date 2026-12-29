import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.pagination import decode_cursor, encode_cursor
from talipot.core.rbac import Principal, require_role
from talipot.models.acl_label import AclLabel
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.services.api_keys import require_api_key_scope, require_effective_read
from talipot.services.cleanup_outbox import enqueue_cleanup_intent
from talipot.services.cleanup_reconciler import lock_storage_key
from talipot.services.storage import (
    DocumentStorage,
    StoredObject,
    cleanup_upload,
    read_upload,
    sanitize_filename,
    storage_key_for,
)

SUPPORTED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".md": {"text/markdown", "text/plain"},
    ".markdown": {"text/markdown", "text/plain"},
    ".html": {"text/html", "application/xhtml+xml", "text/plain"},
    ".htm": {"text/html", "application/xhtml+xml", "text/plain"},
    ".txt": {"text/plain"},
}
GENERIC_MIME_TYPES = {"", "application/octet-stream"}


@dataclass
class PreparedUpload:
    source: BinaryIO
    original_filename: str
    title: str
    mime_type: str
    size_bytes: int
    content_hash: str
    metadata: dict[str, Any]
    collection_id: UUID
    allowed_roles: list[str]


@dataclass(frozen=True)
class UploadResult:
    document: Document
    deduplicated: bool
    stored: StoredObject | None


@dataclass(frozen=True)
class DeletedDocument:
    document_id: UUID
    collection_id: UUID
    storage_key: str


def _canonical_mime(filename: str, declared_mime: str | None, head: bytes) -> str:
    extension = Path(filename).suffix.lower()
    allowed_mimes = SUPPORTED_MIME_TYPES.get(extension)
    if allowed_mimes is None:
        raise AppError(
            "unsupported_media_type", "This file type is not supported.", 415
        )
    declared = (declared_mime or "").split(";", 1)[0].strip().lower()
    if declared not in GENERIC_MIME_TYPES and declared not in allowed_mimes:
        raise AppError(
            "unsupported_media_type", "This file type is not supported.", 415
        )
    if extension == ".pdf" and not head.startswith(b"%PDF-"):
        raise AppError(
            "unsupported_media_type", "This file type is not supported.", 415
        )
    if extension == ".docx" and not head.startswith(b"PK"):
        raise AppError(
            "unsupported_media_type", "This file type is not supported.", 415
        )
    if extension in {".md", ".markdown", ".html", ".htm", ".txt"} and b"\x00" in head:
        raise AppError(
            "unsupported_media_type", "This file type is not supported.", 415
        )
    if extension in {".html", ".htm"}:
        return "text/html"
    if extension in {".md", ".markdown"}:
        return "text/markdown"
    if extension == ".txt":
        return "text/plain"
    if extension == ".pdf":
        return "application/pdf"
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _parse_metadata(metadata: str | None) -> dict[str, Any]:
    if not metadata:
        return {}
    if len(metadata.encode("utf-8")) > get_settings().metadata_max_bytes:
        raise AppError("validation_error", "Document metadata is too large.", 422)
    try:
        parsed = json.loads(metadata)
    except json.JSONDecodeError as error:
        raise AppError(
            "validation_error", "Document metadata must be valid JSON.", 422
        ) from error
    if not isinstance(parsed, dict):
        raise AppError("validation_error", "Document metadata must be an object.", 422)
    return parsed


def prepare_upload(
    source: BinaryIO,
    *,
    filename: str | None,
    declared_mime: str | None,
    collection_id: UUID,
    title: str | None,
    metadata: str | None,
    allowed_roles: list[str] | None,
    principal: Principal,
) -> PreparedUpload:
    safe_filename = sanitize_filename(filename)
    temporary, size_bytes, content_hash, head = read_upload(
        source, max_bytes=get_settings().upload_max_bytes
    )
    try:
        mime_type = _canonical_mime(safe_filename, declared_mime, head)
        parsed_metadata = _parse_metadata(metadata)
        resolved_title = (title or Path(safe_filename).stem).strip()
        if not resolved_title:
            raise AppError("validation_error", "Document title is required.", 422)
        if len(resolved_title) > 120:
            raise AppError("validation_error", "Document title is too long.", 422)
        labels = sorted(
            {label.strip().lower() for label in (allowed_roles or ["public"])}
        )
        if (
            not labels
            or len(labels) > 64
            or any(not label or len(label) > 64 for label in labels)
        ):
            raise AppError(
                "validation_error", "At least one ACL label is required.", 422
            )
        if principal.role not in {"owner", "admin"}:
            missing_labels = set(labels) - set(principal.acl_roles)
            if missing_labels:
                raise AppError(
                    "forbidden",
                    "You cannot assign an ACL label you do not hold.",
                    403,
                )
        return PreparedUpload(
            source=temporary,
            original_filename=safe_filename,
            title=resolved_title,
            mime_type=mime_type,
            size_bytes=size_bytes,
            content_hash=content_hash,
            metadata=parsed_metadata,
            collection_id=collection_id,
            allowed_roles=labels,
        )
    except Exception:
        cleanup_upload(temporary)
        raise


def _validate_labels(db: Session, *, principal: Principal, labels: list[str]) -> None:
    known = set(
        db.scalars(
            select(AclLabel.name).where(
                AclLabel.tenant_id == principal.tenant_id,
                AclLabel.name.in_(labels),
            )
        ).all()
    )
    if known != set(labels):
        raise AppError("acl_label_unknown", "One or more ACL labels are unknown.", 422)


def upload_document(
    db: Session,
    *,
    principal: Principal,
    prepared: PreparedUpload,
    storage: DocumentStorage,
) -> UploadResult:
    if principal.is_api_key:
        require_api_key_scope(principal, "ingest")
    else:
        require_role(principal, "owner", "admin", "editor")
    collection = db.scalar(
        select(Collection).where(
            Collection.id == prepared.collection_id,
            Collection.tenant_id == principal.tenant_id,
        )
    )
    if collection is None:
        raise AppError("not_found", "Collection not found.", 404)
    _validate_labels(db, principal=principal, labels=prepared.allowed_roles)
    existing = db.scalar(
        select(Document).where(
            Document.tenant_id == principal.tenant_id,
            Document.collection_id == prepared.collection_id,
            Document.content_hash == prepared.content_hash,
        )
    )
    if existing is not None:
        return UploadResult(existing, True, None)

    lock_storage_key(
        db,
        storage_key_for(
            tenant_id=principal.tenant_id,
            content_hash=prepared.content_hash,
        ),
    )
    stored = storage.put(
        tenant_id=principal.tenant_id,
        content_hash=prepared.content_hash,
        source=prepared.source,
    )
    document = Document(
        tenant_id=principal.tenant_id,
        collection_id=prepared.collection_id,
        title=prepared.title,
        original_filename=prepared.original_filename,
        mime_type=prepared.mime_type,
        size_bytes=prepared.size_bytes,
        content_hash=prepared.content_hash,
        storage_key=stored.storage_key,
        allowed_roles=prepared.allowed_roles,
        document_metadata=prepared.metadata,
    )
    result = UploadResult(document, False, stored)
    try:
        db.add(document)
        db.flush()
        db.add(
            IngestionJob(
                tenant_id=principal.tenant_id,
                document_id=document.id,
                status="queued",
            )
        )
        db.flush()
    except Exception as error:
        db.rollback()
        if _is_duplicate_document_error(error):
            existing = db.scalar(
                select(Document).where(
                    Document.tenant_id == principal.tenant_id,
                    Document.collection_id == prepared.collection_id,
                    Document.content_hash == prepared.content_hash,
                )
            )
            if existing is not None:
                return UploadResult(existing, True, None)
        cleanup_uncommitted_storage(db, storage=storage, result=result)
        raise
    return result


def _is_duplicate_document_error(error: Exception) -> bool:
    return "uq_documents_tenant_collection_hash" in str(error)


def _document_query(*, principal: Principal):
    conditions = [Document.tenant_id == principal.tenant_id]
    if principal.role not in {"owner", "admin"}:
        conditions.append(Document.allowed_roles.overlap(list(principal.acl_roles)))
    return conditions


def list_documents(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[Document], str | None]:
    require_effective_read(principal)
    page_size = min(max(limit, 1), 100)
    query = select(Document).where(*_document_query(principal=principal))
    if cursor:
        created_at, document_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Document.created_at > created_at,
                and_(
                    Document.created_at == created_at,
                    Document.id > document_id,
                ),
            )
        )
    documents = list(
        db.scalars(
            query.order_by(Document.created_at, Document.id).limit(page_size + 1)
        ).all()
    )
    next_cursor = None
    if len(documents) > page_size:
        documents = documents[:page_size]
        next_cursor = encode_cursor(documents[-1].created_at, documents[-1].id)
    return documents, next_cursor


def get_document(db: Session, *, principal: Principal, document_id: UUID) -> Document:
    require_effective_read(principal)
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            *_document_query(principal=principal),
        )
    )
    if document is None:
        raise AppError("not_found", "Document not found.", 404)
    return document


def ensure_replay_document_exists(
    db: Session, *, tenant_id: UUID, response_body: dict[str, Any]
) -> None:
    try:
        document_id = UUID(str(response_body["id"]))
    except (KeyError, TypeError, ValueError) as error:
        raise AppError("not_found", "Document not found.", 404) from error
    if (
        db.scalar(
            select(Document.id).where(
                Document.id == document_id,
                Document.tenant_id == tenant_id,
            )
        )
        is None
    ):
        raise AppError("not_found", "Document not found.", 404)


def delete_document(
    db: Session, *, principal: Principal, document_id: UUID
) -> DeletedDocument:
    if principal.is_api_key:
        raise AppError("forbidden", "A console session is required.", 403)
    require_role(principal, "owner", "admin", "editor")

    eligible_conditions = [
        Document.id == document_id,
        Document.tenant_id == principal.tenant_id,
    ]
    if principal.role == "editor":
        eligible_conditions.append(
            Document.allowed_roles.contained_by(list(principal.acl_roles))
        )

    # Ingestion also locks the document before its job.
    document = db.scalar(select(Document).where(*eligible_conditions).with_for_update())
    if document is None:
        if principal.role == "editor":
            visible = db.scalar(
                select(Document.id).where(
                    Document.id == document_id,
                    Document.tenant_id == principal.tenant_id,
                    Document.allowed_roles.overlap(list(principal.acl_roles)),
                )
            )
            if visible is not None:
                raise AppError(
                    "forbidden",
                    "You do not have permission to delete this document.",
                    403,
                )
        raise AppError("not_found", "Document not found.", 404)

    job = db.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.document_id == document.id,
            IngestionJob.tenant_id == principal.tenant_id,
        )
        .with_for_update()
    )
    deleted = DeletedDocument(
        document_id=document.id,
        collection_id=document.collection_id,
        storage_key=document.storage_key,
    )
    try:
        if job is not None:
            db.expunge(job)
        deleted_rows = db.execute(
            delete(Document)
            .where(
                Document.id == deleted.document_id,
                Document.tenant_id == principal.tenant_id,
            )
            .execution_options(synchronize_session="fetch")
        )
        if deleted_rows.rowcount != 1:
            raise AppError("not_found", "Document not found.", 404)
        db.flush()
        enqueue_cleanup_intent(
            db,
            tenant_id=principal.tenant_id,
            document_id=deleted.document_id,
            storage_key=deleted.storage_key,
        )
        db.flush()
    except Exception:
        db.rollback()
        raise
    return deleted


def cleanup_uncommitted_storage(
    db: Session, *, storage: DocumentStorage, result: UploadResult | None
) -> None:
    if (
        result is None
        or result.deduplicated
        or result.stored is None
        or not result.stored.created
    ):
        return
    lock_storage_key(db, result.stored.storage_key)
    reference_exists = db.scalar(
        select(Document.id)
        .where(
            Document.tenant_id == result.document.tenant_id,
            Document.storage_key == result.stored.storage_key,
        )
        .limit(1)
    )
    if reference_exists is None:
        storage.delete(result.stored.storage_key)
