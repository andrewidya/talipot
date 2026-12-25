from datetime import datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from talipot.api.deps import get_db
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.audit_event import AuditEvent
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.audit import (
    _validate_audit_filters,
    list_events,
    record_event,
)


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


def test_audit_write_failure_logs_sanitized_context(db_session, monkeypatch) -> None:
    def fail_flush() -> None:
        raise RuntimeError("database failure with protected details")

    warning = Mock()
    monkeypatch.setattr("talipot.services.audit.logger.warning", warning)
    monkeypatch.setattr(db_session, "flush", fail_flush)
    with pytest.raises(RuntimeError):
        record_event(
            db_session,
            tenant_id=None,
            actor_type="system",
            actor_id="system",
            action="audit.test",
            result="failed",
            request_id="req-audit-failure",
            metadata={"token": "must-not-be-logged"},
        )

    warning.assert_called_once_with(
        "audit write failed request_id=%s action=%s",
        "req-audit-failure",
        "audit.test",
    )
    assert "database failure with protected details" not in str(warning.call_args)
    assert "must-not-be-logged" not in str(warning.call_args)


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
        db_session.execute(text("TRUNCATE audit_events"))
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


def test_content_mutations_and_denials_are_auditable(db_session) -> None:
    tenant, owner, _ = _seed_members(db_session)
    record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="user",
        actor_id=str(owner.id),
        action="collection.created",
        result="ok",
        request_id="req-collection",
        resource_type="collection",
        resource_id="collection-id",
    )
    record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="user",
        actor_id=str(owner.id),
        action="document.uploaded",
        result="ok",
        request_id="req-document",
        resource_type="document",
        resource_id="document-id",
        metadata={"deduplicated": False, "document_content": "must-not-persist"},
    )
    record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="user",
        actor_id=str(owner.id),
        action="authorization.denied",
        result="denied",
        request_id="req-denied",
        resource_type="document",
        resource_id="hidden-document",
    )
    db_session.commit()

    events = db_session.query(AuditEvent).all()
    actions = {event.action for event in events}
    assert {
        "collection.created",
        "document.uploaded",
        "authorization.denied",
    } <= actions
    uploaded = next(event for event in events if event.action == "document.uploaded")
    assert uploaded.event_metadata["document_content"] == "[REDACTED]"


def test_ingestion_audit_metadata_is_bounded_and_redacted(db_session) -> None:
    tenant, owner, _ = _seed_members(db_session)
    event = record_event(
        db_session,
        tenant_id=tenant.id,
        actor_type="worker",
        actor_id="ingestion-worker",
        action="document.ingestion_failed",
        result="failed",
        request_id="job:test",
        resource_type="document",
        resource_id="document-id",
        metadata={
            "attempt_count": 2,
            "failure_code": "parser_malformed",
            "document_content": "must-not-persist",
            "storage_path": "/private/document",
            "embedding_vector": [0.1, 0.2],
            "diagnostic": "parser internals",
        },
    )
    db_session.commit()

    assert event.event_metadata == {
        "attempt_count": 2,
        "failure_code": "parser_malformed",
    }
    assert str(owner.id) not in str(event.event_metadata)


def test_authenticated_content_denials_are_audited(db_session) -> None:
    tenant, owner, _ = _seed_members(db_session)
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
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            assert client.get(f"/v1/collections/{uuid4()}").status_code == 404
            assert (
                client.post(
                    "/v1/collections",
                    headers={"X-CSRF-Token": csrf},
                    json={"name": "   "},
                ).status_code
                == 422
            )
    finally:
        app.dependency_overrides.clear()

    denied_events = db_session.query(AuditEvent).filter_by(
        tenant_id=tenant.id,
        action="authorization.denied",
    )
    codes = {event.event_metadata["code"] for event in denied_events}
    assert {"not_found", "validation_error"} <= codes


def test_audit_filters_reject_unbounded_values_and_invalid_ranges() -> None:
    with pytest.raises(Exception, match="too long"):
        _validate_audit_filters(
            cursor=None,
            actor="a" * 256,
            action=None,
            result=None,
            resource_type=None,
            start=None,
            end=None,
        )
    with pytest.raises(Exception, match="date range"):
        _validate_audit_filters(
            cursor=None,
            actor=None,
            action=None,
            result=None,
            resource_type=None,
            start=datetime(2026, 1, 2),
            end=datetime(2026, 1, 1),
        )


def test_new_audit_actions_keep_only_safe_metadata() -> None:
    from talipot.services.audit import _bounded_audit_metadata

    assert _bounded_audit_metadata(
        "search.failed",
        {
            "http_status": 503,
            "error_code": "service_unavailable",
            "latency_ms": 20,
            "query": "private search",
            "document_content": "private content",
        },
    ) == {
        "http_status": 503,
        "error_code": "service_unavailable",
        "latency_ms": 20,
    }
    assert _bounded_audit_metadata(
        "workspace.settings.updated",
        {"changed_fields": ["name"], "secret": "private"},
    ) == {"changed_fields": ["name"]}
