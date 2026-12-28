from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from talipot.core.config import Settings
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox
from talipot.models.tenant import Tenant
from talipot.services import cleanup_outbox, cleanup_reconciler
from talipot.services.cleanup_outbox import CleanupLease, PostgresCleanupQueue
from talipot.services.cleanup_reconciler import DocumentCleanupReconciler
from talipot.workers.main import CleanupWorker


class FakeStorage:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.deleted: list[str] = []

    def delete(self, storage_key: str) -> None:
        if self.error is not None:
            raise self.error
        self.deleted.append(storage_key)


def _tenant(db_session, name: str) -> Tenant:
    tenant = Tenant(id=uuid4(), name=name, slug=f"{name}-{uuid4().hex[:8]}")
    db_session.add(tenant)
    db_session.flush()
    return tenant


def _document(
    db_session,
    *,
    tenant: Tenant,
    storage_key: str,
) -> Document:
    collection = Collection(
        id=uuid4(),
        tenant_id=tenant.id,
        name=f"collection-{uuid4().hex[:8]}",
    )
    document = Document(
        id=uuid4(),
        tenant_id=tenant.id,
        collection_id=collection.id,
        title="Reference",
        original_filename="reference.txt",
        mime_type="text/plain",
        size_bytes=1,
        content_hash=uuid4().hex,
        storage_key=storage_key,
        allowed_roles=["viewer"],
    )
    db_session.add_all([collection, document])
    db_session.flush()
    return document


def _enqueue(db_session, tenant_id, document_id, storage_key, now):
    queue = PostgresCleanupQueue(db_session)
    intent = queue.enqueue(
        tenant_id=tenant_id,
        document_id=document_id,
        storage_key=storage_key,
        now=now,
    )
    db_session.commit()
    return intent


def test_reconciler_deletes_object_and_completes_intent(db_session) -> None:
    tenant = _tenant(db_session, "success")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "missing.raw", now)
    storage = FakeStorage()

    processed = DocumentCleanupReconciler(
        storage=storage,
        lease_seconds=60,
    ).reconcile_once(db_session, now=now)

    assert processed
    assert storage.deleted == ["missing.raw"]
    assert db_session.get(DocumentCleanupOutbox, intent.intent_id).status == "completed"


def test_reconciler_retries_storage_failure_without_leaking_exception(
    db_session,
) -> None:
    tenant = _tenant(db_session, "failure")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "unavailable.raw", now)
    storage = FakeStorage(error=OSError("sensitive storage detail"))
    failures = []

    processed = DocumentCleanupReconciler(
        storage=storage,
        lease_seconds=60,
        retry_base_seconds=10,
        retry_max_seconds=30,
        on_failure=failures.append,
    ).reconcile_once(db_session, now=now)

    assert processed
    outbox = db_session.get(DocumentCleanupOutbox, intent.intent_id)
    assert outbox.status == "pending"
    assert outbox.failure_code == "storage_unavailable"
    assert outbox.failure_message == "Document storage is temporarily unavailable."
    assert storage.deleted == []
    assert failures == ["storage_unavailable"]


def test_reconciler_preserves_shared_object_reference(db_session) -> None:
    tenant = _tenant(db_session, "shared")
    reference = _document(db_session, tenant=tenant, storage_key="shared.raw")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "shared.raw", now)
    storage = FakeStorage()

    processed = DocumentCleanupReconciler(storage=storage).reconcile_once(
        db_session,
        now=now,
    )

    assert processed
    assert reference.storage_key == "shared.raw"
    assert storage.deleted == []
    assert db_session.get(DocumentCleanupOutbox, intent.intent_id).status == "completed"


def test_lease_renewal_failure_marks_lease_lost() -> None:
    class FailingQueue:
        def renew(self, **_kwargs):
            raise RuntimeError("database unavailable")

    reconciler = DocumentCleanupReconciler(storage=FakeStorage(), lease_seconds=1)
    lease = CleanupLease(
        intent_id=uuid4(),
        tenant_id=uuid4(),
        document_id=uuid4(),
        storage_key="renew.raw",
        lease_token=uuid4(),
        attempts=1,
        lease_expires_at=datetime.now(UTC),
    )
    renewal_lost = Event()

    reconciler._renew_lease(FailingQueue(), lease, Event(), renewal_lost)

    assert renewal_lost.is_set()


def test_custom_queue_is_renewed_without_postgres_factories() -> None:
    class FakeQueue:
        renewed = False

        def renew(self, **_kwargs) -> bool:
            self.renewed = True
            return True

    class StopEvent:
        calls = 0

        def wait(self, _interval: float) -> bool:
            self.calls += 1
            return self.calls > 1

    queue = FakeQueue()
    reconciler = DocumentCleanupReconciler(storage=FakeStorage())
    lease = CleanupLease(
        intent_id=uuid4(),
        tenant_id=uuid4(),
        document_id=uuid4(),
        storage_key="renew.raw",
        lease_token=uuid4(),
        attempts=1,
        lease_expires_at=datetime.now(UTC),
    )

    reconciler._renew_lease(queue, lease, StopEvent(), Event())

    assert queue.renewed is True


