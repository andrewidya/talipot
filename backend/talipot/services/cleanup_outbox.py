from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox


@dataclass(frozen=True, slots=True)
class CleanupLease:
    intent_id: UUID
    tenant_id: UUID
    document_id: UUID
    storage_key: str
    lease_token: UUID
    attempts: int
    lease_expires_at: datetime


@dataclass(frozen=True, slots=True)
class CleanupIntent:
    intent_id: UUID
    tenant_id: UUID
    document_id: UUID
    storage_key: str
    status: str
    attempts: int
    run_after: datetime
    created_at: datetime
    failure_code: str | None


class CleanupQueueSource(Protocol):
    """Renewal may run on a separate thread and must not commit caller work."""

    def enqueue(
        self,
        *,
        tenant_id: UUID,
        document_id: UUID,
        storage_key: str,
        now: datetime | None = None,
    ) -> CleanupIntent: ...

    def claim_next(
        self,
        *,
        tenant_id: UUID | None = None,
        lease_seconds: int = 300,
        now: datetime | None = None,
    ) -> CleanupLease | None: ...

    def renew(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        lease_seconds: int,
        now: datetime | None = None,
    ) -> bool: ...

    def complete(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        now: datetime | None = None,
    ) -> bool: ...

    def fail(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        failure_code: str,
        failure_message: str,
        retry_base_seconds: int = 30,
        retry_max_seconds: int = 3600,
        now: datetime | None = None,
    ) -> bool: ...


