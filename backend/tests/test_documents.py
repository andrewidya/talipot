import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event, Thread
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import sessionmaker

from talipot import main as main_api
from talipot.api import deps
from talipot.api.deps import get_db
from talipot.api.v1 import documents as documents_api
from talipot.api.v1.documents import _storage
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.audit_event import AuditEvent
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox
from talipot.models.idempotency_key import IdempotencyKey
from talipot.models.ingestion_job import IngestionJob
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.api_keys import create_key
from talipot.services.documents import (
    delete_document,
    prepare_upload,
    upload_document,
)
from talipot.services.ingestion import (
    claim_next_job,
    complete_ingestion_job,
    finalize_ingestion,
)
from talipot.services.storage import LocalFileStorage


def _seed_members(db_session):
    tenant = Tenant(name="Documents", slug="documents")
    owner = User(
        email="document-owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    editor = User(
        email="document-editor@example.com",
        display_name="Editor",
        password_hash=hash_password("editor password"),
    )
    viewer = User(
        email="document-viewer@example.com",
        display_name="Viewer",
        password_hash=hash_password("viewer password"),
    )
    db_session.add_all([tenant, owner, editor, viewer])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant.id,
                user_id=owner.id,
                role="owner",
                acl_roles=["public", "hr"],
            ),
            Membership(
                tenant_id=tenant.id,
                user_id=editor.id,
                role="editor",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant.id,
                user_id=viewer.id,
                role="viewer",
                acl_roles=["public"],
            ),
        ]
    )
    db_session.add_all(
        [
            AclLabel(tenant_id=tenant.id, name="public"),
            AclLabel(tenant_id=tenant.id, name="hr"),
        ]
    )
    db_session.commit()
    return tenant, owner, editor, viewer


def _client_for(db_session, email: str, password: str) -> tuple[TestClient, str]:
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app, headers={"Origin": "http://localhost:5173"})
    assert (
        client.post(
            "/v1/auth/login", json={"email": email, "password": password}
        ).status_code
        == 200
    )
    return client, client.get("/v1/auth/csrf").json()["csrf_token"]


def _upload(
    client,
    csrf: str,
    collection_id: str,
    filename: str,
    content: bytes,
    headers: dict[str, str] | None = None,
    **data,
):
    multipart = [
        ("collection_id", (None, collection_id)),
        ("file", (filename, content, "text/plain")),
    ]
    multipart.extend((key, (None, str(value))) for key, value in data.items())
    return client.post(
        "/v1/documents",
        headers={"X-CSRF-Token": csrf, **(headers or {})},
        files=multipart,
    )


def _create_document(
    db_session,
    *,
    principal: Principal,
    collection_id,
    storage: LocalFileStorage,
    content: bytes,
    acl_roles: list[str] | None = None,
) -> Document:
    prepared = prepare_upload(
        BytesIO(content),
        filename=f"{uuid4()}.txt",
        declared_mime="text/plain",
        collection_id=collection_id,
        title="Deletion test document",
        metadata=None,
        allowed_roles=acl_roles,
        principal=principal,
    )
    try:
        result = upload_document(
            db_session,
            principal=principal,
            prepared=prepared,
            storage=storage,
        )
    finally:
        prepared.source.close()
    db_session.commit()
    return result.document


def _chunk_for(document: Document) -> Chunk:
    return Chunk(
        tenant_id=document.tenant_id,
        document_id=document.id,
        chunk_index=0,
        content="cascading chunk",
        allowed_roles=document.allowed_roles,
        page_start=None,
        page_end=None,
        heading_path=[],
        source_start=0,
        source_end=16,
        block_types=["paragraph"],
        content_token_count=2,
        embedding_token_count=2,
        parser_version="parser-v1",
        chunker_version="chunker-v1",
        content_hash=hashlib.sha256(b"cascading chunk").hexdigest(),
        embedding=[0.0] * 384,
        embedding_model="test-model",
        embedding_revision="test-revision",
        embedding_input_hash=hashlib.sha256(b"cascading chunk").hexdigest(),
    )


