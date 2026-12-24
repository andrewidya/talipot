from talipot.core.security import hash_password
from talipot.db.session import get_db
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User


def _seed(db_session):
    tenant = Tenant(name="Bearer Tenant", slug="bearer-tenant")
    user = User(
        email="bearer-owner@example.com",
        display_name="Bearer Owner",
        password_hash=hash_password("correct horse battery staple"),
    )
    db_session.add_all([tenant, user])
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role="owner",
            acl_roles=["public"],
        )
    )
    db_session.add(AclLabel(tenant_id=tenant.id, name="public"))
    db_session.commit()


def test_bearer_auth_rejects_invalid_and_mixed_credentials(db_session) -> None:
    from fastapi.testclient import TestClient

    _seed(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            assert (
                client.get(
                    "/v1/collections", headers={"Authorization": "Basic invalid"}
                ).status_code
                == 401
            )
            login = client.post(
                "/v1/auth/login",
                json={
                    "email": "bearer-owner@example.com",
                    "password": "correct horse battery staple",
                },
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            created = client.post(
                "/v1/api-keys",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
                json={"name": "reader", "scopes": ["read"], "acl_roles": ["public"]},
            )
            assert login.status_code == 200
            secret = created.json()["secret"]
            assert (
                client.get(
                    "/v1/collections", headers={"Authorization": f"Bearer {secret}"}
                ).status_code
                == 401
            )
    finally:
        app.dependency_overrides.clear()
