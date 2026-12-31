from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from talipot.api.deps import get_db
from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.audit_event import AuditEvent
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.auth import get_authenticated_session
from talipot.services.invitations import (
    accept_invitation,
    create_invitation,
    preview_invitation,
    revoke_invitation,
)


def _seed_owner(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    owner = User(
        email="owner@example.com",
        display_name="Owner",
        password_hash=hash_password("correct horse battery staple"),
    )
    db_session.add_all([tenant, owner])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant.id,
                user_id=owner.id,
                role="owner",
                acl_roles=["public", "finance"],
            ),
            AclLabel(tenant_id=tenant.id, name="public"),
            AclLabel(tenant_id=tenant.id, name="finance"),
        ]
    )
    db_session.commit()
    return tenant, owner, Principal(owner.id, tenant.id, "owner", ("public", "finance"))


def test_invitation_acceptance_is_bound_and_single_use(db_session) -> None:
    tenant, owner, principal = _seed_owner(db_session)
    created = create_invitation(
        db_session,
        principal=principal,
        email="new@example.com",
        role="editor",
        acl_roles=["finance"],
        created_by=owner.id,
        settings=Settings(),
    )
    db_session.commit()

    preview = preview_invitation(db_session, created.token)
    assert preview.tenant.id == tenant.id
    assert preview.invitation.email == "new@example.com"

    with pytest.raises(AppError) as mismatch:
        accept_invitation(
            db_session,
            token=created.token,
            email="wrong@example.com",
            display_name="New User",
            password="a long secure password",
            ip="127.0.0.1",
            user_agent="pytest",
            settings=Settings(),
        )
    assert mismatch.value.status_code == 403

    accepted = accept_invitation(
        db_session,
        token=created.token,
        email="new@example.com",
        display_name="New User",
        password="a long secure password",
        ip="127.0.0.1",
        user_agent="pytest",
        settings=Settings(),
    )
    db_session.commit()
    assert accepted.authenticated.membership.role == "editor"
    assert accepted.authenticated.membership.acl_roles == ["finance"]
    assert (
        get_authenticated_session(db_session, accepted.session_token).user.email
        == "new@example.com"
    )

    with pytest.raises(AppError) as replay:
        accept_invitation(
            db_session,
            token=created.token,
            email="new@example.com",
            display_name="New User",
            password="a long secure password",
            ip="127.0.0.1",
            user_agent="pytest",
            settings=Settings(),
        )
    assert replay.value.status_code == 410


def test_invitation_revoke_and_expiry(db_session) -> None:
    _, owner, principal = _seed_owner(db_session)
    created = create_invitation(
        db_session,
        principal=principal,
        email="new@example.com",
        role="viewer",
        acl_roles=["public"],
        created_by=owner.id,
        settings=Settings(),
    )
    db_session.commit()
    revoke_invitation(
        db_session, principal=principal, invitation_id=created.invitation.id
    )
    db_session.commit()
    with pytest.raises(AppError) as revoked:
        preview_invitation(db_session, created.token)
    assert revoked.value.status_code == 404

    created = create_invitation(
        db_session,
        principal=principal,
        email="expired@example.com",
        role="viewer",
        acl_roles=["public"],
        created_by=owner.id,
        settings=Settings(),
    )
    created.invitation.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()
    with pytest.raises(AppError) as expired:
        preview_invitation(db_session, created.token)
    assert expired.value.status_code == 410


def test_invitation_endpoints_create_preview_accept_and_revoke(db_session) -> None:
    _, owner, _ = _seed_owner(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            login_response = client.post(
                "/v1/auth/login",
                json={"email": owner.email, "password": "correct horse battery staple"},
            )
            assert login_response.status_code == 200
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            invalid_revoke = client.delete(
                "/v1/invitations/invalid-id", headers={"X-CSRF-Token": csrf}
            )
            assert invalid_revoke.status_code == 404
            assert not db_session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.action == "password.reset_denied"
                )
            )
            create_response = client.post(
                "/v1/invitations",
                headers={"X-CSRF-Token": csrf},
                json={
                    "email": "api@example.com",
                    "role": "editor",
                    "acl_roles": ["finance"],
                },
            )
            assert create_response.status_code == 201
            invitation = create_response.json()
            token = invitation["invite_url"].rsplit("/", 1)[-1]
            second_create_response = client.post(
                "/v1/invitations",
                headers={"X-CSRF-Token": csrf},
                json={
                    "email": "second@example.com",
                    "role": "viewer",
                    "acl_roles": ["finance"],
                },
            )
            assert second_create_response.status_code == 201
            first_page = client.get("/v1/invitations?limit=1")
            assert first_page.status_code == 200
            assert len(first_page.json()["items"]) == 1
            assert first_page.json()["next_cursor"]
            second_page = client.get(
                f"/v1/invitations?limit=1&cursor={first_page.json()['next_cursor']}"
            )
            assert second_page.status_code == 200
            assert len(second_page.json()["items"]) == 1
            assert (
                first_page.json()["items"][0]["id"]
                != second_page.json()["items"][0]["id"]
            )
            revoked = client.delete(
                f"/v1/invitations/{second_create_response.json()['id']}",
                headers={"X-CSRF-Token": csrf},
            )
            assert revoked.status_code == 204
            preview_response = client.get(f"/v1/invitations/{token}")
            assert preview_response.status_code == 200
            assert preview_response.headers["cache-control"] == "no-store"
            assert preview_response.headers["referrer-policy"] == "no-referrer"

            accept_response = client.post(
                f"/v1/invitations/{token}/accept",
                json={
                    "flow": "create_account",
                    "email": "api@example.com",
                    "display_name": "API User",
                    "password": "a long secure password",
                },
            )
            assert accept_response.status_code == 200
            assert accept_response.json()["role"] == "editor"
            assert accept_response.headers["cache-control"] == "no-store"
            assert accept_response.headers["referrer-policy"] == "no-referrer"
    finally:
        app.dependency_overrides.clear()


def test_invitation_acceptance_is_rate_limited(db_session) -> None:
    _, owner, principal = _seed_owner(db_session)
    created = create_invitation(
        db_session,
        principal=principal,
        email="limited@example.com",
        role="viewer",
        acl_roles=["public"],
        created_by=owner.id,
        settings=Settings(),
    )
    db_session.commit()
    limiter = LoginRateLimiter(attempts=2, window_seconds=60)
    settings = Settings(
        invitation_rate_limit_attempts=2,
        invitation_rate_limit_window_seconds=60,
    )

    for _ in range(2):
        with pytest.raises(AppError) as error:
            accept_invitation(
                db_session,
                token=created.token,
                email="wrong@example.com",
                display_name="Limited User",
                password="a long secure password",
                ip="127.0.0.1",
                user_agent="pytest",
                settings=settings,
                limiter=limiter,
            )
        assert error.value.status_code == 403

    with pytest.raises(AppError) as error:
        accept_invitation(
            db_session,
            token=created.token,
            email="wrong@example.com",
            display_name="Limited User",
            password="a long secure password",
            ip="127.0.0.1",
            user_agent="pytest",
            settings=settings,
            limiter=limiter,
        )
    assert error.value.status_code == 429