def test_delete_document_service_enforces_acl_and_cascades(
    db_session, tmp_path
) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Deletion")
    db_session.add(collection)
    db_session.flush()
    storage = LocalFileStorage(tmp_path)
    owner_principal = Principal(owner.id, tenant.id, "owner", ("public", "hr"))
    editor_principal = Principal(editor.id, tenant.id, "editor", ("public",))

    visible_outside_editor_scope = _create_document(
        db_session,
        principal=owner_principal,
        collection_id=collection.id,
        storage=storage,
        content=b"visible outside editor delete scope",
        acl_roles=["public", "hr"],
    )
    with pytest.raises(AppError) as denied:
        delete_document(
            db_session,
            principal=editor_principal,
            document_id=visible_outside_editor_scope.id,
        )
    assert getattr(denied.value, "status_code", None) == 403
    db_session.add(_chunk_for(visible_outside_editor_scope))
    db_session.commit()

    hidden = _create_document(
        db_session,
        principal=owner_principal,
        collection_id=collection.id,
        storage=storage,
        content=b"hidden from editor",
        acl_roles=["hr"],
    )
    with pytest.raises(AppError) as not_found:
        delete_document(
            db_session,
            principal=editor_principal,
            document_id=hidden.id,
        )
    assert getattr(not_found.value, "status_code", None) == 404

    deleted = delete_document(
        db_session,
        principal=owner_principal,
        document_id=visible_outside_editor_scope.id,
    )
    db_session.commit()

    assert deleted.storage_key
    assert db_session.get(Document, visible_outside_editor_scope.id) is None
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(IngestionJob)
            .where(IngestionJob.document_id == visible_outside_editor_scope.id)
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Chunk)
            .where(Chunk.document_id == visible_outside_editor_scope.id)
        )
        == 0
    )

    editor_deletable = _create_document(
        db_session,
        principal=owner_principal,
        collection_id=collection.id,
        storage=storage,
        content=b"editor can delete",
        acl_roles=["public"],
    )
    editor_deleted = delete_document(
        db_session,
        principal=editor_principal,
        document_id=editor_deletable.id,
    )
    db_session.commit()
    assert editor_deleted.document_id == editor_deletable.id
    assert db_session.get(Document, editor_deletable.id) is None

    other_tenant = Tenant(name="Other documents", slug=f"other-{uuid4().hex}")
    db_session.add(other_tenant)
    db_session.flush()
    db_session.add(AclLabel(tenant_id=other_tenant.id, name="public"))
    other_collection = Collection(tenant_id=other_tenant.id, name="Other deletion")
    db_session.add(other_collection)
    db_session.flush()
    other_document = _create_document(
        db_session,
        principal=Principal(uuid4(), other_tenant.id, "owner", ("public",)),
        collection_id=other_collection.id,
        storage=storage,
        content=b"cross tenant document",
    )
    with pytest.raises(AppError) as cross_tenant:
        delete_document(
            db_session,
            principal=owner_principal,
            document_id=other_document.id,
        )
    assert cross_tenant.value.status_code == 404
    assert db_session.get(Document, other_document.id) is not None


@pytest.mark.parametrize("status", ["ready", "failed"])
def test_delete_document_service_removes_completed_and_failed_documents(
    db_session, tmp_path, status
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name=f"{status} deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=f"{status} document".encode(),
    )
    document.status = status
    document.ingestion_job.status = status
    db_session.add(_chunk_for(document))
    db_session.commit()

    delete_document(db_session, principal=principal, document_id=document.id)
    db_session.commit()

    assert db_session.get(Document, document.id) is None
    assert (
        db_session.scalar(
            select(IngestionJob.id).where(IngestionJob.document_id == document.id)
        )
        is None
    )
    assert (
        db_session.scalar(select(Chunk.id).where(Chunk.document_id == document.id))
        is None
    )


def test_delete_document_service_removes_document_without_ingestion_job(
    db_session, tmp_path
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="No job deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"document without a job",
    )
    db_session.execute(
        delete(IngestionJob).where(IngestionJob.document_id == document.id)
    )
    db_session.commit()

    delete_document(db_session, principal=principal, document_id=document.id)
    db_session.commit()

    assert db_session.get(Document, document.id) is None


