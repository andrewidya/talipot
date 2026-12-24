from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.core.rbac import Principal
from app.core.security import hash_password
from app.models.acl_label import AclLabel
from app.models.api_key import ApiKey
from app.models.audit_event import AuditEvent
from app.models.membership import Membership
from app.models.tenant import Tenant
from app.models.user import User
from app.services.api_keys import (
    create_key,
    generate_api_key,
    parse_api_key,
    require_effective_read,
    verify_api_key,
)
from app.services.auth import get_authenticated_api_key


def _principal(tenant_id, *, scopes=(), acl_roles=("public",)) -> Principal:
    return Principal(
        user_id=None,
        tenant_id=tenant_id,
        role=None,
        acl_roles=acl_roles,
        auth_type="api_key",
        api_key_id=None,
        scopes=scopes,
    )


def test_api_key_format_and_separator_safe_parsing() -> None:
    token, prefix, secret_hash = generate_api_key()
    parsed_prefix, parsed_secret = parse_api_key(token)
    assert parsed_prefix == prefix
    assert len(parsed_secret) == 43
    assert token.startswith(f"rbk_{prefix}_")
    assert secret_hash.startswith("$argon2id$")

    underscore_secret = "_" * 42 + "8"
    parsed_prefix, parsed_secret = parse_api_key(f"rbk_{prefix}_{underscore_secret}")
    assert parsed_prefix == prefix
    assert parsed_secret == underscore_secret


def test_ingest_scope_inherits_read_without_mutating_requested_scopes() -> None:
    principal = _principal("00000000-0000-0000-0000-000000000001", scopes=("ingest",))
    assert principal.effective_scopes == {"read", "ingest"}
    require_effective_read(principal)


def test_invalid_expired_and_revoked_keys_are_generic(db_session) -> None:
    tenant = Tenant(name="Key Tenant", slug="key-tenant")
    db_session.add(tenant)
    db_session.flush()
    token, prefix, secret_hash = generate_api_key()
    key = ApiKey(
        tenant_id=tenant.id,
        name="expired",
        prefix=prefix,
        secret_hash=secret_hash,
        scopes=["read"],
        acl_roles=["public"],
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db_session.add(key)
    db_session.commit()
    for candidate in (token, "rbk_invalid_invalid"):
        with pytest.raises(AppError) as error:
            verify_api_key(db_session, candidate)
        assert error.value.status_code == 401
        assert error.value.message == "Authentication is required."

    key.expires_at = None
    key.revoked_at = datetime.now(UTC)
    db_session.commit()
    with pytest.raises(AppError) as error:
        verify_api_key(db_session, token)
    assert error.value.status_code == 401
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "api_key.authentication_denied")
    ).all()
    assert {event.event_metadata["code"] for event in events} >= {"expired", "revoked"}


def test_create_key_hashes_complete_secret_and_validates_acl(db_session) -> None:
    tenant = Tenant(name="Create Tenant", slug="create-tenant")
    user = User(
        email="owner@example.com",
        display_name="Owner",
        password_hash=hash_password("correct horse battery staple"),
    )
    db_session.add_all([tenant, user])
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role="owner",
            acl_roles=["public", "finance"],
        )
    )
    db_session.add_all(
        [
            AclLabel(tenant_id=tenant.id, name="public"),
            AclLabel(tenant_id=tenant.id, name="finance"),
        ]
    )
    db_session.commit()
    principal = Principal(
        user_id=user.id,
        tenant_id=tenant.id,
        role="owner",
        acl_roles=("public", "finance"),
    )
    key, token = create_key(
        db_session,
        principal=principal,
        name="integration",
        scopes=["ingest"],
        acl_roles=["finance"],
        expires_at=None,
    )
    assert key.scopes == ["ingest"]
    assert key.secret_hash != token
    assert token.startswith("rbk_")
    assert verify_api_key(db_session, token).key.id == key.id
    authenticated = get_authenticated_api_key(db_session, f"Bearer {token}")
    db_session.refresh(key)
    assert authenticated.principal.api_key_id == key.id
    assert key.last_used_at is not None
