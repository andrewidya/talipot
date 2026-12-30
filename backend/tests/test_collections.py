from time import sleep

from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User


def _seed_members(db_session):
    tenant_a = Tenant(name="Collections A", slug="collections-a")
    tenant_b = Tenant(name="Collections B", slug="collections-b")
    owner = User(
        email="collection-owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    viewer = User(
        email="collection-viewer@example.com",
        display_name="Viewer",
        password_hash=hash_password("viewer password"),
    )
    owner_b = User(
        email="collection-owner-b@example.com",
        display_name="Owner B",
        password_hash=hash_password("owner b password"),
    )
    db_session.add_all([tenant_a, tenant_b, owner, viewer, owner_b])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant_a.id,
                user_id=owner.id,
                role="owner",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant_a.id,
                user_id=viewer.id,
                role="viewer",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant_b.id,
                user_id=owner_b.id,
                role="owner",
                acl_roles=["public"],
            ),
        ]
    )
    db_session.add_all(
        [
            AclLabel(tenant_id=tenant_a.id, name="public"),
            AclLabel(tenant_id=tenant_b.id, name="public"),
        ]
    )
    db_session.commit()
    return tenant_a, tenant_b, owner, viewer, owner_b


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


def test_collection_lifecycle_and_defaults(db_session) -> None:
    _, _, owner, _, _ = _seed_members(db_session)
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        created = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "collection-create"},
            json={"name": " Policies "},
        )
        assert created.status_code == 201
        collection = created.json()
        assert collection["name"] == "Policies"
        assert collection["chunk_size"] == 512
        assert collection["chunk_overlap"] == 64

        replay = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "collection-create"},
            json={"name": " Policies "},
        )
        assert replay.status_code == 201
        assert replay.headers["Location"] == created.headers["Location"]

        listed = client.get("/v1/collections")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [collection["id"]]

        sleep(0.01)
        updated = client.patch(
            f"/v1/collections/{collection['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"chunk_size": 256, "chunk_overlap": 0},
        )
        assert updated.status_code == 200
        assert updated.json()["chunk_overlap"] == 0
        assert updated.json()["updated_at"] > collection["updated_at"]

        deleted = client.delete(
            f"/v1/collections/{collection['id']}",
            headers={"X-CSRF-Token": csrf},
        )
        assert deleted.status_code == 204
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_collection_rbac_and_validation(db_session) -> None:
    _, _, owner, viewer, _ = _seed_members(db_session)
    owner_client, owner_csrf = _client_for(db_session, owner.email, "owner password")
    viewer_client, viewer_csrf = _client_for(
        db_session, viewer.email, "viewer password"
    )
    try:
        invalid = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf},
            json={"name": "Invalid", "chunk_size": 128, "chunk_overlap": 128},
        )
        assert invalid.status_code == 422

        blank_name = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf},
            json={"name": "   "},
        )
        assert blank_name.status_code == 422

        blank_idempotency_key = owner_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": owner_csrf, "Idempotency-Key": "  "},
            json={"name": "Blank key"},
        )
        assert blank_idempotency_key.status_code == 422

        forbidden = viewer_client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": viewer_csrf},
            json={"name": "Viewer Collection"},
        )
        assert forbidden.status_code == 403
    finally:
        owner_client.close()
        viewer_client.close()
        app.dependency_overrides.clear()


def test_oversized_collection_json_uses_normal_request_limit() -> None:
    client = TestClient(app)
    try:
        response = client.post(
            "/v1/collections",
            json={"name": "x" * (64 * 1024)},
        )
        assert response.status_code == 413
    finally:
        client.close()


def test_collection_defaults_use_runtime_settings(db_session) -> None:
    from talipot.core.config import get_settings

    _, _, owner, _, _ = _seed_members(db_session)
    settings = get_settings()
    original = (
        settings.collection_chunk_size_default,
        settings.collection_chunk_overlap_default,
    )
    settings.collection_chunk_size_default = 640
    settings.collection_chunk_overlap_default = 32
    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        created = client.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Runtime defaults"},
        )
        assert created.status_code == 201
        assert created.json()["chunk_size"] == 640
        assert created.json()["chunk_overlap"] == 32
    finally:
        (
            settings.collection_chunk_size_default,
            settings.collection_chunk_overlap_default,
        ) = original
        client.close()
        app.dependency_overrides.clear()


def test_collection_cross_tenant_and_non_empty_delete_are_hidden(db_session) -> None:
    tenant_a, tenant_b, owner, _, owner_b = _seed_members(db_session)
    collection_a = Collection(tenant_id=tenant_a.id, name="A")
    collection_b = Collection(tenant_id=tenant_b.id, name="B")
    db_session.add_all([collection_a, collection_b])
    db_session.flush()
    db_session.add(
        Document(
            tenant_id=tenant_a.id,
            collection_id=collection_a.id,
            title="Document",
            original_filename="doc.txt",
            mime_type="text/plain",
            size_bytes=4,
            content_hash="a" * 64,
            storage_key=f"{tenant_a.id}/{'a' * 64}",
            allowed_roles=["public"],
        )
    )
    db_session.commit()

    client, csrf = _client_for(db_session, owner.email, "owner password")
    try:
        cross_tenant = client.get(f"/v1/collections/{collection_b.id}")
        assert cross_tenant.status_code == 404
        non_empty = client.delete(
            f"/v1/collections/{collection_a.id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert non_empty.status_code == 409
    finally:
        client.close()
        app.dependency_overrides.clear()

    assert owner_b.email != owner.email
