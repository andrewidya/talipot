from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from talipot.api.deps import get_current_auth, get_db
from talipot.api.v1 import observability as observability_api
from talipot.api.v1 import workspace as workspace_api
from talipot.core.rbac import Principal
from talipot.core.security import hash_secret
from talipot.main import app
from talipot.services.auth import AuthenticatedApiKey, AuthenticatedSession


def _session_auth(
    role: str,
    *,
    tenant_id: UUID | None = None,
    csrf_token: str = "csrf-token",
) -> AuthenticatedSession:
    current_tenant = SimpleNamespace(
        id=tenant_id or uuid4(),
        name="Acme",
        slug="acme",
    )
    return AuthenticatedSession(
        session=SimpleNamespace(
            token_hash=hash_secret("test-session-cookie"),
            csrf_hash=hash_secret(csrf_token),
        ),
        user=SimpleNamespace(id=uuid4()),
        tenant=current_tenant,
        membership=SimpleNamespace(role=role, acl_roles=["public"]),
    )


def _api_key_auth() -> AuthenticatedApiKey:
    tenant_id = uuid4()
    key_id = uuid4()
    principal = Principal(
        user_id=None,
        tenant_id=tenant_id,
        role="owner",
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=key_id,
    )
    credentials = SimpleNamespace(
        principal=principal,
        key=SimpleNamespace(id=key_id),
    )
    return AuthenticatedApiKey(
        credentials=credentials,
        tenant=SimpleNamespace(id=tenant_id, name="Acme", slug="acme"),
    )


def _settings_payload(tenant_id: UUID) -> dict:
    return {
        "id": tenant_id,
        "name": "Updated Acme",
        "slug": "acme",
        "deployment": {
            "embedding_model": "embedding",
            "embedding_revision": "revision",
            "embedding_dimension": 384,
            "worker_concurrency": 2,
            "upload_max_bytes": 100,
            "parser_max_bytes": 90,
            "ingestion_max_attempts": 3,
            "retrieval_rate_limit_attempts": 30,
            "retrieval_rate_limit_window_seconds": 60,
        },
    }


def test_observability_route_requires_a_session() -> None:
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.get("/v1/observability/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_observability_route_rejects_api_keys() -> None:
    app.dependency_overrides[get_current_auth] = _api_key_auth
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.get("/v1/observability/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"


def test_observability_route_serializes_limited_editor_summary(monkeypatch) -> None:
    authenticated = _session_auth("editor")
    monkeypatch.setattr(
        observability_api,
        "build_summary",
        lambda *_args, **_kwargs: {
            "generated_at": "2026-12-25T12:00:00Z",
            "role": "editor",
            "window": "24h",
            "snapshot": {
                "available": True,
                "collections_count": 0,
                "documents_count": 0,
                "documents_by_status": {},
            },
            "ingestion": {
                "available": True,
                "queued_count": 0,
                "processing_count": 0,
                "ready_count": 0,
                "failed_count": 0,
            },
            "activity": {"available": False, "error_code": "role_restricted"},
            "workers": {"available": False, "error_code": "role_restricted"},
        },
    )
    app.dependency_overrides[get_current_auth] = lambda: authenticated
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.get("/v1/observability/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "editor"
    assert body["activity"]["error_code"] == "role_restricted"
    assert body["workers"]["error_code"] == "role_restricted"
    assert "members_count" not in body["snapshot"]


def test_workspace_settings_route_requires_a_session() -> None:
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.get("/v1/workspace/settings")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_workspace_settings_update_requires_csrf(monkeypatch) -> None:
    authenticated = _session_auth("owner")
    called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(workspace_api, "update_settings", fail_if_called)
    app.dependency_overrides[get_current_auth] = lambda: authenticated
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            response = client.patch(
                "/v1/workspace/settings",
                json={"name": "Updated Acme"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"
    assert called is False


def test_workspace_settings_update_uses_current_tenant_and_csrf(
    monkeypatch,
) -> None:
    authenticated = _session_auth("owner")
    payload = _settings_payload(authenticated.tenant.id)
    monkeypatch.setattr(
        workspace_api,
        "update_settings",
        lambda *_args, **_kwargs: payload,
    )
    app.dependency_overrides[get_current_auth] = lambda: authenticated
    app.dependency_overrides[get_db] = lambda: object()
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            response = client.patch(
                "/v1/workspace/settings",
                json={"name": "Updated Acme"},
                headers={"X-CSRF-Token": "csrf-token"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["id"] == str(authenticated.tenant.id)


def test_workspace_settings_update_rejects_api_keys(monkeypatch) -> None:
    events: list[dict] = []

    class FakeDb:
        def commit(self) -> None:
            return None

        def rollback(self) -> None:
            return None

    monkeypatch.setattr(
        workspace_api,
        "record_event",
        lambda *_args, **kwargs: events.append(kwargs),
    )
    app.dependency_overrides[get_current_auth] = _api_key_auth
    app.dependency_overrides[get_db] = FakeDb
    try:
        with TestClient(app) as client:
            response = client.patch(
                "/v1/workspace/settings",
                json={"name": "Not allowed"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"
    assert events[0]["action"] == "workspace.settings.denied"
