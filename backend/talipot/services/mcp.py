import io
import json
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.ingestion_job import IngestionJob
from talipot.services.api_keys import require_api_key_scope, validate_api_key_acl
from talipot.services.documents import (
    ensure_replay_document_exists,
    prepare_upload,
    upload_document,
)
from talipot.services.idempotency import complete, hash_payload, reserve
from talipot.services.storage import LocalFileStorage, cleanup_upload


@lru_cache(maxsize=1)
def _storage() -> LocalFileStorage:
    settings = get_settings()
    if settings.storage_backend != "local":
        raise RuntimeError("The configured document storage backend is unavailable.")
    return LocalFileStorage(settings.storage_path)


def _document_payload(document, *, deduplicated: bool) -> dict[str, Any]:
    return {
        "id": str(document.id),
        "collection_id": str(document.collection_id),
        "title": document.title,
        "original_filename": document.original_filename,
        "mime_type": document.mime_type,
        "size_bytes": document.size_bytes,
        "content_hash": document.content_hash,
        "status": document.status,
        "allowed_roles": document.allowed_roles,
        "metadata": document.document_metadata,
        "created_at": document.created_at.isoformat(),
        "updated_at": document.updated_at.isoformat(),
        "deduplicated": deduplicated,
    }


def ingest_text(
    db: Session,
    *,
    principal: Principal,
    text: str,
    collection_id: UUID,
    title: str | None,
    metadata: dict[str, Any] | None,
    acl_roles: list[str] | None,
    idempotency_key: str | None,
    commit: bool = True,
) -> dict[str, Any]:
    require_api_key_scope(principal, "ingest")
    settings = get_settings()
    if not text or len(text.encode("utf-8")) > settings.upload_max_bytes:
        raise AppError("validation_error", "Document text is too large.", 422)
    metadata_payload = metadata or {}
    metadata_json = json.dumps(metadata_payload, ensure_ascii=True)
    if len(metadata_json.encode("utf-8")) > settings.metadata_max_bytes:
        raise AppError("validation_error", "Document metadata is too large.", 422)
    labels = validate_api_key_acl(
        db,
        principal=principal,
        acl_roles=acl_roles or ["public"],
    )
    request_payload = {
        "text": text,
        "collection_id": str(collection_id),
        "title": title,
        "metadata": metadata_payload,
        "acl_roles": labels,
    }
    reservation = reserve(
        db,
        tenant_id=principal.tenant_id,
        route="/mcp/ingest_text",
        key=idempotency_key,
        request_hash=hash_payload(request_payload),
    )
    if reservation and reservation.replay:
        ensure_replay_document_exists(
            db,
            tenant_id=principal.tenant_id,
            response_body=reservation.record.response_body,
        )
        return reservation.record.response_body

    prepared = None
    result = None
    try:
        prepared = prepare_upload(
            io.BytesIO(text.encode("utf-8")),
            filename="document.txt",
            declared_mime="text/plain",
            collection_id=collection_id,
            title=title,
            metadata=metadata_json,
            allowed_roles=labels,
            principal=principal,
        )
        result = upload_document(
            db,
            principal=principal,
            prepared=prepared,
            storage=_storage(),
        )
        response_body = _document_payload(
            result.document, deduplicated=result.deduplicated
        )
        if not result.deduplicated:
            job = db.scalar(
                select(IngestionJob).where(
                    IngestionJob.document_id == result.document.id,
                    IngestionJob.tenant_id == principal.tenant_id,
                )
            )
            response_body["job_id"] = str(job.id) if job else None
        complete(
            db,
            reservation,
            response_status=200 if result.deduplicated else 202,
            response_body=response_body,
        )
        if commit:
            db.commit()
        return response_body
    except Exception:
        db.rollback()
        raise
    finally:
        cleanup_upload(prepared.source if prepared else None)