def test_expiry_while_waiting_for_lock_prevents_delete(db_session, monkeypatch) -> None:
    tenant = _tenant(db_session, "expired")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "expired.raw", now)
    store = FakeStorage()
    real_lock = cleanup_reconciler.lock_storage_key

    def lock_after_expiry(db, storage_key):
        real_lock(db, storage_key)
        monkeypatch.setattr(
            cleanup_outbox, "_utcnow", lambda _: now + timedelta(seconds=61)
        )

    monkeypatch.setattr(cleanup_reconciler, "lock_storage_key", lock_after_expiry)

    assert not DocumentCleanupReconciler(
        storage=store, lease_seconds=60
    ).reconcile_once(db_session, now=now)
    assert store.deleted == []
    assert (
        db_session.get(DocumentCleanupOutbox, intent.intent_id).status == "processing"
    )


def test_expiry_during_delete_rejects_completion(db_session, monkeypatch) -> None:
    tenant = _tenant(db_session, "late-completion")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "late-completion.raw", now)

    class SlowStorage:
        def delete(self, _key):
            monkeypatch.setattr(
                cleanup_outbox, "_utcnow", lambda _: now + timedelta(seconds=61)
            )

    assert not DocumentCleanupReconciler(
        storage=SlowStorage(), lease_seconds=60
    ).reconcile_once(db_session)
    assert (
        db_session.get(DocumentCleanupOutbox, intent.intent_id).status == "processing"
    )


def test_heartbeat_keeps_storage_lock_until_delete_finishes(
    db_session, test_engine, monkeypatch
) -> None:
    tenant = _tenant(db_session, "storage-lock")
    now = datetime.now(UTC)
    intent = _enqueue(db_session, tenant.id, uuid4(), "locked.raw", now)
    session_factory = sessionmaker(bind=test_engine)
    attempting_upload_lock = Event()
    acquired_upload_lock = Event()
    heartbeat_renewed = Event()
    real_renew = PostgresCleanupQueue.renew

    def renew(queue, **kwargs):
        result = real_renew(queue, **kwargs)
        if kwargs["now"] is None and result:
            heartbeat_renewed.set()
        return result

    def acquire_upload_lock():
        with session_factory() as uploader:
            attempting_upload_lock.set()
            cleanup_reconciler.lock_storage_key(uploader, intent.storage_key)
            acquired_upload_lock.set()

    uploader = Thread(target=acquire_upload_lock, daemon=True)
    delete_held_lock = []

    class SlowStorage:
        def delete(self, _key):
            uploader.start()
            upload_started = attempting_upload_lock.wait(3)
            lease_renewed = heartbeat_renewed.wait(3)
            delete_held_lock.append(
                upload_started and lease_renewed and not acquired_upload_lock.wait(0.1)
            )

    monkeypatch.setattr(PostgresCleanupQueue, "renew", renew)

    try:
        assert DocumentCleanupReconciler(
            storage=SlowStorage(), lease_seconds=3
        ).reconcile_once(db_session, now=now)
        assert delete_held_lock == [True]
        assert acquired_upload_lock.wait(3)
    finally:
        if uploader.ident is not None:
            uploader.join(timeout=3)


def test_cleanup_worker_can_renew_with_all_processing_connections_in_use(
    db_session, tmp_path
) -> None:
    tenant = _tenant(db_session, "pool-budget")
    _enqueue(db_session, tenant.id, uuid4(), "pool-budget.raw", datetime.now(UTC))
    settings = Settings(cleanup_worker_concurrency=16, storage_path=str(tmp_path))
    worker = CleanupWorker(settings=settings)
    with worker.session_factory() as db:
        engine = db.get_bind()
        queue = PostgresCleanupQueue(db)
        lease = queue.claim_next(tenant_id=tenant.id, lease_seconds=60)
        assert lease is not None
        try:
            with ExitStack() as connections:
                cleanup_reconciler.lock_storage_key(db, lease.storage_key)
                for _ in range(settings.cleanup_worker_concurrency - 1):
                    busy = connections.enter_context(worker.session_factory())
                    cleanup_reconciler.lock_storage_key(busy, str(uuid4()))
                process_heartbeat = connections.enter_context(worker.session_factory())
                process_heartbeat.scalar(select(1))

                assert queue.renew(
                    intent_id=lease.intent_id,
                    lease_token=lease.lease_token,
                    lease_seconds=60,
                )
        finally:
            db.rollback()
            engine.dispose()