def test_delete_document_fences_active_ingestion_and_persists_cleanup_intent(
    db_session, tmp_path
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Active deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"active ingestion",
    )

    lease = claim_next_job(db_session, tenant_id=tenant.id)
    assert lease is not None
    delete_document(db_session, principal=principal, document_id=document.id)
    db_session.commit()

    assert (
        complete_ingestion_job(
            db_session, job_id=lease.job_id, lease_token=lease.lease_token
        )
        is False
    )


def test_delete_document_serializes_with_worker_finalization(
    db_session, tmp_path, monkeypatch, wait_for_database_lock
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Concurrent finalization")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"document being finalized",
    )
    lease = claim_next_job(db_session, tenant_id=tenant.id)
    assert lease is not None
    document_locked = Event()
    sessions = sessionmaker(bind=db_session.get_bind(), autoflush=False)

    with (
        sessions() as delete_db,
        sessions() as worker_db,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        delete_pid = delete_db.scalar(select(func.pg_backend_pid()))
        worker_pid = worker_db.scalar(select(func.pg_backend_pid()))
        original_scalar = delete_db.scalar

        def wait_after_document_lock(statement):
            result = original_scalar(statement)
            if not document_locked.is_set():
                document_locked.set()
                wait_for_database_lock(waiter_pid=worker_pid, blocker_pid=delete_pid)
            return result

        def finalize():
            assert document_locked.wait(timeout=5)
            return finalize_ingestion(
                worker_db,
                job_id=lease.job_id,
                lease_token=lease.lease_token,
                chunks=[],
                parser_version="test-parser",
                chunker_version="test-chunker",
                embedding_model="test-model",
                embedding_revision="test-revision",
                embedding_dimension=384,
                embedding_prefix="passage: ",
            )

        monkeypatch.setattr(delete_db, "scalar", wait_after_document_lock)
        finalization = pool.submit(finalize)
        try:
            delete_document(delete_db, principal=principal, document_id=document.id)
            delete_db.commit()
        finally:
            delete_db.rollback()
        assert finalization.result(timeout=10) is False

    assert (
        db_session.scalar(select(Document.id).where(Document.id == document.id)) is None
    )
    assert (
        db_session.scalar(
            select(IngestionJob.id).where(IngestionJob.id == lease.job_id)
        )
        is None
    )


def test_delete_document_rolls_back_when_cleanup_intent_fails(
    db_session, tmp_path, monkeypatch
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Rollback deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"preserve on cleanup failure",
    )

    def fail_cleanup(*args, **kwargs):
        raise RuntimeError("cleanup outbox unavailable")

    monkeypatch.setattr(
        "talipot.services.documents.enqueue_cleanup_intent", fail_cleanup
    )
    with pytest.raises(RuntimeError, match="cleanup outbox unavailable"):
        delete_document(db_session, principal=principal, document_id=document.id)

    assert db_session.get(Document, document.id) is not None
    assert db_session.get(IngestionJob, document.ingestion_job.id) is not None


def test_delete_document_endpoint_requires_csrf_and_audits_success(
    db_session, tmp_path
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(
        app,
        headers={"Origin": "http://localhost:5173"},
        raise_server_exceptions=False,
    )
    assert (
        client.post(
            "/v1/auth/login",
            json={"email": owner.email, "password": "owner password"},
        ).status_code
        == 200
    )
    csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
    try:
        invalid_id = client.delete(
            "/v1/documents/not-a-uuid",
            headers={"X-CSRF-Token": csrf},
        )
        assert invalid_id.status_code == 422
        assert invalid_id.json()["error"]["code"] == "validation_error"

        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Endpoint deletion"},
        ).json()
        uploaded = _upload(
            client,
            csrf,
            collection["id"],
            "endpoint.txt",
            b"endpoint deletion",
        )
        document_id = uploaded.json()["id"]

        with TestClient(app) as anonymous:
            unauthenticated = anonymous.delete(f"/v1/documents/{document_id}")
        assert unauthenticated.status_code == 401

        missing_csrf = client.delete(f"/v1/documents/{document_id}")
        assert missing_csrf.status_code == 403
        assert db_session.get(Document, document_id) is not None

        deleted = client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert deleted.status_code == 204
        assert db_session.get(Document, document_id) is None
        audit = db_session.scalar(
            select(AuditEvent).where(
                AuditEvent.action == "document.deleted",
                AuditEvent.resource_id == document_id,
            )
        )
        assert audit is not None
        assert audit.result == "ok"
        assert audit.event_metadata == {"collection_id": collection["id"]}
        intent = db_session.scalar(
            select(DocumentCleanupOutbox).where(
                DocumentCleanupOutbox.tenant_id == tenant.id,
                DocumentCleanupOutbox.document_id == document_id,
            )
        )
        assert intent is not None
    finally:
        client.close()
        app.dependency_overrides.clear()


@pytest.mark.parametrize(("retry_after", "status_code"), [(None, 403), (42, 429)])
def test_delete_document_endpoint_rejects_ingest_api_key(
    db_session, tmp_path, monkeypatch, retry_after, status_code
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    owner_principal = Principal(owner.id, tenant.id, "owner", ("public",))
    collection = Collection(tenant_id=tenant.id, name="API key deletion")
    db_session.add(collection)
    db_session.flush()
    storage = LocalFileStorage(tmp_path)
    document = _create_document(
        db_session,
        principal=owner_principal,
        collection_id=collection.id,
        storage=storage,
        content=b"api key cannot delete",
    )
    db_session.add(_chunk_for(document))
    _key, token = create_key(
        db_session,
        principal=owner_principal,
        name="ingest-only",
        scopes=["ingest"],
        acl_roles=["public"],
        expires_at=None,
    )
    db_session.commit()
    job_id = document.ingestion_job.id
    monkeypatch.setattr(deps._api_key_rate_limiter, "consume", lambda _: retry_after)
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app, headers={"Origin": "http://localhost:5173"})
    try:
        response = client.delete(
            f"/v1/documents/{document.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == status_code
        assert response.headers.get("Retry-After") == (
            str(retry_after) if retry_after is not None else None
        )
        assert db_session.get(Document, document.id) is not None
        assert db_session.get(IngestionJob, job_id) is not None
        assert (
            db_session.scalar(select(Chunk.id).where(Chunk.document_id == document.id))
            is not None
        )
        assert storage.exists(document.storage_key)
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(DocumentCleanupOutbox)
                .where(DocumentCleanupOutbox.document_id == document.id)
            )
            == 0
        )
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_delete_document_endpoint_rejects_viewer_and_repeated_delete(
    db_session, tmp_path
) -> None:
    tenant, owner, _, viewer = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    owner_client, owner_csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf},
            json={"name": "Viewer deletion"},
        ).json()
        uploaded = _upload(
            owner_client,
            owner_csrf,
            collection["id"],
            "viewer.txt",
            b"viewer cannot delete",
        )
        document_id = uploaded.json()["id"]
    finally:
        owner_client.close()
        app.dependency_overrides.clear()

    viewer_client, viewer_csrf = _client_for(
        db_session, viewer.email, "viewer password"
    )
    try:
        denied = viewer_client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": viewer_csrf},
        )
        assert denied.status_code == 403
        assert db_session.get(Document, document_id) is not None
        denied_audit = db_session.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.action == "authorization.denied",
                AuditEvent.result == "denied",
            )
            .order_by(AuditEvent.created_at.desc())
        )
        assert denied_audit is not None
        assert denied_audit.event_metadata == {"code": "forbidden"}
    finally:
        viewer_client.close()
        app.dependency_overrides.clear()

    owner_client, owner_csrf = _client_for(db_session, owner.email, "owner password")
    try:
        first = owner_client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": owner_csrf},
        )
        second = owner_client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": owner_csrf},
        )
        assert first.status_code == 204
        assert second.status_code == 404
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.action == "document.deleted",
                    AuditEvent.resource_id == document_id,
                )
            )
            == 1
        )
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(DocumentCleanupOutbox)
                .where(
                    DocumentCleanupOutbox.tenant_id == tenant.id,
                    DocumentCleanupOutbox.document_id == document_id,
                )
            )
            == 1
        )
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


