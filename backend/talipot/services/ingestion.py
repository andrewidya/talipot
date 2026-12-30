from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.services.api_keys import require_api_key_scope

# Match deletion's document-before-job lock order in PostgreSQL.
_DOCUMENT_JOB_LOCK_ORDER: Final = (Document, IngestionJob)


@dataclass(frozen=True, slots=True)
class JobLease:
    job_id: UUID
    tenant_id: UUID
    document_id: UUID
    lease_token: UUID
    attempts: int
    lease_expires_at: datetime

    @property
    def token(self) -> UUID:
        return self.lease_token


@dataclass(frozen=True, slots=True)
class FailureClassification:
    code: str
    message: str
    retryable: bool


@dataclass(frozen=True, slots=True)
class FailureResult:
    classification: FailureClassification
    status: str
    attempts: int
    run_after: datetime | None

    @property
    def retry_scheduled(self) -> bool:
        return self.status == "queued"


@dataclass(frozen=True, slots=True)
class PersistedChunk:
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
    embedding: list[float]
    embedding_model: str
    embedding_revision: str
    embedding_dimension: int
    embedding_prefix: str
    embedding_input_hash: str


_PARSER_FAILURES: Final = {
    "parser_limit_exceeded": "The document exceeds a processing limit.",
    "parser_malformed": "The document could not be parsed safely.",
    "parser_timeout": "The document parser exceeded its time limit.",
    "unsupported_format": "The document format is not supported.",
}
_PERMANENT_FAILURES: Final = {
    "embedding_dimension": "The embedding profile returned an invalid dimension.",
    "resource_limit": "The document exceeds a processing limit.",
}
_TRANSIENT_FAILURES: Final = {
    "embedding_unavailable": "The embedding service is temporarily unavailable.",
    "storage_unavailable": "Document storage is temporarily unavailable.",
    "processing_failed": "Document processing failed temporarily.",
}


