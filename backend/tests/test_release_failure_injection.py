from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from talipot.core.errors import AppError
from talipot.core.ml_models import EmbeddingRuntimeError
from talipot.core.rbac import Principal
from talipot.models.audit_event import AuditEvent
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.services.api_keys import revoke_key, verify_api_key
from talipot.services.audit import record_event
from talipot.services.collections import create_collection
from talipot.services.ingestion import (
    claim_next_job,
    complete_ingestion_job,
    process_claimed_job,
    reclaim_stale_jobs,
)
from talipot.services.parsers import (
    _bounded_parser_process,
    parse_document_bounded,
)
from talipot.services.storage import LocalFileStorage
from talipot.workers.main import IngestionWorker


def _owner_principal(fixture) -> Principal:
    return Principal(
        user_id=fixture.users["owner"].id,
        tenant_id=fixture.tenant.id,
        role="owner",
        acl_roles=("public", "eng"),
    )


def test_database_commit_failure_rolls_back_a_job_claim(
    db_session, release_fixtures, monkeypatch
) -> None:
    fixture = release_fixtures["a"]
    queued_document = fixture.documents[1]

    def fail_commit() -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="database unavailable"):
        claim_next_job(db_session, tenant_id=fixture.tenant.id)

    job = db_session.scalar(
        select(IngestionJob).where(IngestionJob.document_id == queued_document.id)
    )
    document = db_session.get(Document, queued_document.id)
    assert job is not None
    assert document is not None
    assert job.status == "queued"
    assert document.status == "queued"
    assert job.lease_token is None


def test_model_loading_failure_keeps_worker_not_ready() -> None:
    def fail_loader():
        raise EmbeddingRuntimeError("configured model is unavailable")

    worker = IngestionWorker(runtime_loader=fail_loader)
    with pytest.raises(EmbeddingRuntimeError, match="unavailable"):
        worker.start()

    assert worker.ready is False
    with pytest.raises(RuntimeError, match="not ready"):
        worker.run_once()


def test_storage_write_and_read_failures_are_generic(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)

    class FailingSource:
        def read(self, _size: int) -> bytes:
            raise OSError("private storage path")

    with pytest.raises(AppError) as write_error:
        storage.put(
            tenant_id=uuid4(),
            content_hash="a" * 64,
            source=FailingSource(),
        )
    assert write_error.value.code == "internal_error"
    assert write_error.value.message == "Document storage is unavailable."
    assert "private storage path" not in write_error.value.message

    with pytest.raises(AppError) as read_error:
        storage.read("tenant/private-document-key", max_bytes=1024)
    assert read_error.value.code == "storage_unavailable"
    assert read_error.value.message == ("Document storage is temporarily unavailable.")
    assert "private-document-key" not in read_error.value.message


def test_parser_timeout_and_crash_are_sanitized(monkeypatch) -> None:
    with pytest.raises(AppError) as timeout_error:
        parse_document_bounded(
            "content",
            media_type="text/markdown",
            timeout_seconds=0.001,
        )
    assert timeout_error.value.code == "parser_timeout"
    assert "content" not in timeout_error.value.message

    class FakeConnection:
        def __init__(self) -> None:
            self.messages = []
            self.closed = False

        def send(self, message) -> None:
            self.messages.append(message)

        def close(self) -> None:
            self.closed = True

    def crash(*_args, **_kwargs):
        raise RuntimeError("parser secret and private path")

    connection = FakeConnection()
    monkeypatch.setattr("talipot.services.parsers.parse_document", crash)
    _bounded_parser_process(
        connection,
        b"synthetic content",
        "text/plain",
        "synthetic.txt",
        None,
    )
    assert connection.messages == [
        (
            "error",
            ("parser_malformed", "The document could not be parsed safely."),
        )
    ]
    assert connection.closed is True