def test_delete_document_service_serializes_separate_sessions(db_session, tmp_path):
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Concurrent deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"concurrent deletion",
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(), expire_on_commit=False, autoflush=False
    )
    first_locked = Event()
    release_first = Event()
    second_started = Event()
    outcomes: list[str] = []

    def first_delete() -> None:
        session = session_factory()
        try:
            delete_document(session, principal=principal, document_id=document.id)
            first_locked.set()
            release_first.wait(timeout=5)
            session.commit()
            outcomes.append("first:ok")
        finally:
            session.close()

    def second_delete() -> None:
        session = session_factory()
        try:
            second_started.set()
            with pytest.raises(AppError) as error:
                delete_document(session, principal=principal, document_id=document.id)
            outcomes.append(f"second:{error.value.status_code}")
            session.rollback()
        finally:
            session.close()

    first = Thread(target=first_delete)
    second = Thread(target=second_delete)
    first.start()
    assert first_locked.wait(timeout=5)
    second.start()
    assert second_started.wait(timeout=5)
    release_first.set()
    first.join(timeout=5)
    second.join(timeout=5)

    assert sorted(outcomes) == ["first:ok", "second:404"]
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(DocumentCleanupOutbox)
            .where(DocumentCleanupOutbox.document_id == document.id)
        )
        == 1
    )


