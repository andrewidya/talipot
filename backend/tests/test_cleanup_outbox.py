from datetime import UTC, datetime, timedelta
from uuid import uuid4

from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox
from talipot.models.tenant import Tenant
from talipot.services.cleanup_outbox import PostgresCleanupQueue


def _create_tenant(db_session, *, name: str) -> Tenant:
    tenant = Tenant(id=uuid4(), name=name, slug=f"{name}-{uuid4().hex[:8]}")
    db_session.add(tenant)
    db_session.flush()
    return tenant


def _intent_ids(db_session):
    return db_session.scalars(DocumentCleanupOutbox.__table__.select()).all()


def test_enqueue_is_idempotent_per_tenant_document(db_session) -> None:
    queue = PostgresCleanupQueue(db_session)
    tenant_id = _create_tenant(db_session, name="idempotent").id
    document_id = uuid4()
    now = datetime.now(UTC)

    first = queue.enqueue(
        tenant_id=tenant_id,
        document_id=document_id,
        storage_key="tenant/document.raw",
        now=now,
    )
    second = queue.enqueue(
        tenant_id=tenant_id,
        document_id=document_id,
        storage_key="different.raw",
        now=now,
    )
    db_session.commit()

    assert first.intent_id == second.intent_id
    assert second.storage_key == "tenant/document.raw"
    assert len(_intent_ids(db_session)) == 1


def test_claims_are_tenant_scoped_and_stale_completion_is_rejected(db_session) -> None:
    queue = PostgresCleanupQueue(db_session)
    first_tenant = _create_tenant(db_session, name="first").id
    second_tenant = _create_tenant(db_session, name="second").id
    document_id = uuid4()
    now = datetime.now(UTC)
    queue.enqueue(
        tenant_id=first_tenant,
        document_id=document_id,
        storage_key="first.raw",
        now=now,
    )
    queue.enqueue(
        tenant_id=second_tenant,
        document_id=uuid4(),
        storage_key="second.raw",
        now=now,
    )
    db_session.commit()

    lease = queue.claim_next(
        tenant_id=first_tenant,
        lease_seconds=60,
        now=now,
    )
    assert lease is not None
    assert lease.tenant_id == first_tenant
    assert not queue.complete(
        intent_id=lease.intent_id,
        lease_token=uuid4(),
        now=now,
    )
    assert queue.complete(
        intent_id=lease.intent_id,
        lease_token=lease.lease_token,
        now=now,
    )


def test_expired_lease_can_be_reclaimed_without_duplicate_effects(db_session) -> None:
    queue = PostgresCleanupQueue(db_session)
    now = datetime.now(UTC)
    tenant = _create_tenant(db_session, name="expired")
    intent = queue.enqueue(
        tenant_id=tenant.id,
        document_id=uuid4(),
        storage_key="expired.raw",
        now=now,
    )
    db_session.commit()
    first = queue.claim_next(lease_seconds=1, now=now)
    assert first is not None

    second = queue.claim_next(
        lease_seconds=60,
        now=now + timedelta(seconds=2),
    )
    assert second is not None
    assert second.intent_id == intent.intent_id
    assert second.lease_token != first.lease_token
    assert not queue.complete(
        intent_id=second.intent_id,
        lease_token=first.lease_token,
        now=now + timedelta(seconds=2),
    )
    assert queue.complete(
        intent_id=second.intent_id,
        lease_token=second.lease_token,
        now=now + timedelta(seconds=2),
    )
    assert not queue.complete(
        intent_id=second.intent_id,
        lease_token=first.lease_token,
        now=now + timedelta(seconds=3),
    )


def test_active_cleanup_lease_can_be_renewed_with_token_fencing(db_session) -> None:
    queue = PostgresCleanupQueue(db_session)
    now = datetime.now(UTC)
    tenant = _create_tenant(db_session, name="renew")
    queue.enqueue(
        tenant_id=tenant.id,
        document_id=uuid4(),
        storage_key="renew.raw",
        now=now,
    )
    db_session.commit()
    lease = queue.claim_next(lease_seconds=10, now=now)
    assert lease is not None

    assert queue.renew(
        intent_id=lease.intent_id,
        lease_token=lease.lease_token,
        lease_seconds=60,
        now=now + timedelta(seconds=5),
    )
    intent = db_session.get(DocumentCleanupOutbox, lease.intent_id)
    assert intent is not None
    assert intent.lease_expires_at == now + timedelta(seconds=65)
    assert not queue.renew(
        intent_id=lease.intent_id,
        lease_token=uuid4(),
        lease_seconds=60,
        now=now + timedelta(seconds=5),
    )


def test_failure_returns_to_pending_with_bounded_backoff(db_session) -> None:
    queue = PostgresCleanupQueue(db_session)
    now = datetime.now(UTC)
    tenant = _create_tenant(db_session, name="retry")
    queue.enqueue(
        tenant_id=tenant.id,
        document_id=uuid4(),
        storage_key="retry.raw",
        now=now,
    )
    db_session.commit()
    lease = queue.claim_next(lease_seconds=60, now=now)
    assert lease is not None

    assert queue.fail(
        intent_id=lease.intent_id,
        lease_token=lease.lease_token,
        failure_code="storage_unavailable",
        failure_message="x" * 500,
        retry_base_seconds=10,
        retry_max_seconds=30,
        now=now,
    )
    intent = db_session.get(DocumentCleanupOutbox, lease.intent_id)
    assert intent is not None
    assert intent.status == "pending"
    assert intent.failure_code == "storage_unavailable"
    assert len(intent.failure_message or "") == 256
    assert intent.run_after == now + timedelta(seconds=10)
