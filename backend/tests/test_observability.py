from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from talipot.api.deps import get_current_session, get_db
from talipot.core.rbac import Principal
from talipot.main import app
from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox
from talipot.models.tenant import Tenant
from talipot.services import observability
from talipot.services.cleanup_outbox import PostgresCleanupQueue


class Result:
    def __init__(self, rows=()):
        self.rows = rows

    def all(self):
        return list(self.rows)


class FakeDb:
    def __init__(self, *, execute_rows=(), scalar_values=(), scalar_rows=()):
        self.execute_rows = list(execute_rows)
        self.scalar_values = list(scalar_values)
        self.scalar_rows = list(scalar_rows)

    def execute(self, _statement):
        return Result(self.execute_rows.pop(0))

    def scalar(self, _statement):
        return self.scalar_values.pop(0)

    def scalars(self, _statement):
        return Result(self.scalar_rows.pop(0))


def principal(role: str, acl_roles=("public",)) -> Principal:
    return Principal(
        user_id=uuid4(),
        tenant_id=uuid4(),
        role=role,
        acl_roles=acl_roles,
    )


def test_resolve_window_uses_bounded_default_and_rejects_unknown_value() -> None:
    assert observability.resolve_window(None)[0] == "24h"
    assert observability.resolve_window("7d")[0] == "7d"
    with pytest.raises(ValueError):
        observability.resolve_window("90d")


def test_manager_summary_contains_only_safe_current_tenant_metrics() -> None:
    now = datetime.now(UTC)
    db = FakeDb(
        execute_rows=[(("ready", 2),), (("queued", 0),)],
        scalar_values=[3, 4, 5, 6, 7, now, 0, 0, 0, None, 0],
        scalar_rows=[
            [
                SimpleNamespace(
                    action="search.completed",
                    event_metadata={"latency_ms": 20, "query": "secret text"},
                )
            ],
            [],
        ],
    )

    summary = observability.build_summary(db, principal=principal("admin"))

    assert summary["snapshot"]["available"] is True
    assert summary["snapshot"]["documents_count"] == 5
    assert summary["ingestion"]["queued_count"] == 0
    assert summary["ingestion"]["cleanup_pending_count"] == 0
    assert summary["ingestion"]["cleanup_failed_count"] == 0
    assert summary["ingestion"]["oldest_cleanup_at"] is None
    assert summary["activity"]["search_count"] == 1
    assert "query" not in summary["activity"]


def test_limited_summary_uses_acl_visible_content_only() -> None:
    db = FakeDb(
        execute_rows=[(("ready", 1),), (("ready", 1),)],
        scalar_values=[2, 2],
    )

    summary = observability.build_summary(db, principal=principal("viewer"))

    assert summary["snapshot"]["collections_count"] == 2
    assert summary["snapshot"]["documents_by_status"]["ready"] == 1
    assert "members_count" not in summary["snapshot"]
    assert summary["activity"]["error_code"] == "role_restricted"
    assert summary["workers"]["error_code"] == "role_restricted"


def test_manager_ingestion_reports_tenant_scoped_cleanup_health(db_session) -> None:
    tenant = Tenant(
        id=uuid4(),
        name="cleanup-health",
        slug=f"cleanup-health-{uuid4().hex[:8]}",
    )
    other_tenant = Tenant(
        id=uuid4(),
        name="other-cleanup-health",
        slug=f"other-cleanup-health-{uuid4().hex[:8]}",
    )
    db_session.add_all([tenant, other_tenant])
    db_session.flush()
    queue = PostgresCleanupQueue(db_session)
    now = datetime.now(UTC)
    first = queue.enqueue(
        tenant_id=tenant.id,
        document_id=uuid4(),
        storage_key="first.raw",
        now=now - timedelta(minutes=2),
    )
    second = queue.enqueue(
        tenant_id=tenant.id,
        document_id=uuid4(),
        storage_key="second.raw",
        now=now,
    )
    queue.enqueue(
        tenant_id=other_tenant.id,
        document_id=uuid4(),
        storage_key="other.raw",
        now=now,
    )
    db_session.get(
        DocumentCleanupOutbox, second.intent_id
    ).failure_code = "storage_unavailable"
    db_session.commit()

    summary = observability._manager_ingestion(
        db_session,
        Principal(
            user_id=uuid4(),
            tenant_id=tenant.id,
            role="admin",
            acl_roles=("public",),
        ),
        now,
    )

    assert summary["cleanup_pending_count"] == 2
    assert summary["cleanup_failed_count"] == 1
    assert summary["oldest_cleanup_at"] == first.created_at
    assert "storage_key" not in str(summary)
    assert db_session.get(DocumentCleanupOutbox, second.intent_id).failure_code == (
        "storage_unavailable"
    )


def test_summary_marks_independent_activity_failures_without_leaking_details(
    monkeypatch,
) -> None:
    db = FakeDb(
        execute_rows=[(("ready", 1),)],
        scalar_values=[1, 1, 1, 1, 1],
        scalar_rows=[[], []],
    )
    monkeypatch.setattr(
        observability,
        "_activity",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("database password and SQL")
        ),
    )

    summary = observability.build_summary(db, principal=principal("owner"))

    assert summary["activity"] == {
        "available": False,
        "error_code": "activity_unavailable",
    }
    assert "password" not in str(summary)
    assert "SQL" not in str(summary)


def test_summary_endpoint_rejects_invalid_window_before_database_query() -> None:
    authenticated = SimpleNamespace(principal=principal("owner"))
    app.dependency_overrides[get_current_session] = lambda: authenticated
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.get("/v1/observability/summary?window=90d")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.headers["Cache-Control"] == "no-store"


def test_summary_endpoint_returns_request_id_and_no_store(monkeypatch) -> None:
    authenticated = SimpleNamespace(principal=principal("owner"))
    app.dependency_overrides[get_current_session] = lambda: authenticated
    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(
        "talipot.api.v1.observability.build_summary",
        lambda *_args, **_kwargs: {
            "generated_at": datetime.now(UTC),
            "role": "owner",
            "window": "24h",
            "snapshot": {"available": True, "documents_count": 0},
            "ingestion": {"available": True, "queued_count": 0},
            "activity": {"available": True, "search_count": 0},
            "workers": {"available": True, "workers": []},
        },
    )
    try:
        with TestClient(app) as client:
            response = client.get("/v1/observability/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]