def test_delete_document_endpoint_serializes_concurrent_requests(
    db_session, tmp_path, monkeypatch, wait_for_database_lock
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Concurrent endpoint deletion")
    db_session.add(collection)
    db_session.flush()
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    document = _create_document(
        db_session,
        principal=principal,
        collection_id=collection.id,
        storage=LocalFileStorage(tmp_path),
        content=b"concurrent endpoint deletion",
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(), expire_on_commit=False, autoflush=False
    )
    sessions = {"first": session_factory(), "second": session_factory()}
    first_locked = Event()
    second_started = Event()
    release_first = Event()
    backend_pids: dict[str, int] = {}

    def override_db(request: Request):
        yield sessions[request.headers["X-Test-Session"]]

    original_delete = documents_api.delete_document

    def blocked_delete(db, **kwargs):
        session_key = "first" if db is sessions["first"] else "second"
        backend_pids[session_key] = db.scalar(select(func.pg_backend_pid()))
        if session_key == "second":
            second_started.set()
        deleted = original_delete(db, **kwargs)
        if session_key == "first":
            first_locked.set()
            assert release_first.wait(timeout=15)
        return deleted

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(documents_api, "delete_document", blocked_delete)

    def delete_from_session(session_key: str):
        with TestClient(
            app,
            headers={
                "Origin": "http://localhost:5173",
                "X-Test-Session": session_key,
            },
        ) as client:
            login = client.post(
                "/v1/auth/login",
                json={"email": owner.email, "password": "owner password"},
            )
            assert login.status_code == 200
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            return client.delete(
                f"/v1/documents/{document.id}",
                headers={"X-CSRF-Token": csrf},
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(delete_from_session, "first")
            try:
                assert first_locked.wait(timeout=5)
                second = executor.submit(delete_from_session, "second")
                assert second_started.wait(timeout=5)
                wait_for_database_lock(
                    waiter_pid=backend_pids["second"],
                    blocker_pid=backend_pids["first"],
                )
            finally:
                release_first.set()
            first_response = first.result(timeout=10)
            second_response = second.result(timeout=10)
    finally:
        for session in sessions.values():
            session.close()
        app.dependency_overrides.clear()

    assert first_response.status_code == 204
    assert second_response.status_code == 404
    assert second_response.json()["error"]["code"] == "not_found"
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.action == "document.deleted",
                AuditEvent.resource_id == str(document.id),
                AuditEvent.result == "ok",
            )
        )
        == 1
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(DocumentCleanupOutbox)
            .where(DocumentCleanupOutbox.document_id == document.id)
        )
        == 1
    )