def _utcnow(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _validate_positive(name: str, value: int) -> int:
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _bounded_text(value: str, maximum: int) -> str:
    return value[:maximum]


def _to_cleanup_intent(intent: DocumentCleanupOutbox) -> CleanupIntent:
    return CleanupIntent(
        intent_id=intent.id,
        tenant_id=intent.tenant_id,
        document_id=intent.document_id,
        storage_key=intent.storage_key,
        status=intent.status,
        attempts=intent.attempts,
        run_after=intent.run_after,
        created_at=intent.created_at,
        failure_code=intent.failure_code,
    )


class PostgresCleanupQueue:
    """PostgreSQL-backed durable queue source for cleanup intents."""

    def __init__(self, db: Session) -> None:
        self.db = db
        bind = db.get_bind()
        self.engine = bind.engine if isinstance(bind, Connection) else bind

    def enqueue(
        self,
        *,
        tenant_id: UUID,
        document_id: UUID,
        storage_key: str,
        now: datetime | None = None,
    ) -> CleanupIntent:
        db = self.db
        current_time = _utcnow(now)
        statement = (
            insert(DocumentCleanupOutbox)
            .values(
                tenant_id=tenant_id,
                document_id=document_id,
                storage_key=storage_key,
                status="pending",
                attempts=0,
                run_after=current_time,
                created_at=current_time,
                updated_at=current_time,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    DocumentCleanupOutbox.tenant_id,
                    DocumentCleanupOutbox.document_id,
                ]
            )
            .returning(DocumentCleanupOutbox.id)
        )
        intent_id = db.scalar(statement)
        if intent_id is None:
            intent = db.scalar(
                select(DocumentCleanupOutbox).where(
                    DocumentCleanupOutbox.tenant_id == tenant_id,
                    DocumentCleanupOutbox.document_id == document_id,
                )
            )
            if intent is None:
                raise RuntimeError("cleanup intent conflict could not be resolved")
            return _to_cleanup_intent(intent)
        return _to_cleanup_intent(db.get_one(DocumentCleanupOutbox, intent_id))

    def claim_next(
        self,
        *,
        tenant_id: UUID | None = None,
        lease_seconds: int = 300,
        now: datetime | None = None,
    ) -> CleanupLease | None:
        db = self.db
        current_time = _utcnow(now)
        lease_duration = _validate_positive("lease_seconds", lease_seconds)
        self._reclaim_expired(db, tenant_id=tenant_id, now=current_time)
        conditions = [
            DocumentCleanupOutbox.status == "pending",
            DocumentCleanupOutbox.run_after <= current_time,
        ]
        if tenant_id is not None:
            conditions.append(DocumentCleanupOutbox.tenant_id == tenant_id)
        statement = (
            select(DocumentCleanupOutbox)
            .where(*conditions)
            .execution_options(populate_existing=True)
            .order_by(DocumentCleanupOutbox.run_after, DocumentCleanupOutbox.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        intent = db.scalar(statement)
        if intent is None:
            db.commit()
            return None
        lease_token = uuid4()
        expires_at = current_time + timedelta(seconds=lease_duration)
        intent.status = "processing"
        intent.attempts += 1
        intent.lease_token = lease_token
        intent.lease_expires_at = expires_at
        intent.updated_at = current_time
        db.commit()
        return CleanupLease(
            intent_id=intent.id,
            tenant_id=intent.tenant_id,
            document_id=intent.document_id,
            storage_key=intent.storage_key,
            lease_token=lease_token,
            attempts=intent.attempts,
            lease_expires_at=expires_at,
        )

    def complete(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        now: datetime | None = None,
    ) -> bool:
        db = self.db
        intent = self._lock_intent(db, intent_id)
        current_time = _utcnow(now)
        if intent is None or not self._lease_is_valid(
            intent, lease_token, current_time
        ):
            db.rollback()
            return False
        intent.status = "completed"
        intent.lease_token = None
        intent.lease_expires_at = None
        intent.completed_at = current_time
        intent.updated_at = current_time
        db.commit()
        return True

    def renew(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        lease_seconds: int,
        now: datetime | None = None,
    ) -> bool:
        lease_duration = _validate_positive("lease_seconds", lease_seconds)
        # A heartbeat must not release the storage-key lock held by the caller.
        with Session(bind=self.engine) as heartbeat_db:
            intent = self._lock_intent(heartbeat_db, intent_id)
            current_time = _utcnow(now)
            if intent is None or not self._lease_is_valid(
                intent, lease_token, current_time
            ):
                return False
            intent.lease_expires_at = current_time + timedelta(seconds=lease_duration)
            intent.updated_at = current_time
            heartbeat_db.commit()
            return True

    def fail(
        self,
        *,
        intent_id: UUID,
        lease_token: UUID,
        failure_code: str,
        failure_message: str,
        retry_base_seconds: int = 30,
        retry_max_seconds: int = 3600,
        now: datetime | None = None,
    ) -> bool:
        db = self.db
        base_delay = _validate_positive("retry_base_seconds", retry_base_seconds)
        max_delay = _validate_positive("retry_max_seconds", retry_max_seconds)
        if max_delay < base_delay:
            raise ValueError("retry_max_seconds must be at least retry_base_seconds")
        intent = self._lock_intent(db, intent_id)
        current_time = _utcnow(now)
        if intent is None or not self._lease_is_valid(
            intent, lease_token, current_time
        ):
            db.rollback()
            return False
        delay = min(max_delay, base_delay * (2 ** min(intent.attempts - 1, 20)))
        intent.status = "pending"
        intent.lease_token = None
        intent.lease_expires_at = None
        intent.failure_code = _bounded_text(failure_code, 64)
        intent.failure_message = _bounded_text(failure_message, 256)
        intent.run_after = current_time + timedelta(seconds=delay)
        intent.updated_at = current_time
        db.commit()
        return True

    def _reclaim_expired(
        self,
        db: Session,
        *,
        tenant_id: UUID | None,
        now: datetime,
    ) -> int:
        conditions = [
            DocumentCleanupOutbox.status == "processing",
            DocumentCleanupOutbox.lease_expires_at <= now,
        ]
        if tenant_id is not None:
            conditions.append(DocumentCleanupOutbox.tenant_id == tenant_id)
        result = db.execute(
            update(DocumentCleanupOutbox)
            .where(*conditions)
            .values(
                status="pending",
                lease_token=None,
                lease_expires_at=None,
                updated_at=now,
            )
        )
        return result.rowcount

    @staticmethod
    def _lock_intent(db: Session, intent_id: UUID) -> DocumentCleanupOutbox | None:
        return db.scalar(
            select(DocumentCleanupOutbox)
            .where(DocumentCleanupOutbox.id == intent_id)
            .execution_options(populate_existing=True)
            .with_for_update()
        )

    @staticmethod
    def _lease_is_valid(
        intent: DocumentCleanupOutbox,
        lease_token: UUID,
        now: datetime,
    ) -> bool:
        return (
            intent.status == "processing"
            and intent.lease_token == lease_token
            and intent.lease_expires_at is not None
            and intent.lease_expires_at > now
        )


def enqueue_cleanup_intent(
    db: Session,
    *,
    tenant_id: UUID,
    document_id: UUID,
    storage_key: str,
    now: datetime | None = None,
) -> CleanupIntent:
    return PostgresCleanupQueue(db).enqueue(
        tenant_id=tenant_id,
        document_id=document_id,
        storage_key=storage_key,
        now=now,
    )


def claim_cleanup_intent(
    db: Session,
    *,
    tenant_id: UUID | None = None,
    lease_seconds: int = 300,
    now: datetime | None = None,
) -> CleanupLease | None:
    return PostgresCleanupQueue(db).claim_next(
        tenant_id=tenant_id,
        lease_seconds=lease_seconds,
        now=now,
    )
