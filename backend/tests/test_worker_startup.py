from types import SimpleNamespace
from uuid import uuid4

import pytest

from talipot.core.ml_models import EmbeddingRuntimeError
from talipot.services.ingestion import JobLease, ProcessingOutcome
from talipot.workers import main as worker_main
from talipot.workers.main import IngestionWorker


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True


def test_worker_is_not_ready_when_model_loading_fails() -> None:
    def fail_loader():
        raise EmbeddingRuntimeError("model unavailable")

    worker = IngestionWorker(runtime_loader=fail_loader)

    with pytest.raises(EmbeddingRuntimeError):
        worker.start()

    assert worker.ready is False
    with pytest.raises(RuntimeError, match="not ready"):
        worker.run_once()


def test_worker_stop_prevents_new_claims() -> None:
    worker = IngestionWorker(runtime_loader=lambda: object())
    worker.ready = True
    worker.embedding_service = object()
    worker.stop()

    assert worker.run_once() is False


@pytest.mark.parametrize(
    ("status", "failure_code"),
    [
        ("ready", None),
        ("queued", "embedding_unavailable"),
        ("failed", "parser_malformed"),
    ],
)
def test_run_once_wires_heartbeat_and_reports_processing_failures(
    monkeypatch, status, failure_code
) -> None:
    lease = JobLease(
        job_id=uuid4(),
        tenant_id=uuid4(),
        document_id=uuid4(),
        lease_token=uuid4(),
        attempts=1,
        lease_expires_at=None,
    )
    captured: dict[str, object] = {}
    failures = []

    def session_factory():
        return FakeSession()

    def fake_heartbeat(**kwargs) -> None:
        captured.update(kwargs)
        kwargs["stop_event"].wait()

    monkeypatch.setattr(worker_main, "_lease_heartbeat", fake_heartbeat)
    monkeypatch.setattr(worker_main, "claim_next_job", lambda _db: lease)

    def fake_process(_db, **kwargs):
        return ProcessingOutcome(status, kwargs["lease"].attempts, failure_code)

    monkeypatch.setattr(
        worker_main,
        "process_claimed_job",
        fake_process,
    )
    monkeypatch.setattr(worker_main, "record_event", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        worker_main,
        "record_worker_processing_failure",
        lambda _db, *, worker_id, failure_code: failures.append(
            (worker_id, failure_code)
        ),
    )

    worker = IngestionWorker(
        settings=SimpleNamespace(ingestion_lease_seconds=30, worker_concurrency=1),
        session_factory=session_factory,
        storage=object(),
        worker_id=uuid4(),
    )
    worker.ready = True
    worker.embedding_service = object()

    assert worker.run_once() is True
    assert captured["lease"] == lease
    assert captured["session_factory"] is session_factory
    assert failures == ([(worker.worker_id, failure_code)] if failure_code else [])


def test_lease_heartbeat_renews_until_stopped(monkeypatch) -> None:
    session = FakeSession()
    renewals = []
    lease = JobLease(
        job_id=uuid4(),
        tenant_id=uuid4(),
        document_id=uuid4(),
        lease_token=uuid4(),
        attempts=1,
        lease_expires_at=None,
    )
    stop_event = worker_main.threading.Event()
    lease_lost = worker_main.threading.Event()

    def fake_renewal(_db, **kwargs):
        renewals.append(kwargs)
        stop_event.set()
        return True

    monkeypatch.setattr(worker_main, "renew_job_lease", fake_renewal)
    worker_main._lease_heartbeat(
        session_factory=lambda: session,
        lease=lease,
        lease_seconds=1,
        stop_event=stop_event,
        lease_lost=lease_lost,
    )

    assert renewals == [
        {
            "job_id": lease.job_id,
            "lease_token": lease.lease_token,
            "lease_seconds": 1,
        }
    ]
    assert session.closed is True
    assert not lease_lost.is_set()


def test_lease_heartbeat_fences_when_session_creation_fails() -> None:
    lease_lost = worker_main.threading.Event()

    def failing_session_factory():
        raise RuntimeError("database unavailable")

    worker_main._lease_heartbeat(
        session_factory=failing_session_factory,
        lease=JobLease(
            job_id=uuid4(),
            tenant_id=uuid4(),
            document_id=uuid4(),
            lease_token=uuid4(),
            attempts=1,
            lease_expires_at=None,
        ),
        lease_seconds=30,
        stop_event=worker_main.threading.Event(),
        lease_lost=lease_lost,
    )

    assert lease_lost.is_set()


def test_lease_heartbeat_fences_when_renewal_fails(monkeypatch) -> None:
    session = FakeSession()
    lease_lost = worker_main.threading.Event()

    def failing_renewal(_db, **_kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(worker_main, "renew_job_lease", failing_renewal)
    worker_main._lease_heartbeat(
        session_factory=lambda: session,
        lease=JobLease(
            job_id=uuid4(),
            tenant_id=uuid4(),
            document_id=uuid4(),
            lease_token=uuid4(),
            attempts=1,
            lease_expires_at=None,
        ),
        lease_seconds=1,
        stop_event=worker_main.threading.Event(),
        lease_lost=lease_lost,
    )

    assert lease_lost.is_set()
    assert session.closed is True


def test_worker_heartbeat_logs_session_creation_failure_and_retries(
    caplog, monkeypatch
) -> None:
    class WaitSequence:
        def __init__(self) -> None:
            self.calls = 0

        def wait(self, _interval: float) -> bool:
            self.calls += 1
            return self.calls > 2

    calls = 0
    sessions = []

    def failing_session_factory():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("database unavailable")
        session = FakeSession()
        sessions.append(session)
        return session

    worker = IngestionWorker(
        settings=SimpleNamespace(
            worker_concurrency=1,
            worker_heartbeat_interval_seconds=1,
        ),
        session_factory=failing_session_factory,
        storage=object(),
    )
    worker.worker_id = uuid4()
    worker._heartbeat_stop = WaitSequence()
    monkeypatch.setattr(worker_main, "refresh_worker", lambda *_args, **_kwargs: True)

    with caplog.at_level("WARNING", logger="talipot.worker"):
        worker._heartbeat_loop()

    assert calls == 2
    assert "worker heartbeat refresh failed" in caplog.text
    assert sessions[0].closed is True


def test_run_forever_starts_configured_worker_loops() -> None:
    started: list[bool] = []
    worker = IngestionWorker(
        settings=SimpleNamespace(worker_concurrency=3),
        storage=object(),
    )
    worker.ready = True
    worker._run_loop = lambda: started.append(True)

    worker.run_forever()

    assert len(started) == 3
