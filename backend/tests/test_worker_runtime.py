from __future__ import annotations

from datetime import UTC, datetime
from threading import Event
from types import SimpleNamespace
from typing import ClassVar
from uuid import UUID, uuid4

from sqlalchemy import select

from talipot.models.worker_heartbeat import WorkerHeartbeat
from talipot.services.observability import register_worker
from talipot.workers import main as worker_main
from talipot.workers.main import (
    CleanupWorker,
    WorkerSupervisor,
    _run_cleanup_child,
    _run_ingestion_child,
)


class FakeProcess:
    created: ClassVar[list[FakeProcess]] = []

    def __init__(self, *, target, args, name) -> None:
        self.target = target
        self.args = args
        self.name = name
        self.started = False
        self.alive = False
        self.exitcode = None
        self.terminated = False
        self.joined = False
        self.created.append(self)

    def start(self) -> None:
        self.started = True
        self.alive = True

    def is_alive(self) -> bool:
        return self.alive

    def join(self, timeout=None) -> None:
        self.joined = True

    def terminate(self) -> None:
        self.terminated = True
        self.alive = False
        self.exitcode = 0

    def kill(self) -> None:
        self.terminated = True
        self.alive = False
        self.exitcode = -9


def _settings():
    return SimpleNamespace(
        database_url=worker_main.get_settings().database_url,
        worker_concurrency=2,
        cleanup_worker_concurrency=1,
        worker_poll_interval_seconds=0.01,
        worker_supervisor_restart_backoff_seconds=0,
    )


def test_supervisor_starts_isolated_ingestion_and_cleanup_children() -> None:
    FakeProcess.created.clear()
    supervisor = WorkerSupervisor(
        settings=_settings(),
        process_factory=FakeProcess,
        sleep=lambda _seconds: None,
    )

    supervisor.start()

    assert set(supervisor.children) == {"ingestion", "document_cleanup"}
    assert {child.process.name for child in supervisor.children.values()} == {
        "talipot-ingestion",
        "talipot-document_cleanup",
    }
    assert supervisor.children["ingestion"].process.target is _run_ingestion_child
    assert supervisor.children["document_cleanup"].process.target is _run_cleanup_child
    assert all(child.process.started for child in supervisor.children.values())
    assert (
        supervisor.children["ingestion"].worker_id
        != supervisor.children["document_cleanup"].worker_id
    )
    supervisor.stop()


def test_supervisor_restarts_only_failed_role_with_same_identity() -> None:
    FakeProcess.created.clear()
    supervisor = WorkerSupervisor(
        settings=_settings(),
        process_factory=FakeProcess,
        sleep=lambda _seconds: None,
    )
    failures: list[tuple[UUID, str]] = []
    supervisor._queue_failure = lambda child, code: failures.append(
        (child.worker_id, code)
    )
    supervisor.start()
    failed = supervisor.children["document_cleanup"]
    failed_process = failed.process
    ingestion = supervisor.children["ingestion"]
    failed_process.alive = False
    failed_process.exitcode = 1

    supervisor.monitor_once()

    assert failures == [(failed.worker_id, "child_process_exit")]
    assert supervisor.children["ingestion"].process is ingestion.process
    restarted = supervisor.children["document_cleanup"]
    assert restarted.process is not failed_process
    assert restarted.worker_id == failed.worker_id
    assert restarted.process.target is _run_cleanup_child
    supervisor.stop()


def test_supervisor_shutdown_terminates_all_children() -> None:
    FakeProcess.created.clear()
    supervisor = WorkerSupervisor(
        settings=_settings(),
        process_factory=FakeProcess,
        sleep=lambda _seconds: None,
    )
    supervisor.start()
    children = list(supervisor.children.values())

    supervisor.stop()

    assert supervisor.children == {}
    assert all(child.process.terminated and child.process.joined for child in children)


def test_supervisor_does_not_restart_after_shutdown_during_backoff(monkeypatch) -> None:
    settings = _settings()
    settings.worker_supervisor_restart_backoff_seconds = 5
    monkeypatch.setattr(worker_main, "time", SimpleNamespace(monotonic=lambda: 100))
    supervisor = WorkerSupervisor(settings=settings, process_factory=FakeProcess)
    monkeypatch.setattr(supervisor, "_queue_failure", lambda *_args: None)
    supervisor.start()
    supervisor.children["document_cleanup"].process.alive = False

    try:
        supervisor.monitor_once()
        assert supervisor.children["document_cleanup"].process is None

        supervisor.stopping = True
        worker_main.time.monotonic = lambda: 106
        supervisor.monitor_once()

        assert supervisor.children["document_cleanup"].process is None
    finally:
        supervisor.stop()


