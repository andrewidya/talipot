from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from talipot.services.embeddings import EmbeddingGenerationError
from talipot.services.ingestion import (
    claim_next_job,
    complete_ingestion_job,
    fail_ingestion_job,
    reclaim_stale_jobs,
    renew_job_lease,
)
from talipot.services.parsers import ParserError


def _seed_job(test_engine):
    suffix = uuid4().hex
    with test_engine.begin() as connection:
        tenant_id = connection.scalar(
            text(
                """
                INSERT INTO tenants (name, slug)
                VALUES (:name, :slug)
                RETURNING id
                """
            ),
            {"name": f"Queue {suffix}", "slug": f"queue-{suffix}"},
        )
        collection_id = connection.scalar(
            text(
                """
                INSERT INTO collections (tenant_id, name)
                VALUES (:tenant_id, :name)
                RETURNING id
                """
            ),
            {"tenant_id": tenant_id, "name": f"Documents {suffix}"},
        )
        document_id = connection.scalar(
            text(
                """
                INSERT INTO documents (
                    tenant_id, collection_id, title, original_filename, mime_type,
                    size_bytes, content_hash, storage_key, allowed_roles
                )
                VALUES (
                    :tenant_id, :collection_id, 'Queue test', 'queue.txt',
                    'text/plain', 4, :content_hash, :storage_key, ARRAY['public']
                )
                RETURNING id
                """
            ),
            {
                "tenant_id": tenant_id,
                "collection_id": collection_id,
                "content_hash": suffix.ljust(64, "0"),
                "storage_key": f"{tenant_id}/{suffix}",
            },
        )
        job_id = connection.scalar(
            text(
                """
                INSERT INTO ingestion_jobs (tenant_id, document_id)
                VALUES (:tenant_id, :document_id)
                RETURNING id
                """
            ),
            {"tenant_id": tenant_id, "document_id": document_id},
        )
    return tenant_id, document_id, job_id


def _session_factory(test_engine):
    return sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


