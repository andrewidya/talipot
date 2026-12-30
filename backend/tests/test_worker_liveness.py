from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import CheckConstraint, UniqueConstraint, select

from talipot.core.config import Settings
from talipot.models.worker_heartbeat import WorkerHeartbeat
from talipot.services import observability


class FakeResult:
    rowcount = 1


class FakeSession:
    def __init__(self, rows=None) -> None:
        self.rows = rows or []
        self.commits = 0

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
        "ck_worker_heartbeats_role",
        "ck_worker_heartbeats_restart_count",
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


def test_worker_heartbeat_lifecycle_commits_each_transition(db_session) -> None:
    worker_id = uuid4()

    heartbeat = observability.register_worker(
        db_session, worker_id=worker_id, capacity=2
    )
    assert heartbeat.worker_id == worker_id
    assert heartbeat.status == "starting"
    assert observability.mark_worker_ready(db_session, worker_id=worker_id)
    assert observability.refresh_worker(db_session, worker_id=worker_id)
    assert observability.stop_worker(db_session, worker_id=worker_id)
    assert heartbeat.status == "stopped"


def test_worker_failure_creates_bounded_heartbeat_for_startup_failure(
    db_session,
) -> None:
    worker_id = uuid4()

    assert observability.record_worker_failure(
        db_session,
        worker_id=worker_id,
        failure_code="child_process_exit",
        role="document_cleanup",
        capacity=2,
    )

    heartbeat = db_session.scalar(
        select(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == worker_id)
    )
    assert heartbeat.worker_id == worker_id
    assert heartbeat.role == "document_cleanup"
    assert heartbeat.capacity == 2
    assert heartbeat.status == "stopped"
    assert heartbeat.restart_count == 1
    assert heartbeat.last_failure_code == "child_process_exit"


def test_late_child_exit_report_preserves_replacement_heartbeat(db_session) -> None:
    worker_id = uuid4()
    occurred_at = datetime.now(UTC) - timedelta(seconds=10)
    worker = observability.register_worker(db_session, worker_id=worker_id, capacity=2)
    observability.mark_worker_ready(db_session, worker_id=worker_id)
    last_heartbeat_at = worker.last_heartbeat_at

    assert observability.record_worker_failure(
        db_session,
        worker_id=worker_id,
        failure_code="child_process_exit",
        occurred_at=occurred_at,
    )
    db_session.refresh(worker)

    assert worker.status == "ready"
    assert worker.stopped_at is None
    assert worker.last_heartbeat_at == last_heartbeat_at
    assert worker.restart_count == 1
    assert worker.last_failure_at == occurred_at
    assert worker.last_failure_code == "child_process_exit"


def test_worker_summary_keeps_failed_role_visible_through_restart_backoff(
    db_session,
) -> None:
    settings = Settings(
        worker_liveness_timeout_seconds=60,
        worker_supervisor_restart_backoff_seconds=300,
        worker_poll_interval_seconds=1,
    )
    failed_role, explicitly_stopped_role = uuid4(), uuid4()
    observability.register_worker(
        db_session, worker_id=explicitly_stopped_role, capacity=1
    )
    observability.stop_worker(db_session, worker_id=explicitly_stopped_role)
    failed_at = datetime.now(UTC)
    observability.record_worker_failure(
        db_session,
        worker_id=failed_role,
        failure_code="child_spawn_failed",
        role="document_cleanup",
        occurred_at=failed_at,
    )

    during_backoff = observability._workers(
        db_session, settings, failed_at + timedelta(seconds=299)
    )
    after_backoff = observability._workers(
        db_session, settings, failed_at + timedelta(seconds=302)
    )

    assert [worker["worker_id"] for worker in during_backoff["workers"]] == [
        failed_role
    ]
    assert during_backoff["workers"][0]["status"] == "stopped"
    assert during_backoff["workers"][0]["last_failure_code"] == "child_spawn_failed"
    assert after_backoff["workers"] == []


def test_worker_processing_failure_preserves_ready_state_and_failure_metadata() -> None:
    session = FakeSession()
    worker_id = uuid4()

    assert observability.record_worker_processing_failure(
        session,
        worker_id=worker_id,
        failure_code="cleanup_processing_failed",
    )

    assert session.commits == 1


def test_worker_summary_marks_old_non_stopped_worker_stale() -> None:
    now = datetime.now(UTC)
    row = SimpleNamespace(
        worker_id=uuid4(),
        status="ready",
        started_at=now - timedelta(minutes=3),
        last_heartbeat_at=now - timedelta(minutes=2),
        stopped_at=None,
        capacity=2,
        role="ingestion",
        restart_count=1,
        last_failure_code="child_process_exit",
        last_failure_at=now - timedelta(minutes=2),
    )
    summary = observability._workers(
        FakeSession([row]),
        Settings(worker_liveness_timeout_seconds=60),
        now,
    )

    assert summary["workers"][0]["stale"] is True
    assert summary["workers"][0]["status"] == "ready"
    assert summary["workers"][0]["role"] == "ingestion"
    assert summary["workers"][0]["restart_count"] == 1
    assert summary["workers"][0]["last_failure_code"] == "child_process_exit"
