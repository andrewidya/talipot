from types import SimpleNamespace
from uuid import uuid4

import pytest

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.schemas.generated.models import UpdateWorkspaceSettingsRequest
from talipot.services import workspace


class FakeDb:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def tenant():
    return SimpleNamespace(id=uuid4(), name="Old name", slug="old-name")


def actor(role: str) -> Principal:
    return Principal(
        user_id=uuid4(),
        tenant_id=uuid4(),
        role=role,
        acl_roles=("public",),
    )


def test_settings_view_contains_only_allowlisted_runtime_values() -> None:
    runtime = SimpleNamespace(
        embedding_model="embedding",
        embedding_revision="revision",
        embedding_dimension=384,
        worker_concurrency=2,
        upload_max_bytes=100,
        parser_max_bytes=90,
        ingestion_max_attempts=3,
        retrieval_rate_limit_attempts=30,
        retrieval_rate_limit_window_seconds=60,
        database_url="postgresql://secret",
        storage_path="/private",
    )

    view = workspace.get_settings_view(tenant(), runtime)

    assert view["deployment"]["embedding_model"] == "embedding"
    assert "database_url" not in view["deployment"]
    assert "storage_path" not in view["deployment"]


def test_owner_update_is_atomic_and_audits_changed_fields(monkeypatch) -> None:
    db = FakeDb()
    current_tenant = tenant()
    events = []
    monkeypatch.setattr(
        workspace,
        "record_event",
        lambda *_args, **kwargs: events.append(kwargs),
    )
    monkeypatch.setattr(
        workspace,
        "get_settings_view",
        lambda current, _settings=None: {"id": current.id, "name": current.name},
    )

    result = workspace.update_settings(
        db,
        tenant=current_tenant,
        principal=actor("owner"),
        name=" New name ",
        request_id="req-1",
        ip="127.0.0.1",
        user_agent="test",
    )

    assert result["name"] == "New name"
    assert db.commits == 1
    assert events[0]["action"] == "workspace.settings.updated"
    assert events[0]["metadata"] == {"changed_fields": ["name"]}


def test_editor_update_is_denied_without_mutating_workspace(monkeypatch) -> None:
    db = FakeDb()
    current_tenant = tenant()
    monkeypatch.setattr(workspace, "record_event", lambda *_args, **_kwargs: None)

    with pytest.raises(AppError) as error:
        workspace.update_settings(
            db,
            tenant=current_tenant,
            principal=actor("editor"),
            name="New name",
            request_id="req-2",
            ip=None,
            user_agent=None,
        )

    assert error.value.status_code == 403
    assert current_tenant.name == "Old name"
    assert db.commits == 1


def test_settings_audit_failure_rolls_back_mutation(monkeypatch) -> None:
    db = FakeDb()
    current_tenant = tenant()
    monkeypatch.setattr(
        workspace,
        "record_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("audit unavailable")
        ),
    )

    with pytest.raises(AppError) as error:
        workspace.update_settings(
            db,
            tenant=current_tenant,
            principal=actor("admin"),
            name="New name",
            request_id="req-3",
            ip=None,
            user_agent=None,
        )

    assert error.value.status_code == 500
    assert db.rollbacks == 1
    assert db.commits == 0


def test_settings_request_rejects_deployment_and_unknown_fields() -> None:
    with pytest.raises(ValueError):
        UpdateWorkspaceSettingsRequest.model_validate(
            {"name": "Workspace", "database_url": "secret"}
        )