def test_delete_document_endpoint_rolls_back_audit_and_database_failures(
    db_session, tmp_path, monkeypatch
) -> None:
    _tenant, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(
        app,
        headers={"Origin": "http://localhost:5173"},
        raise_server_exceptions=False,
    )
    assert (
        client.post(
            "/v1/auth/login",
            json={"email": owner.email, "password": "owner password"},
        ).status_code
        == 200
    )
    csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Failure deletion"},
        ).json()
        document_id = _upload(
            client,
            csrf,
            collection["id"],
            "failure.txt",
            b"failure rollback",
        ).json()["id"]
        monkeypatch.setattr(
            "talipot.api.v1.documents.record_event",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                RuntimeError("audit unavailable")
            ),
        )
        audit_failure = client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert audit_failure.status_code == 500
        assert db_session.get(Document, document_id) is not None
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(DocumentCleanupOutbox)
                .where(DocumentCleanupOutbox.document_id == document_id)
            )
            == 0
        )

        monkeypatch.undo()
        second_document_id = _upload(
            client,
            csrf,
            collection["id"],
            "database-failure.txt",
            b"database failure rollback",
        ).json()["id"]

        def fail_commit():
            raise RuntimeError("database unavailable")

        monkeypatch.setattr(db_session, "commit", fail_commit)
        database_failure = client.delete(
            f"/v1/documents/{second_document_id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert database_failure.status_code == 500
        assert db_session.get(Document, second_document_id) is not None
        assert (
            db_session.scalar(
                select(DocumentCleanupOutbox.id).where(
                    DocumentCleanupOutbox.document_id == second_document_id
                )
            )
            is None
        )
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_upload_rollback_preserves_bytes_reused_by_a_concurrent_upload(
    db_session, test_engine, tmp_path, monkeypatch
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Shared storage")
    db_session.add(collection)
    db_session.flush()
    collection_id = collection.id
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    db_session.commit()
    storage = LocalFileStorage(tmp_path)
    content = b"Bytes shared by both uploads."
    session_factory = sessionmaker(bind=test_engine)
    rollback = db_session.rollback
    accepted_keys = []

    def upload(db):
        prepared = prepare_upload(
            BytesIO(content),
            filename="shared.txt",
            declared_mime="text/plain",
            collection_id=collection_id,
            title=None,
            metadata=None,
            allowed_roles=None,
            principal=principal,
        )
        with prepared.source:
            return upload_document(
                db, principal=principal, prepared=prepared, storage=storage
            )

    def commit_second_upload_after_rollback():
        rollback()
        with session_factory() as second_db:
            accepted = upload(second_db)
            assert not accepted.stored.created
            accepted_keys.append(accepted.stored.storage_key)
            second_db.commit()

    def fail_flush():
        raise RuntimeError("simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "flush", fail_flush)
        patch.setattr(db_session, "rollback", commit_second_upload_after_rollback)
        with pytest.raises(RuntimeError, match="simulated write failure"):
            upload(db_session)

    assert len(accepted_keys) == 1
    assert storage.read(accepted_keys[0], max_bytes=len(content)) == content


def test_document_upload_is_queued_and_deduplicated(db_session, tmp_path) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection_response = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Policies"},
        )
        collection_id = collection_response.json()["id"]
        content = b"annual leave policy"
        uploaded = _upload(
            client,
            csrf,
            collection_id,
            "policy.txt",
            content,
            metadata=json.dumps({"source": "test"}),
        )
        assert uploaded.status_code == 202
        body = uploaded.json()
        assert body["status"] == "queued"
        assert body["deduplicated"] is False
        assert body["content_hash"] == hashlib.sha256(content).hexdigest()
        assert body["metadata"] == {"source": "test"}
        assert "storage_key" not in body

        duplicate = _upload(client, csrf, collection_id, "policy.txt", content)
        assert duplicate.status_code == 200
        assert duplicate.json()["deduplicated"] is True
        assert len(list(tmp_path.rglob("*"))) == 2

        listed = client.get("/v1/documents")
        assert listed.status_code == 200
        assert len(listed.json()["items"]) == 1
        detail = client.get(f"/v1/documents/{body['id']}")
        assert detail.status_code == 200
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_concurrent_identical_uploads_replay_committed_response(
    db_session, tmp_path, monkeypatch, wait_for_database_lock
) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    collection = Collection(tenant_id=tenant.id, name="Concurrent uploads")
    db_session.add(collection)
    db_session.commit()
    monkeypatch.setattr(documents_api, "_storage", lambda: LocalFileStorage(tmp_path))
    session_factory = sessionmaker(bind=db_session.get_bind(), autoflush=False)
    first_reserved = Event()
    second_started = Event()
    release_first = Event()
    backend_pids: dict[str, int] = {}
    reserve = documents_api.reserve

    def request_session():
        with session_factory() as session:
            yield session

    def synchronized_reserve(db, **kwargs):
        backend_pid = db.scalar(select(func.pg_backend_pid()))
        if first_reserved.is_set():
            backend_pids["second"] = backend_pid
            second_started.set()
            return reserve(db, **kwargs)

        reservation = reserve(db, **kwargs)
        backend_pids["first"] = backend_pid
        first_reserved.set()
        assert release_first.wait(timeout=15)
        return reservation

    monkeypatch.setattr(documents_api, "reserve", synchronized_reserve)
    client, csrf = _client_for(db_session, owner.email, "owner password")
    app.dependency_overrides[get_db] = request_session

    def upload():
        return _upload(
            client,
            csrf,
            str(collection.id),
            "concurrent.txt",
            b"identical payload",
            headers={"Idempotency-Key": "concurrent-upload"},
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(upload)
            try:
                assert first_reserved.wait(timeout=5)
                second = executor.submit(upload)
                assert second_started.wait(timeout=5)
                wait_for_database_lock(
                    waiter_pid=backend_pids["second"],
                    blocker_pid=backend_pids["first"],
                )
            finally:
                release_first.set()
            first_response = first.result(timeout=10)
            second_response = second.result(timeout=10)
    finally:
        client.close()
        app.dependency_overrides.clear()

    assert first_response.status_code == second_response.status_code == 202
    assert first_response.json() == second_response.json()
    assert first_response.headers["Location"] == second_response.headers["Location"]
    assert db_session.scalar(select(func.count()).select_from(Document)) == 1
    assert db_session.scalar(select(func.count()).select_from(IngestionJob)) == 1


@pytest.mark.parametrize("deduplicated", [False, True])
def test_document_upload_idempotency_replay_across_deletion(
    db_session, tmp_path, deduplicated
) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Upload idempotency"},
        ).json()
        blank = _upload(
            client,
            csrf,
            collection["id"],
            "blank.txt",
            b"blank",
            headers={"Idempotency-Key": " \t "},
        )
        assert blank.status_code == 422

        if deduplicated:
            initial = _upload(client, csrf, collection["id"], "valid.txt", b"valid")
            assert initial.status_code == 202

        first = _upload(
            client,
            csrf,
            collection["id"],
            "valid.txt",
            b"valid",
            headers={"Idempotency-Key": " valid-upload "},
        )
        replay = _upload(
            client,
            csrf,
            collection["id"],
            "valid.txt",
            b"valid",
            headers={"Idempotency-Key": "valid-upload"},
        )
        expected_status = 200 if deduplicated else 202
        assert first.status_code == expected_status
        assert first.json()["deduplicated"] is deduplicated
        assert replay.status_code == expected_status
        assert replay.json() == first.json()
        assert replay.headers.get("Location") == first.headers.get("Location")

        document_id = first.json()["id"]
        storage = LocalFileStorage(tmp_path)
        storage_key = db_session.get(Document, document_id).storage_key
        expires_at = db_session.scalar(
            select(IdempotencyKey.expires_at).where(
                IdempotencyKey.key == "valid-upload"
            )
        )
        deleted = client.delete(
            f"/v1/documents/{document_id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert deleted.status_code == 204
        # Simulate completed object cleanup so a replay cannot silently reuse bytes.
        storage.delete(storage_key)

        deleted_replay = _upload(
            client,
            csrf,
            collection["id"],
            "valid.txt",
            b"valid",
            headers={"Idempotency-Key": "valid-upload"},
        )
        assert deleted_replay.status_code == 404
        assert deleted_replay.json()["error"]["code"] == "not_found"
        assert "Location" not in deleted_replay.headers
        conflict = _upload(
            client,
            csrf,
            collection["id"],
            "valid.txt",
            b"changed payload",
            headers={"Idempotency-Key": "valid-upload"},
        )
        assert conflict.status_code == 409
        assert db_session.scalar(select(Document.id)) is None
        assert db_session.scalar(select(IngestionJob.id)) is None
        assert not any(path.is_file() for path in tmp_path.rglob("*"))
        assert expires_at is not None
        assert (
            db_session.scalar(
                select(IdempotencyKey.expires_at).where(
                    IdempotencyKey.key == "valid-upload"
                )
            )
            == expires_at
        )
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_document_upload_accepts_file_at_exact_size_limit(db_session, tmp_path) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Maximum upload"},
        ).json()
        response = _upload(
            client,
            csrf,
            collection["id"],
            "maximum.txt",
            b"x" * settings.upload_max_bytes,
        )
        assert response.status_code == 202
        assert response.json()["size_bytes"] == settings.upload_max_bytes
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_document_acl_visibility_and_cross_tenant_query(db_session, tmp_path) -> None:
    _, owner, _, viewer = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    owner_client, owner_csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf},
            json={"name": "HR"},
        ).json()
        hidden = _upload(
            owner_client,
            owner_csrf,
            collection["id"],
            "hr.txt",
            b"private hr policy",
            acl_roles="hr",
        ).json()
    finally:
        owner_client.close()
        app.dependency_overrides.clear()

    viewer_client, _ = _client_for(db_session, viewer.email, "viewer password")
    try:
        assert viewer_client.get("/v1/documents").json()["items"] == []
        assert viewer_client.get(f"/v1/documents/{hidden['id']}").status_code == 404
    finally:
        viewer_client.close()
        app.dependency_overrides.clear()


