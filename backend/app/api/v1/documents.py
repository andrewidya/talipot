import json
from functools import lru_cache
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_auth, require_csrf
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import DatabaseRateLimiter
from app.db.session import SessionLocal, get_db
from app.schemas.generated.models import (
    AllowedRole,
    DocumentList,
    DocumentStatus,
    DocumentUploadResponse,
    ErrorEnvelope,
)
from app.schemas.generated.models import Document as DocumentSchema
from app.services.audit import record_event
from app.services.auth import AuthenticatedSession
from app.services.documents import (
    PreparedUpload,
    cleanup_uncommitted_storage,
    get_document,
    list_documents,
    prepare_upload,
    upload_document,
)
from app.services.idempotency import complete, hash_payload, reserve
from app.services.storage import LocalFileStorage, cleanup_upload

router = APIRouter(prefix="/documents", tags=["documents"])
# The upload operation has a larger body limit than metadata-only document routes.
upload_router = APIRouter(
    prefix="/documents",
    tags=["documents"],
    max_body_size=get_settings().upload_max_bytes + 1024 * 1024,
)
_upload_rate_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=get_settings().upload_rate_limit_attempts,
    window_seconds=get_settings().upload_rate_limit_window_seconds,
)


@lru_cache(maxsize=1)
def _storage() -> LocalFileStorage:
    settings = get_settings()
    if settings.storage_backend != "local":
        raise RuntimeError("The configured document storage backend is unavailable.")
    return LocalFileStorage(settings.storage_path)


def _schema(document) -> DocumentSchema:
    return DocumentSchema(
        id=document.id,
        collection_id=document.collection_id,
        title=document.title,
        original_filename=document.original_filename,
        mime_type=document.mime_type,
        size_bytes=document.size_bytes,
        content_hash=document.content_hash,
        status=DocumentStatus(document.status),
        allowed_roles=[AllowedRole(root=label) for label in document.allowed_roles],
        metadata=document.document_metadata,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _upload_schema(document, *, deduplicated: bool) -> DocumentUploadResponse:
    return DocumentUploadResponse(
        **_schema(document).model_dump(),
        deduplicated=deduplicated,
    )


@router.get(
    "",
    response_model=DocumentList,
    operation_id="listDocuments",
    responses={
        401: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def list_endpoint(
    request: Request,
    limit: int = 20,
    cursor: str | None = None,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DocumentList:
    documents, next_cursor = list_documents(
        db,
        principal=authenticated.principal,
        limit=min(max(limit, 1), 100),
        cursor=cursor,
    )
    if authenticated.principal.role in {"owner", "admin"}:
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="document.metadata_listed",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="documents",
            metadata={"count": len(documents)},
        )
        db.commit()
    return DocumentList(
        items=[_schema(document) for document in documents],
        next_cursor=next_cursor,
    )


@upload_router.post(
    "",
    response_model=DocumentUploadResponse,
    operation_id="uploadDocument",
    responses={
        200: {"description": "Upload deduplicated to an existing document."},
        202: {
            "model": DocumentUploadResponse,
            "description": "Document accepted and queued for ingestion.",
            "headers": {
                "Location": {"schema": {"type": "string", "format": "uri-reference"}}
            },
        },
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        415: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        429: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def upload_endpoint(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    collection_id: UUID = Form(...),
    title: str | None = Form(default=None),
    acl_roles: list[str] | None = Form(default=None),
    metadata: str | None = Form(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse | JSONResponse:
    limiter_keys = [
        f"tenant:{authenticated.principal.tenant_id}",
        f"user:{authenticated.user.id}",
    ]
    retry_after = _upload_rate_limiter.consume(limiter_keys)
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many upload attempts. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )
    prepared: PreparedUpload | None = None
    result = None
    storage = _storage()
    try:
        prepared = prepare_upload(
            file.file,
            filename=file.filename,
            declared_mime=file.content_type,
            collection_id=collection_id,
            title=title,
            metadata=metadata,
            allowed_roles=acl_roles,
            principal=authenticated.principal,
        )
        request_hash = hash_payload(
            {
                "collection_id": str(collection_id),
                "title": prepared.title,
                "original_filename": prepared.original_filename,
                "mime_type": prepared.mime_type,
                "acl_roles": prepared.allowed_roles,
                "metadata": prepared.metadata,
                "content_hash": prepared.content_hash,
            }
        )
        reservation = reserve(
            db,
            tenant_id=authenticated.principal.tenant_id,
            route="/v1/documents",
            key=idempotency_key,
            request_hash=request_hash,
        )
        if reservation and reservation.replay:
            document_id = reservation.record.response_body.get("id")
            return JSONResponse(
                status_code=reservation.record.response_status,
                content=reservation.record.response_body,
                headers={"Location": f"/v1/documents/{document_id}"}
                if reservation.record.response_status == 202 and document_id
                else None,
            )
        result = upload_document(
            db,
            principal=authenticated.principal,
            prepared=prepared,
            storage=storage,
        )
        action = "document.deduplicated" if result.deduplicated else "document.uploaded"
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action=action,
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="document",
            resource_id=str(result.document.id),
            metadata={
                "collection_id": str(result.document.collection_id),
                "deduplicated": result.deduplicated,
            },
        )
        output = _upload_schema(result.document, deduplicated=result.deduplicated)
        response_status = 200 if result.deduplicated else 202
        complete(
            db,
            reservation,
            response_status=response_status,
            response_body=json.loads(output.model_dump_json()),
        )
        db.commit()
        response.status_code = response_status
        if not result.deduplicated:
            response.headers["Location"] = f"/v1/documents/{result.document.id}"
        return output
    except Exception:
        db.rollback()
        cleanup_uncommitted_storage(db, storage=storage, result=result)
        raise
    finally:
        cleanup_upload(prepared.source if prepared else None)


@router.get(
    "/{document_id}",
    response_model=DocumentSchema,
    operation_id="getDocument",
    responses={
        401: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def get_endpoint(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DocumentSchema:
    document = get_document(
        db, principal=authenticated.principal, document_id=document_id
    )
    if authenticated.principal.role in {"owner", "admin"}:
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="document.metadata_read",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="document",
            resource_id=str(document.id),
        )
        db.commit()
    return _schema(document)