def _utcnow(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _settings_value(name: str, explicit: int | None) -> int:
    if explicit is not None:
        if explicit <= 0:
            raise ValueError(f"{name} must be positive")
        return explicit
    return int(getattr(get_settings(), name))


def classify_failure(error: BaseException) -> FailureClassification:
    """Map processing exceptions to stable, non-sensitive queue failure details."""
    from talipot.services.embeddings import (
        EmbeddingDimensionError,
        EmbeddingGenerationError,
        EmbeddingResourceLimitError,
    )
    from talipot.services.parsers import ParserError

    if isinstance(error, AppError):
        if error.code in _PARSER_FAILURES:
            return FailureClassification(
                error.code, _PARSER_FAILURES[error.code], False
            )
        if error.code in {"resource_limit", "payload_too_large"}:
            return FailureClassification(
                "resource_limit", _PERMANENT_FAILURES["resource_limit"], False
            )
        if error.code == "storage_unavailable":
            return FailureClassification(
                "storage_unavailable", _TRANSIENT_FAILURES["storage_unavailable"], True
            )
    if isinstance(error, ParserError):
        code = error.code if error.code in _PARSER_FAILURES else "parser_malformed"
        return FailureClassification(code, _PARSER_FAILURES[code], False)
    if isinstance(error, EmbeddingDimensionError):
        return FailureClassification(
            "embedding_dimension", _PERMANENT_FAILURES["embedding_dimension"], False
        )
    if isinstance(error, EmbeddingResourceLimitError):
        return FailureClassification(
            "resource_limit", _PERMANENT_FAILURES["resource_limit"], False
        )
    if isinstance(error, EmbeddingGenerationError):
        return FailureClassification(
            "embedding_unavailable",
            _TRANSIENT_FAILURES["embedding_unavailable"],
            True,
        )
    if isinstance(error, (ConnectionError, TimeoutError, OSError)):
        return FailureClassification(
            "storage_unavailable", _TRANSIENT_FAILURES["storage_unavailable"], True
        )
    return FailureClassification(
        "processing_failed", _TRANSIENT_FAILURES["processing_failed"], True
    )


def _lease_query(
    *,
    job_id: UUID,
    lease_token: UUID,
    now: datetime,
    lock: bool = True,
):
    query = (
        select(IngestionJob, Document)
        .join(
            Document,
            and_(
                Document.id == IngestionJob.document_id,
                Document.tenant_id == IngestionJob.tenant_id,
            ),
        )
        .where(
            IngestionJob.id == job_id,
            IngestionJob.lease_token == lease_token,
            IngestionJob.status == "processing",
            IngestionJob.lease_expires_at > now,
        )
    )
    return query.with_for_update(of=_DOCUMENT_JOB_LOCK_ORDER) if lock else query


def _clear_lease(job: IngestionJob) -> None:
    job.locked_at = None
    job.lease_token = None
    job.lease_expires_at = None
    job.last_heartbeat_at = None


def _stale_jobs_query(
    *,
    tenant_id: UUID | None,
    now: datetime,
    stale_timeout_seconds: int,
):
    stale_cutoff = now - timedelta(seconds=stale_timeout_seconds)
    heartbeat_expired = or_(
        and_(
            IngestionJob.last_heartbeat_at.is_(None),
            IngestionJob.locked_at <= stale_cutoff,
        ),
        IngestionJob.last_heartbeat_at <= stale_cutoff,
    )
    conditions = [
        IngestionJob.status == "processing",
        IngestionJob.lease_expires_at <= now,
        heartbeat_expired,
    ]
    if tenant_id is not None:
        conditions.append(IngestionJob.tenant_id == tenant_id)
    return (
        select(IngestionJob, Document)
        .join(
            Document,
            and_(
                Document.id == IngestionJob.document_id,
                Document.tenant_id == IngestionJob.tenant_id,
            ),
        )
        .where(*conditions)
        .order_by(IngestionJob.lease_expires_at, IngestionJob.id)
        .with_for_update(of=_DOCUMENT_JOB_LOCK_ORDER, skip_locked=True)
    )


def _reclaim_stale_jobs(
    db: Session,
    *,
    tenant_id: UUID | None,
    now: datetime,
    stale_timeout_seconds: int,
    max_attempts: int,
) -> int:
    stale_jobs = db.execute(
        _stale_jobs_query(
            tenant_id=tenant_id,
            now=now,
            stale_timeout_seconds=stale_timeout_seconds,
        )
    ).all()
    for job, document in stale_jobs:
        if job.attempts >= max_attempts:
            job.status = "failed"
            job.failure_code = "max_attempts_exceeded"
            job.failure_message = (
                "Ingestion failed after the maximum number of attempts."
            )
            job.last_error = job.failure_message
            job.failed_at = now
            document.status = "failed"
            document.failed_at = now
        else:
            job.status = "queued"
            job.run_after = now
            document.status = "queued"
            document.failed_at = None
        _clear_lease(job)
    return len(stale_jobs)


def reclaim_stale_jobs(
    db: Session,
    *,
    tenant_id: UUID | None = None,
    stale_timeout_seconds: int | None = None,
    max_attempts: int | None = None,
    now: datetime | None = None,
) -> int:
    """Requeue expired processing leases, fencing their old tokens."""
    current_time = _utcnow(now)
    stale_timeout = _settings_value(
        "ingestion_stale_timeout_seconds", stale_timeout_seconds
    )
    attempt_limit = _settings_value("ingestion_max_attempts", max_attempts)
    try:
        reclaimed = _reclaim_stale_jobs(
            db,
            tenant_id=tenant_id,
            now=current_time,
            stale_timeout_seconds=stale_timeout,
            max_attempts=attempt_limit,
        )
        db.commit()
        return reclaimed
    except Exception:
        db.rollback()
        raise


def _queued_job_query(*, tenant_id: UUID | None, now: datetime, max_attempts: int):
    conditions = [
        IngestionJob.status == "queued",
        IngestionJob.run_after <= now,
        IngestionJob.attempts < max_attempts,
        Document.status == "queued",
    ]
    if tenant_id is not None:
        conditions.append(IngestionJob.tenant_id == tenant_id)
    return (
        select(IngestionJob, Document)
        .join(
            Document,
            and_(
                Document.id == IngestionJob.document_id,
                Document.tenant_id == IngestionJob.tenant_id,
            ),
        )
        .where(*conditions)
        .order_by(IngestionJob.run_after, IngestionJob.id)
        .limit(1)
        .with_for_update(of=_DOCUMENT_JOB_LOCK_ORDER, skip_locked=True)
    )


def claim_next_job(
    db: Session,
    *,
    tenant_id: UUID | None = None,
    lease_seconds: int | None = None,
    stale_timeout_seconds: int | None = None,
    max_attempts: int | None = None,
    now: datetime | None = None,
) -> JobLease | None:
    """Claim one eligible job using PostgreSQL row locking and a fresh token."""
    current_time = _utcnow(now)
    lease_duration = _settings_value("ingestion_lease_seconds", lease_seconds)
    stale_timeout = _settings_value(
        "ingestion_stale_timeout_seconds", stale_timeout_seconds
    )
    attempt_limit = _settings_value("ingestion_max_attempts", max_attempts)
    try:
        _reclaim_stale_jobs(
            db,
            tenant_id=tenant_id,
            now=current_time,
            stale_timeout_seconds=stale_timeout,
            max_attempts=attempt_limit,
        )
        row = db.execute(
            _queued_job_query(
                tenant_id=tenant_id, now=current_time, max_attempts=attempt_limit
            )
        ).first()
        if row is None:
            db.commit()
            return None
        job, document = row
        token = uuid4()
        expires_at = current_time + timedelta(seconds=lease_duration)
        job.status = "processing"
        job.attempts += 1
        job.locked_at = current_time
        job.lease_token = token
        job.lease_expires_at = expires_at
        job.last_heartbeat_at = current_time
        job.last_error = None
        job.failure_code = None
        job.failure_message = None
        job.failed_at = None
        document.status = "processing"
        document.processing_started_at = current_time
        document.failed_at = None
        db.commit()
        return JobLease(
            job_id=job.id,
            tenant_id=job.tenant_id,
            document_id=job.document_id,
            lease_token=token,
            attempts=job.attempts,
            lease_expires_at=expires_at,
        )
    except Exception:
        db.rollback()
        raise


def renew_job_lease(
    db: Session,
    *,
    job_id: UUID,
    lease_token: UUID,
    lease_seconds: int | None = None,
    now: datetime | None = None,
) -> bool:
    """Extend a lease only when its current token still owns the job."""
    current_time = _utcnow(now)
    lease_duration = _settings_value("ingestion_lease_seconds", lease_seconds)
    try:
        result = db.execute(
            update(IngestionJob)
            .where(
                IngestionJob.id == job_id,
                IngestionJob.lease_token == lease_token,
                IngestionJob.status == "processing",
                IngestionJob.lease_expires_at > current_time,
            )
            .values(
                lease_expires_at=current_time + timedelta(seconds=lease_duration),
                last_heartbeat_at=current_time,
            )
            .execution_options(synchronize_session=False)
        )
        db.commit()
        return result.rowcount == 1
    except Exception:
        db.rollback()
        raise


def complete_ingestion_job(
    db: Session,
    *,
    job_id: UUID,
    lease_token: UUID,
    now: datetime | None = None,
) -> bool:
    """Mark the job and document ready only when the lease token matches."""
    current_time = _utcnow(now)
    try:
        row = db.execute(
            _lease_query(job_id=job_id, lease_token=lease_token, now=current_time)
        ).first()
        if row is None:
            db.rollback()
            return False
        job, document = row
        job.status = "ready"
        job.failed_at = None
        job.failure_code = None
        job.failure_message = None
        _clear_lease(job)
        document.status = "ready"
        document.ready_at = current_time
        document.failed_at = None
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def fail_ingestion_job(
    db: Session,
    *,
    job_id: UUID,
    lease_token: UUID,
    error: BaseException | FailureClassification,
    max_attempts: int | None = None,
    retry_base_seconds: int | None = None,
    retry_max_seconds: int | None = None,
    now: datetime | None = None,
) -> FailureResult | None:
    """Record a fenced failure and either retry with bounded backoff or fail."""
    current_time = _utcnow(now)
    attempt_limit = _settings_value("ingestion_max_attempts", max_attempts)
    base_delay = _settings_value("ingestion_retry_base_seconds", retry_base_seconds)
    max_delay = _settings_value("ingestion_retry_max_seconds", retry_max_seconds)
    if max_delay < base_delay:
        raise ValueError("retry_max_seconds must be at least retry_base_seconds")
    classification = (
        error if isinstance(error, FailureClassification) else classify_failure(error)
    )
    try:
        row = db.execute(
            _lease_query(job_id=job_id, lease_token=lease_token, now=current_time)
        ).first()
        if row is None:
            db.rollback()
            return None
        job, document = row
        should_retry = classification.retryable and job.attempts < attempt_limit
        if should_retry:
            delay = min(max_delay, base_delay * (2 ** max(job.attempts - 1, 0)))
            run_after = current_time + timedelta(seconds=delay)
            job.status = "queued"
            job.run_after = run_after
            job.failure_code = classification.code
            job.failure_message = classification.message
            job.last_error = classification.message
            job.failed_at = None
            document.status = "queued"
            document.failed_at = None
            _clear_lease(job)
            result_status = "queued"
        else:
            run_after = None
            job.status = "failed"
            job.failure_code = (
                classification.code
                if not classification.retryable
                else "max_attempts_exceeded"
            )
            job.failure_message = (
                classification.message
                if not classification.retryable
                else "Ingestion failed after the maximum number of attempts."
            )
            job.last_error = classification.message
            job.failed_at = current_time
            document.status = "failed"
            document.failed_at = current_time
            _clear_lease(job)
            result_status = "failed"
        db.commit()
        return FailureResult(
            classification=classification,
            status=result_status,
            attempts=job.attempts,
            run_after=run_after,
        )
    except Exception:
        db.rollback()
        raise


def finalize_ingestion(
    db: Session,
    *,
    job_id: UUID,
    lease_token: UUID,
    chunks: list[PersistedChunk],
    parser_version: str,
    chunker_version: str,
    embedding_model: str,
    embedding_revision: str,
    embedding_dimension: int,
    embedding_prefix: str,
    now: datetime | None = None,
) -> bool:
    """Replace a document's chunks and mark its job ready in one transaction."""
    current_time = _utcnow(now)
    try:
        row = db.execute(
            _lease_query(job_id=job_id, lease_token=lease_token, now=current_time)
        ).first()
        if row is None:
            db.rollback()
            return False
        job, document = row
        db.execute(
            delete(Chunk).where(
                Chunk.tenant_id == job.tenant_id,
                Chunk.document_id == job.document_id,
            )
        )
        db.add_all(
            [
                Chunk(
                    tenant_id=job.tenant_id,
                    document_id=job.document_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    allowed_roles=chunk.allowed_roles,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    heading_path=chunk.heading_path,
                    source_start=chunk.source_start,
                    source_end=chunk.source_end,
                    block_types=chunk.block_types,
                    content_token_count=chunk.content_token_count,
                    embedding_token_count=chunk.embedding_token_count,
                    parser_version=chunk.parser_version,
                    chunker_version=chunk.chunker_version,
                    content_hash=chunk.content_hash,
                    embedding=chunk.embedding,
                    embedding_model=chunk.embedding_model,
                    embedding_revision=chunk.embedding_revision,
                    embedding_dimension=chunk.embedding_dimension,
                    embedding_prefix=chunk.embedding_prefix,
                    embedding_input_hash=chunk.embedding_input_hash,
                )
                for chunk in chunks
            ]
        )
        document.parser_version = parser_version
        document.chunker_version = chunker_version
        document.embedding_model = embedding_model
        document.embedding_revision = embedding_revision
        document.embedding_dimension = embedding_dimension
        document.embedding_prefix = embedding_prefix
        document.status = "ready"
        document.ready_at = current_time
        document.failed_at = None
        job.status = "ready"
        job.failed_at = None
        job.failure_code = None
        job.failure_message = None
        _clear_lease(job)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def request_reprocessing(
    db: Session,
    *,
    principal: Principal,
    document_id: UUID,
    action: str,
    now: datetime | None = None,
) -> tuple[Document, IngestionJob]:
    """Reset the existing job after applying object-level reprocessing policy."""
    if action not in {"retry", "reindex"}:
        raise ValueError("Unsupported reprocessing action")
    if principal.is_api_key:
        if action != "reindex":
            raise AppError(
                "forbidden", "You do not have permission to reprocess documents.", 403
            )
        require_api_key_scope(principal, "ingest")
    elif principal.role == "viewer":
        raise AppError(
            "forbidden", "You do not have permission to reprocess documents.", 403
        )
    conditions = [
        Document.id == document_id,
        Document.tenant_id == principal.tenant_id,
    ]
    if principal.role == "editor" or principal.is_api_key:
        conditions.append(Document.allowed_roles.overlap(list(principal.acl_roles)))
    row = db.execute(
        select(Document, IngestionJob)
        .join(
            IngestionJob,
            and_(
                IngestionJob.document_id == Document.id,
                IngestionJob.tenant_id == Document.tenant_id,
            ),
        )
        .where(*conditions)
        .with_for_update(of=_DOCUMENT_JOB_LOCK_ORDER)
    ).first()
    if row is None:
        raise AppError("not_found", "Document not found.", 404)
    document, job = row
    allowed_statuses = {"failed"} if action == "retry" else {"ready", "failed"}
    if document.status not in allowed_statuses or job.status != document.status:
        raise AppError("conflict", "The document is not in a reprocessable state.", 409)
    current_time = _utcnow(now)
    job.status = "queued"
    job.attempts = 0
    job.run_after = current_time
    job.failure_code = None
    job.failure_message = None
    job.last_error = None
    job.failed_at = None
    job.locked_at = None
    job.lease_token = None
    job.lease_expires_at = None
    job.last_heartbeat_at = None
    document.status = "queued"
    document.processing_started_at = None
    document.ready_at = None
    document.failed_at = None
    db.flush()
    return document, job


@dataclass(frozen=True, slots=True)
class ProcessingOutcome:
    status: str
    attempts: int
    failure_code: str | None = None


class LeaseLostError(RuntimeError):
    """Raised when a worker no longer owns its processing lease."""


def _raise_if_lease_lost(lease_lost: Callable[[], bool] | None) -> None:
    if lease_lost is not None and lease_lost():
        raise LeaseLostError


def process_claimed_job(
    db: Session,
    *,
    lease: JobLease,
    storage,
    embedding_service,
    lease_lost: Callable[[], bool] | None = None,
    now: datetime | None = None,
) -> ProcessingOutcome:
    """Run parsing and embedding outside the final atomic replacement transaction."""
    from talipot.core.config import EMBEDDING_DIMENSION
    from talipot.models.collection import Collection
    from talipot.services.chunking import chunk_blocks
    from talipot.services.embeddings import ChunkEmbeddingInput
    from talipot.services.parsers import ParserLimits, parse_document_bounded

    settings = get_settings()
    document = db.scalar(
        select(Document).where(
            Document.id == lease.document_id,
            Document.tenant_id == lease.tenant_id,
        )
    )
    collection = db.scalar(
        select(Collection).where(
            Collection.id == document.collection_id if document else False,
            Collection.tenant_id == lease.tenant_id,
        )
    )
    try:
        if document is None or collection is None:
            raise AppError(
                "storage_unavailable", "Document storage is unavailable.", 503
            )
        raw = storage.read(document.storage_key, max_bytes=settings.parser_max_bytes)
        _raise_if_lease_lost(lease_lost)
        blocks = parse_document_bounded(
            raw,
            media_type=document.mime_type,
            filename=document.original_filename,
            limits=ParserLimits(
                max_bytes=settings.parser_max_bytes,
                max_blocks=settings.parser_max_blocks,
                max_text_chars=settings.parser_max_bytes,
            ),
            timeout_seconds=settings.parser_timeout_seconds,
        )
        _raise_if_lease_lost(lease_lost)
        chunks = chunk_blocks(
            blocks,
            chunk_size=collection.chunk_size,
            chunk_overlap=collection.chunk_overlap,
            max_chunks=settings.chunker_max_chunks,
            chunker_version=settings.chunker_version,
        )
        _raise_if_lease_lost(lease_lost)
        inputs = [
            ChunkEmbeddingInput(
                content=chunk.content,
                title=document.title,
                heading_path=chunk.heading_path,
            )
            for chunk in chunks
        ]
        embeddings = embedding_service.embed(inputs)
        _raise_if_lease_lost(lease_lost)
        if len(embeddings) != len(chunks):
            raise RuntimeError("incomplete embedding result")
        persisted = [
            PersistedChunk(
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                allowed_roles=list(document.allowed_roles),
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                heading_path=list(chunk.heading_path),
                source_start=chunk.source_start or 0,
                source_end=chunk.source_end or chunk.source_start or 0,
                block_types=list(chunk.block_types),
                content_token_count=max(chunk.content_token_count, 1),
                embedding_token_count=embeddings[index].embedding_token_count,
                parser_version=chunk.parser_version,
                chunker_version=chunk.chunker_version,
                content_hash=chunk.content_hash,
                embedding=embeddings[index].embedding,
                embedding_model=embeddings[index].embedding_model,
                embedding_revision=embeddings[index].embedding_revision,
                embedding_dimension=embeddings[index].embedding_dimension,
                embedding_prefix=embeddings[index].embedding_prefix,
                embedding_input_hash=embeddings[index].embedding_input_hash,
            )
            for index, chunk in enumerate(chunks)
        ]
        _raise_if_lease_lost(lease_lost)
        if not finalize_ingestion(
            db,
            job_id=lease.job_id,
            lease_token=lease.lease_token,
            chunks=persisted,
            parser_version=(blocks[0].parser_version if blocks else "parser-v1"),
            chunker_version=settings.chunker_version,
            embedding_model=settings.embedding_model,
            embedding_revision=settings.embedding_revision,
            embedding_dimension=EMBEDDING_DIMENSION,
            embedding_prefix=settings.embedding_prefix,
            now=now,
        ):
            return ProcessingOutcome("stale", lease.attempts)
        return ProcessingOutcome("ready", lease.attempts)
    except LeaseLostError:
        return ProcessingOutcome("stale", lease.attempts)
    except Exception as error:
        classification = classify_failure(error)
        failure = fail_ingestion_job(
            db,
            job_id=lease.job_id,
            lease_token=lease.lease_token,
            error=classification,
            now=now,
        )
        if failure is None:
            return ProcessingOutcome("stale", lease.attempts, classification.code)
        return ProcessingOutcome(failure.status, failure.attempts, classification.code)


# Short aliases keep worker call sites terse without duplicating queue behavior.
claim_job = claim_next_job
renew_lease = renew_job_lease
complete_job = complete_ingestion_job
record_failure = fail_ingestion_job
