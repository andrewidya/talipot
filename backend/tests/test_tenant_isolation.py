from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.audit import record_event


def _seed_two_tenants(db_session):
    tenant_a = Tenant(name="Tenant A", slug="tenant-a")
    tenant_b = Tenant(name="Tenant B", slug="tenant-b")
    owner_a = User(
        email="owner-a@example.com",
        display_name="Owner A",
        password_hash=hash_password("owner a password"),
    )
    owner_b = User(
        email="owner-b@example.com",
        display_name="Owner B",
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
        ]
    )
    record_event(
        db_session,
        tenant_id=tenant_a.id,
        actor_type="user",
        actor_id=str(owner_a.id),
        action="tenant-a.event",
        result="ok",
        request_id="req-a",
    )
    record_event(
        db_session,
        tenant_id=tenant_b.id,
        actor_type="user",
        actor_id=str(owner_b.id),
        action="tenant-b.event",
        result="ok",
        request_id="req-b",
    )
    db_session.commit()
    return tenant_a, tenant_b, owner_a, owner_b


def test_cross_tenant_ids_and_filters_do_not_leak_data(db_session) -> None:
    tenant_a, tenant_b, owner_a, owner_b = _seed_two_tenants(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner_a.email, "password": "owner a password"},
                ).status_code
                == 200
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]

            cross_tenant_update = client.patch(
                f"/v1/members/{owner_b.id}",
                headers={"X-CSRF-Token": csrf},
                json={"role": "viewer"},
            )
            assert cross_tenant_update.status_code == 404

            audit_response = client.get(f"/v1/audit-events?tenant_id={tenant_b.id}")
            assert audit_response.status_code == 200
            actions = {item["action"] for item in audit_response.json()["items"]}
            assert "tenant-a.event" in actions
            assert "tenant-b.event" not in actions

            workspace_response = client.get(f"/v1/workspace?tenant_id={tenant_b.id}")
            assert workspace_response.json()["id"] == str(tenant_a.id)
    finally:
        app.dependency_overrides.clear()
