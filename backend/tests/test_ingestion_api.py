from uuid import uuid4

from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.audit_event import AuditEvent
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User


def _seed_documents(db_session):
    tenant = Tenant(name="Ingestion API", slug=f"ingestion-{uuid4().hex}")
    owner = User(
        email=f"ingestion-owner-{uuid4().hex}@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    viewer = User(
        email=f"ingestion-viewer-{uuid4().hex}@example.com",
        display_name="Viewer",
        password_hash=hash_password("viewer password"),
    )
    db_session.add_all([tenant, owner, viewer])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant.id,
                user_id=owner.id,
                role="owner",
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
    collection = Collection(tenant_id=tenant.id, name="Ingestion")
    db_session.add(collection)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        collection_id=collection.id,
        title="Failed document",
        original_filename="failed.txt",
        mime_type="text/plain",
        size_bytes=5,
        content_hash=uuid4().hex.ljust(64, "0"),
        storage_key=f"{tenant.id}/failed",
        status="failed",
        allowed_roles=["public"],
        document_metadata={},
    )
    db_session.add(document)
    db_session.flush()
    job = IngestionJob(
        tenant_id=tenant.id,
        document_id=document.id,
        status="failed",
        attempts=1,
        failure_code="parser_malformed",
        failure_message="The document could not be parsed safely.",
    )
    db_session.add(job)
    db_session.commit()
    return tenant, owner, viewer, document


def _login(db_session, email: str, password: str) -> tuple[TestClient, str]:
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app, headers={"Origin": "http://localhost:5173"})
    assert (
        client.post(
            "/v1/auth/login", json={"email": email, "password": password}
        ).status_code
        == 200
    )
    return client, client.get("/v1/auth/csrf").json()["csrf_token"]