def test_concurrent_workers_claim_a_job_once(test_engine) -> None:
    tenant_id, _, _ = _seed_job(test_engine)
    factory = _session_factory(test_engine)
    barrier = Barrier(2)

    def claim():
        with factory() as session:
            barrier.wait()
            return claim_next_job(
                session,
                tenant_id=tenant_id,
                lease_seconds=60,
                stale_timeout_seconds=120,
                now=datetime.now(UTC),
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        leases = list(executor.map(lambda _: claim(), range(2)))

    assert sum(lease is not None for lease in leases) == 1


def test_lease_renewal_and_successful_completion_are_fenced(
    test_engine, db_session: Session
) -> None:
    _, _, job_id = _seed_job(test_engine)
    now = datetime.now(UTC)
    lease = claim_next_job(
        db_session,
        lease_seconds=60,
        stale_timeout_seconds=120,
        now=now,
    )
    assert lease is not None
    assert renew_job_lease(
        db_session,
        job_id=job_id,
        lease_token=lease.lease_token,
        lease_seconds=60,
        now=now + timedelta(seconds=1),
    )
    assert complete_ingestion_job(
        db_session,
        job_id=job_id,
        lease_token=lease.lease_token,
        now=now + timedelta(seconds=2),
    )

    row = db_session.execute(
        text(
            """
            SELECT jobs.status AS job_status, documents.status AS document_status
            FROM ingestion_jobs AS jobs
            JOIN documents ON documents.id = jobs.document_id
            WHERE jobs.id = :job_id
            """
        ),
        {"job_id": job_id},
    ).one()
    assert row.job_status == "ready"
    assert row.document_status == "ready"


def test_stale_reclaim_fences_old_worker(test_engine, db_session: Session) -> None:
    _, document_id, job_id = _seed_job(test_engine)
    old_token = uuid4()
    now = datetime.now(UTC)
    stale_at = now - timedelta(seconds=60)
    db_session.execute(
        text(
            """
            UPDATE documents
            SET status = 'processing', processing_started_at = :stale_at
            WHERE id = :document_id
            """
        ),
        {"document_id": document_id, "stale_at": stale_at},
    )
    db_session.execute(
        text(
            """
            UPDATE ingestion_jobs
            SET status = 'processing', locked_at = :stale_at,
                lease_token = :old_token, lease_expires_at = :expired_at,
                last_heartbeat_at = :stale_at, attempts = 1
            WHERE id = :job_id
            """
        ),
        {
            "job_id": job_id,
            "old_token": old_token,
            "stale_at": stale_at,
            "expired_at": now - timedelta(seconds=1),
        },
    )
    db_session.commit()

    assert not renew_job_lease(
        db_session,
        job_id=job_id,
        lease_token=old_token,
        lease_seconds=60,
        now=now,
    )
    assert not complete_ingestion_job(
        db_session, job_id=job_id, lease_token=old_token, now=now
    )
    assert (
        reclaim_stale_jobs(
            db_session,
            stale_timeout_seconds=30,
            max_attempts=3,
            now=now,
        )
        == 1
    )
    assert not complete_ingestion_job(
        db_session, job_id=job_id, lease_token=old_token, now=now
    )
    new_lease = claim_next_job(
        db_session,
        lease_seconds=60,
        stale_timeout_seconds=30,
        max_attempts=3,
        now=now,
    )
    assert new_lease is not None
    assert new_lease.lease_token != old_token
    assert new_lease.attempts == 2


def test_transient_failures_backoff_and_stop_at_max_attempts(
    test_engine, db_session: Session
) -> None:
    _, _, job_id = _seed_job(test_engine)
    now = datetime.now(UTC)
    first = claim_next_job(
        db_session,
        lease_seconds=60,
        stale_timeout_seconds=120,
        max_attempts=2,
        now=now,
    )
    assert first is not None
    first_failure = fail_ingestion_job(
        db_session,
        job_id=job_id,
        lease_token=first.lease_token,
        error=EmbeddingGenerationError("contains an internal path"),
        max_attempts=2,
        retry_base_seconds=10,
        retry_max_seconds=20,
        now=now,
    )
    assert first_failure is not None
    assert first_failure.status == "queued"
    assert first_failure.run_after == now + timedelta(seconds=10)

    db_session.execute(
        text("UPDATE ingestion_jobs SET run_after = :now WHERE id = :job_id"),
        {"job_id": job_id, "now": now - timedelta(seconds=1)},
    )
    db_session.commit()
    second = claim_next_job(
        db_session,
        lease_seconds=60,
        stale_timeout_seconds=120,
        max_attempts=2,
        now=now,
    )
    assert second is not None
    second_failure = fail_ingestion_job(
        db_session,
        job_id=job_id,
        lease_token=second.lease_token,
        error=EmbeddingGenerationError("another internal detail"),
        max_attempts=2,
        retry_base_seconds=10,
        retry_max_seconds=20,
        now=now,
    )
    assert second_failure is not None
    assert second_failure.status == "failed"
    assert second_failure.classification.code == "embedding_unavailable"

    row = db_session.execute(
        text(
            "SELECT status, failure_code, failure_message, last_error "
            "FROM ingestion_jobs WHERE id = :job_id"
        ),
        {"job_id": job_id},
    ).one()
    assert row.status == "failed"
    assert row.failure_code == "max_attempts_exceeded"
    assert "internal" not in row.failure_message
    assert "internal" not in row.last_error


def test_parser_failure_is_permanent_and_sanitized(
    test_engine, db_session: Session
) -> None:
    _, _, job_id = _seed_job(test_engine)
    lease = claim_next_job(
        db_session,
        lease_seconds=60,
        stale_timeout_seconds=120,
        now=datetime.now(UTC),
    )
    assert lease is not None
    result = fail_ingestion_job(
        db_session,
        job_id=job_id,
        lease_token=lease.lease_token,
        error=ParserError("parser_malformed", "/private/path and stack", 422),
        now=datetime.now(UTC),
    )
    assert result is not None
    assert result.status == "failed"
    assert not result.classification.retryable
    assert result.classification.code == "parser_malformed"

    row = db_session.execute(
        text(
            "SELECT status, failure_code, failure_message, last_error "
            "FROM ingestion_jobs WHERE id = :job_id"
        ),
        {"job_id": job_id},
    ).one()
    assert row.status == "failed"
    assert row.failure_code == "parser_malformed"
    assert "/private/path" not in row.failure_message
    assert "/private/path" not in row.last_error
