from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.core.rbac import Principal
from app.core.security import hash_password
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.membership import Membership
from app.models.tenant import Tenant
from app.models.user import User
from app.services.audit import list_events, record_event


def _seed_members(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    owner = User(
        email="owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    viewer = User(
        email="viewer@example.com",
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
    db_session.commit()
    return tenant, owner, viewer


def test_audit_redacts_secrets_and_allows_tenant_scoped_reads(db_session) -> None:
    tenant, owner, _ = _seed_members(db_session)
    event = record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="user",
        actor_id=str(owner.id),
        action="member.role_changed",
        result="ok",
        request_id="req-test",
        metadata={"password": "hidden", "token": "hidden", "role": "viewer"},
    )
    anonymous = record_event(
        db_session,
        tenant_id=None,
        actor_type="anonymous",
        actor_id="unknown@example.com",
        action="auth.login_failed",
        result="denied",
        request_id="req-anonymous",
        metadata={"password": "hidden"},
    )
    db_session.commit()
    assert event.event_metadata == {
        "password": "[REDACTED]",
        "token": "[REDACTED]",
        "role": "viewer",
    }
    assert anonymous.tenant_id is None
    events, next_cursor = list_events(
        db_session,
        principal=Principal(owner.id, tenant.id, "owner", ("public",)),
    )
    assert [item.action for item in events] == ["member.role_changed"]
    assert next_cursor is None


def test_audit_endpoint_denies_viewers_and_returns_events(db_session) -> None:
    tenant, owner, viewer = _seed_members(db_session)
    record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="user",
        actor_id=str(owner.id),
        action="bootstrap.completed",
        result="ok",
        request_id="req-test",
    )
    db_session.commit()
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            assert client.get("/v1/audit-events").status_code == 200
        db_session.query(AuditEvent).delete()
        db_session.query(Membership).filter(Membership.user_id == owner.id).update(
            {Membership.role: "viewer"}
        )
        db_session.commit()
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": viewer.email, "password": "viewer password"},
                ).status_code
                == 200
            )
            assert client.get("/v1/audit-events").status_code == 403
    finally:
        app.dependency_overrides.clear()