def test_retry_reuses_job_and_returns_accepted_state(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    client, csrf = _login(db_session, owner.email, "owner password")
    try:
        response = client.post(
            f"/v1/documents/{document.id}/retry",
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 202
        assert response.json()["status"] == "queued"
        assert response.json()["job_id"]
        assert (
            db_session.query(IngestionJob).filter_by(document_id=document.id).count()
            == 1
        )
        assert (
            db_session.query(IngestionJob)
            .filter_by(document_id=document.id)
            .one()
            .attempts
            == 0
        )
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_viewer_cannot_retry_document(db_session) -> None:
    _, _, viewer, document = _seed_documents(db_session)
    client, csrf = _login(db_session, viewer.email, "viewer password")
    try:
        response = client.post(
            f"/v1/documents/{document.id}/retry",
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 403
        assert db_session.get(Document, document.id).status == "failed"
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_retry_requires_csrf_and_preserves_state(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    client, _ = _login(db_session, owner.email, "owner password")
    try:
        response = client.post(f"/v1/documents/{document.id}/retry")
        assert response.status_code == 403
        assert db_session.get(Document, document.id).status == "failed"
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_reindex_ready_document_reuses_existing_job(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    document.status = "ready"
    job = db_session.query(IngestionJob).filter_by(document_id=document.id).one()
    job.status = "ready"
    db_session.commit()
    client, csrf = _login(db_session, owner.email, "owner password")
    try:
        response = client.post(
            f"/v1/documents/{document.id}/reindex",
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 202
        assert response.json()["status"] == "queued"
        assert (
            db_session.query(IngestionJob).filter_by(document_id=document.id).count()
            == 1
        )
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_retry_ready_document_returns_conflict(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    document.status = "ready"
    job = db_session.query(IngestionJob).filter_by(document_id=document.id).one()
    job.status = "ready"
    db_session.commit()
    client, csrf = _login(db_session, owner.email, "owner password")
    try:
        response = client.post(
            f"/v1/documents/{document.id}/retry",
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 409
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_editor_cannot_reprocess_hidden_document(db_session) -> None:
    tenant, _, _, document = _seed_documents(db_session)
    editor = User(
        email=f"ingestion-editor-{uuid4().hex}@example.com",
        display_name="Editor",
        password_hash=hash_password("editor password"),
    )
    db_session.add(editor)
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=tenant.id,
            user_id=editor.id,
            role="editor",
            acl_roles=["hr"],
        )
    )
    db_session.commit()
    client, csrf = _login(db_session, editor.email, "editor password")
    try:
        response = client.post(
            f"/v1/documents/{document.id}/retry",
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 404
        assert db_session.get(Document, document.id).status == "failed"
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_non_ready_chunk_read_is_empty_and_audited_as_denied(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    client, _ = _login(db_session, owner.email, "owner password")
    try:
        response = client.get(f"/v1/documents/{document.id}/chunks")
        assert response.status_code == 200
        assert response.json() == {"items": [], "next_cursor": None}
    finally:
        client.close()
        app.dependency_overrides.clear()

    event = (
        db_session.query(AuditEvent)
        .filter_by(action="chunk.access_denied", resource_id=str(document.id))
        .one()
    )
    assert event.result == "denied"
    assert event.event_metadata == {"count": 0}


def test_chunk_limit_is_validated_by_the_api(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    client, _ = _login(db_session, owner.email, "owner password")
    try:
        response = client.get(f"/v1/documents/{document.id}/chunks?limit=0")
        assert response.status_code == 422
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_chunk_detail_returns_provenance_for_visible_ready_chunk(db_session) -> None:
    _, owner, _, document = _seed_documents(db_session)
    document.status = "ready"
    job = db_session.query(IngestionJob).filter_by(document_id=document.id).one()
    job.status = "ready"
    chunk = Chunk(
        tenant_id=document.tenant_id,
        document_id=document.id,
        chunk_index=0,
        content="Visible chunk content",
        allowed_roles=["public"],
        heading_path=["Operations"],
        source_start=0,
        source_end=21,
        block_types=["paragraph"],
        content_token_count=3,
        embedding_token_count=5,
        parser_version="text-v1",
        chunker_version="chunker-v1",
        content_hash="a" * 64,
        embedding=[0.0] * 384,
        embedding_model="intfloat/multilingual-e5-small",
        embedding_revision="revision",
        embedding_dimension=384,
        embedding_prefix="passage: ",
        embedding_input_hash="b" * 64,
    )
    db_session.add(chunk)
    db_session.commit()
    client, _ = _login(db_session, owner.email, "owner password")
    try:
        response = client.get(f"/v1/documents/{document.id}/chunks/{chunk.id}")
        assert response.status_code == 200
        assert response.json()["content"] == "Visible chunk content"
        assert response.json()["source_start"] == 0
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_chunk_list_hides_a_document_from_another_tenant(db_session) -> None:
    tenant, owner, _, _ = _seed_documents(db_session)
    other_tenant = Tenant(name="Other tenant", slug=f"other-{uuid4().hex}")
    db_session.add(other_tenant)
    db_session.flush()
    other_collection = Collection(tenant_id=other_tenant.id, name="Other collection")
    db_session.add(other_collection)
    db_session.flush()
    other_document = Document(
        tenant_id=other_tenant.id,
        collection_id=other_collection.id,
        title="Other document",
        original_filename="other.txt",
        mime_type="text/plain",
        size_bytes=5,
        content_hash=uuid4().hex.ljust(64, "0"),
        storage_key=f"{other_tenant.id}/other",
        status="ready",
        allowed_roles=["public"],
        document_metadata={},
    )
    db_session.add(other_document)
    db_session.commit()
    assert tenant.id != other_tenant.id
    client, _ = _login(db_session, owner.email, "owner password")
    try:
        response = client.get(f"/v1/documents/{other_document.id}/chunks")
        assert response.status_code == 404
    finally:
        client.close()
        app.dependency_overrides.clear()
