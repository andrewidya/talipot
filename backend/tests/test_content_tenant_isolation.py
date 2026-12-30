from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.api.v1.documents import _storage
from talipot.core.config import get_settings
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User


def _seed(db_session):
    tenant_a = Tenant(name="Content A", slug="content-tenant-a")
    tenant_b = Tenant(name="Content B", slug="content-tenant-b")
    owner_a = User(
        email="content-a@example.com",
        display_name="Content A",
        password_hash=hash_password("owner a password"),
    )
    owner_b = User(
        email="content-b@example.com",
        display_name="Content B",
        password_hash=hash_password("owner b password"),
    )
    db_session.add_all([tenant_a, tenant_b, owner_a, owner_b])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant_a.id,
                user_id=owner_a.id,
                role="owner",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant_b.id,
                user_id=owner_b.id,
                role="owner",
                acl_roles=["public"],
            ),
            AclLabel(tenant_id=tenant_a.id, name="public"),
            AclLabel(tenant_id=tenant_b.id, name="public"),
        ]
    )
    db_session.commit()
    return tenant_a, tenant_b, owner_a, owner_b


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


def test_document_ids_and_lists_are_tenant_scoped(db_session, tmp_path) -> None:
    _, _, owner_a, owner_b = _seed(db_session)
    get_settings().storage_path = str(tmp_path)
    _storage.cache_clear()
    client_a, csrf_a = _login(db_session, owner_a.email, "owner a password")
    try:
        collection_a = client_a.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf_a},
            json={"name": "A"},
        ).json()
        document_a = client_a.post(
            "/v1/documents",
            headers={"X-CSRF-Token": csrf_a},
            files=[
                ("collection_id", (None, collection_a["id"])),
                ("file", ("a.txt", b"tenant a", "text/plain")),
            ],
        ).json()
    finally:
        client_a.close()
        app.dependency_overrides.clear()

    client_b, csrf_b = _login(db_session, owner_b.email, "owner b password")
    try:
        collection_b = client_b.post(
            "/v1/collections",
            headers={"X-CSRF-Token": csrf_b},
            json={"name": "B"},
        ).json()
        document_b = client_b.post(
            "/v1/documents",
            headers={"X-CSRF-Token": csrf_b},
            files=[
                ("collection_id", (None, collection_b["id"])),
                ("file", ("b.txt", b"tenant b", "text/plain")),
            ],
        ).json()
        assert client_b.get("/v1/documents").status_code == 200
    finally:
        client_b.close()
        app.dependency_overrides.clear()

    client_a, _ = _login(db_session, owner_a.email, "owner a password")
    try:
        assert (
            client_a.get("/v1/documents").json()["items"][0]["id"] == document_a["id"]
        )
        assert client_a.get(f"/v1/documents/{document_a['id']}").status_code == 200
        assert client_a.get(f"/v1/documents/{document_b['id']}").status_code == 404
    finally:
        client_a.close()
        app.dependency_overrides.clear()
