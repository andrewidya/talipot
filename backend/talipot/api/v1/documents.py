import json
from functools import lru_cache
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from talipot.api.deps import (
    AuthenticatedContext,
    get_current_auth,
    require_bearer_or_session,
    require_csrf,
)
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.db.session import SessionLocal, get_db
from talipot.models.document import Document
from talipot.schemas.generated.models import (
    AllowedRole,
    AllowedRole1,
    BlockType,
    ChunkList,
    DocumentList,
    DocumentProcessingResponse,
    DocumentStatus,
    DocumentUploadResponse,
    EmbeddingProvenance,
    ErrorEnvelope,
    FailureDetail,
    HeadingPathItem,
    ProcessingMetadata,
    ProcessingProvenance,
    ReindexDocumentResponse,
    RetryDocumentResponse,
)
from talipot.schemas.generated.models import Chunk as ChunkSchema
from talipot.schemas.generated.models import Document as DocumentSchema
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.chunks import get_chunk, is_document_content_visible, list_chunks
from talipot.services.documents import (
    PreparedUpload,
    cleanup_uncommitted_storage,
    delete_document,
    ensure_replay_document_exists,
    get_document,
    list_documents,
    prepare_upload,
    upload_document,
)
from talipot.services.idempotency import complete, hash_payload, reserve
from talipot.services.ingestion import request_reprocessing
from talipot.services.storage import LocalFileStorage, cleanup_upload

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
        processing=_processing_schema(document),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _processing_schema(document) -> ProcessingMetadata | None:
    job = document.ingestion_job
    if job is None:
        return None
    failure = None
    if job.failure_code and job.failure_message:
        failure = FailureDetail(
            code=job.failure_code,
            message=job.failure_message,
            retryable=job.status == "queued",
        )
    provenance = None
    if (
        document.parser_version
        and document.chunker_version
        and document.embedding_model
        and document.embedding_revision
        and document.embedding_dimension
        and document.embedding_prefix
    ):
        provenance = ProcessingProvenance(
            parser_version=document.parser_version,
            chunker_version=document.chunker_version,
            embedding_model=document.embedding_model,
            embedding_revision=document.embedding_revision,
            embedding_dimension=document.embedding_dimension,
            embedding_prefix=document.embedding_prefix,
            processed_at=document.ready_at,
        )
    return ProcessingMetadata(
        attempt_count=job.attempts,
        run_after=job.run_after,
        processing_started_at=document.processing_started_at,
        ready_at=document.ready_at,
        failure=failure,
        provenance=provenance,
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
    authenticated: AuthenticatedContext = Depends(require_bearer_or_session),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse | JSONResponse:
    limiter_keys = [
        f"tenant:{authenticated.principal.tenant_id}",
        f"{authenticated.actor_type}:{authenticated.actor_id}",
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
            ensure_replay_document_exists(
                db,
                tenant_id=authenticated.principal.tenant_id,
                response_body=reservation.record.response_body,
            )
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
            actor_type=authenticated.actor_type,
            actor_id=authenticated.actor_id,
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


@router.delete(
    "/{document_id}",
    status_code=204,
    operation_id="deleteDocument",
    responses={
        204: {"description": "Document and dependent ingestion data were deleted."},
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        429: {
            "model": ErrorEnvelope,
            "headers": {"Retry-After": {"schema": {"type": "integer"}}},
        },
        500: {"model": ErrorEnvelope},
    },
)
def delete_endpoint(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    try:
        deleted = delete_document(
            db,
            principal=authenticated.principal,
            document_id=document_id,
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="document.deleted",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="document",
            resource_id=str(deleted.document_id),
            metadata={"collection_id": str(deleted.collection_id)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise


def _processing_response(document, job) -> DocumentProcessingResponse:
    return DocumentProcessingResponse(
        document_id=document.id,
        job_id=job.id,
        status=DocumentStatus(job.status),
        attempt_count=job.attempts,
        run_after=job.run_after,
    )


def _chunk_schema(chunk) -> ChunkSchema:
    return ChunkSchema(
        id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
        allowed_roles=[AllowedRole1(root=role) for role in chunk.allowed_roles],
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        heading_path=[HeadingPathItem(root=item) for item in chunk.heading_path],
        source_start=chunk.source_start,
        source_end=chunk.source_end,
        block_types=[BlockType(block_type) for block_type in chunk.block_types],
        content_token_count=chunk.content_token_count,
        embedding_token_count=chunk.embedding_token_count,
        parser_version=chunk.parser_version,
        chunker_version=chunk.chunker_version,
        content_hash=chunk.content_hash,
        embedding=EmbeddingProvenance(
            model=chunk.embedding.model,
            revision=chunk.embedding.revision,
            dimension=chunk.embedding.dimension,
            prefix=chunk.embedding.prefix,
            token_count=chunk.embedding.token_count,
            input_hash=chunk.embedding.input_hash,
        ),
    )


def _reprocess_endpoint(
    action: str,
    *,
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession,
    db: Session,
) -> RetryDocumentResponse | ReindexDocumentResponse:
    try:
        document, job = request_reprocessing(
            db,
            principal=authenticated.principal,
            document_id=document_id,
            action=action,
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action=f"document.{action}",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="document",
            resource_id=str(document.id),
            metadata={"attempt_count": job.attempts},
        )
        payload = _processing_response(document, job)
        db.commit()
        response_model = (
            RetryDocumentResponse if action == "retry" else ReindexDocumentResponse
        )
        return response_model(root=payload)
    except Exception:
        db.rollback()
        raise


@router.post(
    "/{document_id}/retry",
    response_model=RetryDocumentResponse,
    status_code=202,
    operation_id="retryDocument",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def retry_endpoint(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedContext = Depends(require_bearer_or_session),
    db: Session = Depends(get_db),
) -> RetryDocumentResponse:
    return _reprocess_endpoint(
        "retry",
        document_id=document_id,
        request=request,
        authenticated=authenticated,
        db=db,
    )


@router.post(
    "/{document_id}/reindex",
    response_model=ReindexDocumentResponse,
    status_code=202,
    operation_id="reindexDocument",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def reindex_endpoint(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ReindexDocumentResponse:
    return _reprocess_endpoint(
        "reindex",
        document_id=document_id,
        request=request,
        authenticated=authenticated,
        db=db,
    )


@router.get(
    "/{document_id}/chunks",
    response_model=ChunkList,
    operation_id="listDocumentChunks",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def list_chunks_endpoint(
    document_id: UUID,
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=512),
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ChunkList:
    chunks, next_cursor = list_chunks(
        db,
        principal=authenticated.principal,
        document_id=document_id,
        limit=limit,
        cursor=cursor,
    )
    document_visible = is_document_content_visible(
        db, principal=authenticated.principal, document_id=document_id
    )
    document_status = db.scalar(
        select(Document.status).where(
            Document.id == document_id,
            Document.tenant_id == authenticated.principal.tenant_id,
        )
    )
    access_denied = not document_visible or document_status != "ready"
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type=authenticated.actor_type,
        actor_id=authenticated.actor_id,
        action="chunk.access_denied" if access_denied else "chunk.accessed",
        result="denied" if access_denied else "ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="document",
        resource_id=str(document_id),
        metadata={"count": len(chunks)},
    )
    db.commit()
    return ChunkList(
        items=[_chunk_schema(chunk) for chunk in chunks], next_cursor=next_cursor
    )


@router.get(
    "/{document_id}/chunks/{chunk_id}",
    response_model=ChunkSchema,
    operation_id="getDocumentChunk",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def get_chunk_endpoint(
    document_id: UUID,
    chunk_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ChunkSchema:
    chunk = get_chunk(
        db,
        principal=authenticated.principal,
        chunk_id=chunk_id,
        document_id=document_id,
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="chunk.accessed",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="chunk",
        resource_id=str(chunk_id),
        metadata={"count": 1},
    )
    db.commit()
    return _chunk_schema(chunk)