def test_supervisor_retries_spawn_failure_without_stopping_other_role(
    monkeypatch,
) -> None:
    settings = _settings()
    settings.worker_supervisor_restart_backoff_seconds = 5
    now = 100
    monkeypatch.setattr(worker_main, "time", SimpleNamespace(monotonic=lambda: now))
    failures = []

    class FailingRespawn(FakeProcess):
        def start(self) -> None:
            if self.name == "talipot-document_cleanup" and now == 105:
                raise OSError("process limit")
            super().start()

    supervisor = WorkerSupervisor(settings=settings, process_factory=FailingRespawn)
    monkeypatch.setattr(
        supervisor,
        "_queue_failure",
        lambda _child, code: failures.append(code),
    )
    supervisor.start()
    ingestion = supervisor.children["ingestion"].process
    failed = supervisor.children["document_cleanup"]
    failed.process.alive = False

    try:
        supervisor.monitor_once()
        now = 105
        supervisor.monitor_once()

        assert failures == ["child_process_exit", "child_spawn_failed"]
        assert failed.process is None
        assert ingestion.is_alive()

        now = 109
        supervisor.monitor_once()
        assert failed.process is None

        now = 110
        supervisor.monitor_once()
        assert failed.process.is_alive()
        assert supervisor.children["ingestion"].process is ingestion
    finally:
        supervisor.stop()


def test_supervisor_restarts_a_child_that_exits_cleanly() -> None:
    FakeProcess.created.clear()
    supervisor = WorkerSupervisor(
        settings=_settings(),
        process_factory=FakeProcess,
        sleep=lambda _seconds: None,
    )
    failures: list[tuple[UUID, str]] = []
    supervisor._queue_failure = lambda child, code: failures.append(
        (child.worker_id, code)
    )
    supervisor.start()
    failed = supervisor.children["document_cleanup"]
    failed_process = failed.process
    failed_process.alive = False
    failed_process.exitcode = 0

    supervisor.monitor_once()

    assert failures == [(failed.worker_id, "child_process_exit")]
    assert supervisor.children["document_cleanup"].process is not failed_process
    supervisor.stop()


def test_cleanup_worker_handles_session_creation_failure(monkeypatch) -> None:
    failures: list[str] = []

    def failing_session_factory():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(
        worker_main,
        "_record_processing_failure",
        lambda _factory, *, worker_id, failure_code: failures.append(failure_code),
    )
    worker = CleanupWorker(
        settings=SimpleNamespace(),
        session_factory=failing_session_factory,
        storage=object(),
        worker_id=UUID(int=1),
    )
    worker.ready = True

    assert worker.run_once() is False
    assert failures == ["cleanup_processing_failed"]


def test_cleanup_worker_stop_ignores_session_creation_failure() -> None:
    def failing_session_factory():
        raise RuntimeError("database unavailable")

    worker = CleanupWorker(
        settings=SimpleNamespace(),
        session_factory=failing_session_factory,
        storage=object(),
        worker_id=UUID(int=1),
    )

    worker.stop()

    assert worker.stopping is True


def test_supervisor_handles_failure_session_creation() -> None:
    attempted = Event()

    def failing_session_factory():
        attempted.set()
        raise RuntimeError("database unavailable")

    supervisor = WorkerSupervisor(
        settings=_settings(),
        process_factory=FakeProcess,
        session_factory=failing_session_factory,
        sleep=lambda _seconds: None,
    )
    supervisor.start()
    failed_process = supervisor.children["document_cleanup"].process
    failed_process.alive = False

    try:
        supervisor.monitor_once()

        assert attempted.wait(timeout=2)
        assert supervisor.children["document_cleanup"].process is not failed_process
    finally:
        supervisor.stop()


def test_supervisor_restarts_both_roles_while_failure_reporting_is_blocked(
    monkeypatch,
) -> None:
    reporting = Event()
    release_reporter = Event()
    reported_both = Event()
    roles = []

    def delayed_report(failure):
        reporting.set()
        release_reporter.wait(timeout=5)
        roles.append(failure.role)
        if len(roles) == 2:
            reported_both.set()

    supervisor = WorkerSupervisor(settings=_settings(), process_factory=FakeProcess)
    monkeypatch.setattr(supervisor, "_record_failure", delayed_report)
    supervisor.start()
    failed = {role: child.process for role, child in supervisor.children.items()}
    for process in failed.values():
        process.alive = False

    try:
        supervisor.monitor_once()

        assert reporting.wait(timeout=2)
        assert not roles
        for role, child in supervisor.children.items():
            assert child.process is not failed[role]
            assert child.process.is_alive()

        release_reporter.set()
        assert reported_both.wait(timeout=2)
        assert roles == ["ingestion", "document_cleanup"]
    finally:
        release_reporter.set()
        supervisor.stop()


def test_failure_report_times_out_on_locked_heartbeat_and_can_write_again(
    db_session, caplog
) -> None:
    worker_id = uuid4()
    register_worker(db_session, worker_id=worker_id, capacity=1)
    statement = select(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == worker_id)
    db_session.scalar(statement.with_for_update())
    supervisor = WorkerSupervisor(settings=_settings(), process_factory=FakeProcess)
    failure = worker_main._WorkerFailure(
        worker_id, "ingestion", 1, "child_process_exit", datetime.now(UTC)
    )

    try:
        supervisor._record_failure(failure)
        assert "worker failure heartbeat update failed" in caplog.text
    finally:
        db_session.rollback()

    supervisor._record_failure(failure)
    assert db_session.scalar(statement).last_failure_code == "child_process_exit"
