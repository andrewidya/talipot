from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import CheckConstraint, UniqueConstraint

from talipot.models.worker_heartbeat import WorkerHeartbeat
from talipot.services import observability


class FakeResult:
    rowcount = 1


class FakeSession:
    def __init__(self, rows=None) -> None:
        self.rows = rows or []
        self.added = []
        self.commits = 0

    def add(self, item) -> None:
        self.added.append(item)

    def execute(self, _statement):
        return FakeResult()

    def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self.rows)

    def commit(self) -> None:
        self.commits += 1


def test_worker_heartbeat_model_has_bounded_lifecycle_constraints() -> None:
    constraints = {
        constraint.name
        for constraint in WorkerHeartbeat.__table__.constraints
        if isinstance(constraint, (CheckConstraint, UniqueConstraint))
    }

    assert constraints == {
        "ck_worker_heartbeats_status",
        "ck_worker_heartbeats_capacity",
        "uq_worker_heartbeats_worker_id",
    }
    assert {index.name for index in WorkerHeartbeat.__table__.indexes} == {
        "ix_worker_heartbeats_status",
        "ix_worker_heartbeats_last_heartbeat_at",
    }
    assert not WorkerHeartbeat.__table__.c.worker_id.nullable
    assert not WorkerHeartbeat.__table__.c.capacity.nullable
    assert not WorkerHeartbeat.__table__.c.status.nullable


def test_worker_heartbeat_model_is_deployment_owned() -> None:
    assert "tenant_id" not in WorkerHeartbeat.__table__.columns
    assert any(
        constraint.name == "uq_worker_heartbeats_worker_id"
        for constraint in WorkerHeartbeat.__table__.constraints
    )


def test_worker_heartbeat_lifecycle_commits_each_transition() -> None:
    session = FakeSession()
    worker_id = uuid4()

    heartbeat = observability.register_worker(session, worker_id=worker_id, capacity=2)
    assert heartbeat.worker_id == worker_id
    assert heartbeat.status == "starting"
    assert observability.mark_worker_ready(session, worker_id=worker_id) is True
    assert observability.refresh_worker(session, worker_id=worker_id) is True
    assert observability.stop_worker(session, worker_id=worker_id) is True
    assert session.commits == 4


def test_worker_summary_marks_old_non_stopped_worker_stale() -> None:
    now = datetime.now(UTC)
    row = SimpleNamespace(
        worker_id=uuid4(),
        status="ready",
        started_at=now - timedelta(minutes=3),
        last_heartbeat_at=now - timedelta(minutes=2),
        stopped_at=None,
        capacity=2,
    )
    summary = observability._workers(
        FakeSession([row]),
        SimpleNamespace(worker_liveness_timeout_seconds=60),
        now,
    )

    assert summary["workers"][0]["stale"] is True
    assert summary["workers"][0]["status"] == "ready"