def test_worker_mid_job_exit_fences_old_lease_without_ready_content(
    db_session, release_fixtures
) -> None:
    fixture = release_fixtures["a"]
    queued_document = fixture.documents[1]
    old_lease = claim_next_job(
        db_session,
        tenant_id=fixture.tenant.id,
        lease_seconds=30,
        stale_timeout_seconds=1,
    )
    assert old_lease is not None

    reclaimed_at = datetime.now(UTC) + timedelta(minutes=2)
    assert (
        reclaim_stale_jobs(
            db_session,
            tenant_id=fixture.tenant.id,
            stale_timeout_seconds=1,
            max_attempts=3,
            now=reclaimed_at,
        )
        == 1
    )
    assert (
        complete_ingestion_job(
            db_session,
            job_id=old_lease.job_id,
            lease_token=old_lease.lease_token,
            now=reclaimed_at,
        )
        is False
    )

    new_lease = claim_next_job(
        db_session,
        tenant_id=fixture.tenant.id,
        lease_seconds=30,
        stale_timeout_seconds=1,
        now=reclaimed_at,
    )
    assert new_lease is not None
    assert new_lease.lease_token != old_lease.lease_token
    document = db_session.get(Document, queued_document.id)
    assert document is not None
    assert document.status == "processing"
    assert document.ready_at is None


def test_storage_read_failure_requeues_job_without_partial_ready_state(
    db_session, release_fixtures
) -> None:
    fixture = release_fixtures["a"]
    queued_document = fixture.documents[1]
    lease = claim_next_job(db_session, tenant_id=fixture.tenant.id)
    assert lease is not None

    class FailingStorage:
        def read(self, _storage_key: str, *, max_bytes: int) -> bytes:
            raise OSError("storage credentials and path")

    outcome = process_claimed_job(
        db_session,
        lease=lease,
        storage=FailingStorage(),
        embedding_service=object(),
    )
    assert outcome.status == "queued"
    assert outcome.failure_code == "storage_unavailable"

    document = db_session.get(Document, queued_document.id)
    job = db_session.get(IngestionJob, lease.job_id)
    assert document is not None
    assert job is not None
    assert document.status == "queued"
    assert job.status == "queued"
    assert document.ready_at is None
    assert document.failed_at is None
    assert "credentials" not in (job.failure_message or "")
    assert "path" not in (job.last_error or "")


def test_api_key_revocation_is_immediate_and_generic(
    db_session, release_fixtures
) -> None:
    fixture = release_fixtures["a"]
    token = fixture.key_tokens["read"]
    credentials = verify_api_key(db_session, token)
    revoke_key(
        db_session,
        tenant_id=fixture.tenant.id,
        key_id=credentials.key.id,
    )
    db_session.commit()

    with pytest.raises(AppError) as error:
        verify_api_key(db_session, token)
    assert error.value.status_code == 401
    assert error.value.message == "Authentication is required."
    event = db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.action == "api_key.authentication_denied",
            AuditEvent.tenant_id == fixture.tenant.id,
        )
        .order_by(AuditEvent.created_at.desc())
    )
    assert event is not None
    assert event.event_metadata == {"code": "revoked"}


def test_audit_persistence_failure_rolls_back_mutation(
    db_session, release_fixtures, monkeypatch
) -> None:
    fixture = release_fixtures["a"]
    principal = _owner_principal(fixture)
    collection = create_collection(
        db_session,
        principal=principal,
        name="Audit rollback candidate",
        chunk_size=512,
        chunk_overlap=64,
    )

    def fail_audit_flush() -> None:
        raise RuntimeError("audit persistence unavailable")

    monkeypatch.setattr(db_session, "flush", fail_audit_flush)
    with pytest.raises(RuntimeError, match="audit persistence unavailable"):
        record_event(
            db_session,
            tenant_id=fixture.tenant.id,
            actor_type="user",
            actor_id=str(principal.user_id),
            action="collection.created",
            result="ok",
            request_id="release-failure-test",
            resource_type="collection",
            resource_id=str(collection.id),
        )
    db_session.rollback()

    assert db_session.get(Collection, collection.id) is None
    assert (
        db_session.scalar(
            select(AuditEvent).where(AuditEvent.request_id == "release-failure-test")
        )
        is None
    )
