import hashlib
import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from talipot import main as main_api
from talipot.api.deps import get_db
from talipot.api.v1 import documents as documents_api
from talipot.api.v1.documents import _storage
from talipot.core.config import get_settings
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.collection import Collection
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.documents import prepare_upload, upload_document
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


def test_document_upload_idempotency_keys_are_validated(db_session, tmp_path) -> None:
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
        assert first.status_code == 202
        assert replay.status_code == 202
        assert replay.json() == first.json()
        assert replay.headers["Location"] == first.headers["Location"]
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