def test_document_upload_rejects_spoofed_file_and_unheld_acl(
    db_session, tmp_path
) -> None:
    _, owner, editor, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    owner_client, owner_csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf},
            json={"name": "Security"},
        ).json()
        spoofed = owner_client.post(
            "/v1/documents",
            headers={"X-CSRF-Token": owner_csrf},
            files=[
                ("collection_id", (None, collection["id"])),
                ("file", ("fake.pdf", b"not a pdf", "application/pdf")),
            ],
        )
        assert spoofed.status_code == 415
    finally:
        owner_client.close()
        app.dependency_overrides.clear()

    editor_client, editor_csrf = _client_for(
        db_session, editor.email, "editor password"
    )
    try:
        denied = _upload(
            editor_client,
            editor_csrf,
            collection["id"],
            "hr.txt",
            b"editor cannot assign hr",
            acl_roles="hr",
        )
        assert denied.status_code == 403
    finally:
        editor_client.close()
        app.dependency_overrides.clear()


def test_document_upload_rejects_oversized_fields_before_persistence(
    db_session, tmp_path
) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Bounded uploads"},
        ).json()
        oversized_metadata = _upload(
            client,
            csrf,
            collection["id"],
            "metadata.txt",
            b"metadata",
            metadata=json.dumps({"source": "x" * 9000}),
        )
        assert oversized_metadata.status_code == 422

        oversized_title = _upload(
            client,
            csrf,
            collection["id"],
            "title.txt",
            b"title",
            title="x" * 121,
        )
        assert oversized_title.status_code == 422

        oversized_acl = _upload(
            client,
            csrf,
            collection["id"],
            "acl.txt",
            b"acl",
            acl_roles=",".join(["public"] * 65),
        )
        assert oversized_acl.status_code == 422
        assert client.get("/v1/documents").json()["items"] == []
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_document_upload_rate_limit_is_scoped_to_authenticated_actor(
    db_session, tmp_path, monkeypatch
) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    monkeypatch.setattr(
        documents_api,
        "_upload_rate_limiter",
        LoginRateLimiter(attempts=1, window_seconds=60),
    )
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Rate limited"},
        ).json()
        first = _upload(client, csrf, collection["id"], "first.txt", b"first")
        second = _upload(client, csrf, collection["id"], "second.txt", b"second")
        assert first.status_code == 202
        assert second.status_code == 429
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_document_upload_client_rate_limit_runs_before_multipart_parsing(
    db_session, tmp_path, monkeypatch
) -> None:
    _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    settings.storage_path = str(tmp_path)
    _storage.cache_clear()
    monkeypatch.setattr(
        main_api,
        "_upload_client_rate_limiter",
        LoginRateLimiter(attempts=1, window_seconds=60),
    )
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        collection = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Early upload limit"},
        ).json()
        first = _upload(client, csrf, collection["id"], "first.txt", b"first")
        second = client.post(
            "/v1/documents",
            headers={"X-CSRF-Token": csrf},
            content=b"not a multipart request",
        )
        assert first.status_code == 202
        assert second.status_code == 429
    finally:
        client.close()
        app.dependency_overrides.clear()
