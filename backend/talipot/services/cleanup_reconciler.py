from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from threading import Event, Thread
from typing import Protocol
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from talipot.models.document import Document
from talipot.services.cleanup_outbox import (
    CleanupLease,
    CleanupQueueSource,
    PostgresCleanupQueue,
)

STORAGE_FAILURE_CODE = "storage_unavailable"


class CleanupStorage(Protocol):
    def delete(self, storage_key: str) -> None: ...


def lock_storage_key(db: Session, storage_key: str) -> None:
    """Serialize document creation and cleanup for one server-generated key."""
    db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(storage_key, 0)))
    )


class DocumentCleanupReconciler:
    def __init__(
        self,
        *,
        queue: CleanupQueueSource | None = None,
        storage: CleanupStorage,
        lease_seconds: int = 300,
        retry_base_seconds: int = 30,
        retry_max_seconds: int = 3600,
        on_failure: Callable[[str], None] | None = None,
    ) -> None:
        self.queue = queue
        self.storage = storage
        self.lease_seconds = lease_seconds
        self.retry_base_seconds = retry_base_seconds
        self.retry_max_seconds = retry_max_seconds
        self.on_failure = on_failure

    def reconcile_once(
        self,
        db: Session,
        *,
        tenant_id: UUID | None = None,
        now: datetime | None = None,
    ) -> bool:
        queue = self.queue or PostgresCleanupQueue(db)
        lease = queue.claim_next(
            tenant_id=tenant_id,
            lease_seconds=self.lease_seconds,
            now=now,
        )
        if lease is None:
            return False
        try:
            lock_storage_key(db, lease.storage_key)
            return self._reconcile_locked(db, queue, lease, now)
        finally:
            # External queue adapters do not own the storage-lock transaction.
            db.rollback()

    def _reconcile_locked(
        self,
        db: Session,
        queue: CleanupQueueSource,
        lease: CleanupLease,
        now: datetime | None,
    ) -> bool:
        has_reference = self._has_remaining_reference(
            db, lease.tenant_id, lease.document_id, lease.storage_key
        )
        if not has_reference:
            if not self._renew_once(queue, lease, now=now):
                return False
            renewal_lost, storage_failed = self._delete_with_lease_heartbeat(
                queue, lease
            )
            if renewal_lost:
                return False
            if storage_failed:
                return self._retry_storage_failure(queue, lease, now)
        return queue.complete(
            intent_id=lease.intent_id,
            lease_token=lease.lease_token,
            now=now,
        )

    def _retry_storage_failure(
        self, queue: CleanupQueueSource, lease: CleanupLease, now: datetime | None
    ) -> bool:
        retried = queue.fail(
            intent_id=lease.intent_id,
            lease_token=lease.lease_token,
            failure_code=STORAGE_FAILURE_CODE,
            failure_message="Document storage is temporarily unavailable.",
            retry_base_seconds=self.retry_base_seconds,
            retry_max_seconds=self.retry_max_seconds,
            now=now,
        )
        if retried and self.on_failure is not None:
            self.on_failure(STORAGE_FAILURE_CODE)
        return retried

    def _delete_with_lease_heartbeat(
        self,
        queue: CleanupQueueSource,
        lease: CleanupLease,
    ) -> tuple[bool, bool]:
        renewal_lost = Event()
        stop_heartbeat = Event()
        heartbeat_thread = Thread(
            target=self._renew_lease,
            args=(queue, lease, stop_heartbeat, renewal_lost),
            daemon=True,
            name=f"cleanup-lease-{lease.intent_id}",
        )
        heartbeat_thread.start()
        storage_failed = False
        try:
            self.storage.delete(lease.storage_key)
        except FileNotFoundError:
            pass
        except Exception:
            storage_failed = True
        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)
        return renewal_lost.is_set() or heartbeat_thread.is_alive(), storage_failed

    def _renew_once(
        self,
        queue: CleanupQueueSource,
        lease: CleanupLease,
        *,
        now: datetime | None = None,
    ) -> bool:
        return queue.renew(
            intent_id=lease.intent_id,
            lease_token=lease.lease_token,
            lease_seconds=self.lease_seconds,
            now=now,
        )

    def _renew_lease(
        self,
        queue: CleanupQueueSource,
        lease: CleanupLease,
        stop_event: Event,
        renewal_lost: Event,
    ) -> None:
        try:
            while not stop_event.wait(self.lease_seconds / 3):
                if not self._renew_once(queue, lease):
                    renewal_lost.set()
                    return
        except Exception:
            renewal_lost.set()

    @staticmethod
    def _has_remaining_reference(
        db: Session,
        tenant_id: UUID,
        document_id: UUID,
        storage_key: str,
    ) -> bool:
        return bool(
            db.scalar(
                select(
                    exists().where(
                        Document.tenant_id == tenant_id,
                        Document.storage_key == storage_key,
                        Document.id != document_id,
                    )
                )
            )
        )


__all__ = ["DocumentCleanupReconciler"]
