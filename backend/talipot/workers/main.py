from __future__ import annotations

import argparse
import logging
import multiprocessing
import signal
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from queue import Empty, Full, Queue

from sqlalchemy import text

from talipot.core.config import Settings, get_settings
from talipot.core.ml_models import EmbeddingRuntime, load_embedding_runtime
from talipot.db.session import (
    SessionLocal,
    cleanup_session_factory,
    worker_failure_session_factory,
)
from talipot.services.audit import record_event
from talipot.services.cleanup_reconciler import DocumentCleanupReconciler
from talipot.services.embeddings import EmbeddingService
from talipot.services.ingestion import (
    JobLease,
    ProcessingOutcome,
    claim_next_job,
    process_claimed_job,
    renew_job_lease,
)
from talipot.services.observability import (
    cleanup_workers,
    mark_worker_ready,
    record_worker_failure,
    record_worker_processing_failure,
    refresh_worker,
    register_worker,
    stop_worker,
)
from talipot.services.storage import LocalFileStorage

logger = logging.getLogger("talipot.worker")


def _record_processing_failure(
    session_factory: Callable,
    *,
    worker_id: uuid.UUID | None,
    failure_code: str,
) -> None:
    if worker_id is None:
        return
    db = None
    try:
        db = session_factory()
        record_worker_processing_failure(
            db,
            worker_id=worker_id,
            failure_code=failure_code,
        )
    except Exception:
        if db is not None:
            db.rollback()
        logger.warning("worker processing failure update failed")
    finally:
        if db is not None:
            db.close()


def _lease_heartbeat(
    *,
    session_factory: Callable,
    lease: JobLease,
    lease_seconds: int,
    stop_event: threading.Event,
    lease_lost: threading.Event,
) -> None:
    """Renew a claimed job from a session that is isolated from processing."""
    heartbeat_db = None
    try:
        heartbeat_db = session_factory()
        interval = max(1.0, lease_seconds / 3)
        while not stop_event.wait(interval):
            try:
                renewed = renew_job_lease(
                    heartbeat_db,
                    job_id=lease.job_id,
                    lease_token=lease.lease_token,
                    lease_seconds=lease_seconds,
                )
            except Exception:
                if heartbeat_db is not None:
                    heartbeat_db.rollback()
                logger.error("ingestion lease renewal failed")
                lease_lost.set()
                return
            if not renewed:
                lease_lost.set()
                return
    except Exception:
        lease_lost.set()
        logger.error("ingestion lease heartbeat unavailable")
    finally:
        if heartbeat_db is not None:
            heartbeat_db.close()


class IngestionWorker:
    """Own one model runtime and claim jobs only after startup is ready."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        session_factory: Callable = SessionLocal,
        runtime_loader: Callable[[], EmbeddingRuntime] = load_embedding_runtime,
        storage=None,
        worker_id: uuid.UUID | None = None,
        role: str = "ingestion",
    ) -> None:
        self.settings = settings or get_settings()
        self.session_factory = session_factory
        self.runtime_loader = runtime_loader
        self.storage = storage or LocalFileStorage(self.settings.storage_path)
        self.embedding_service: EmbeddingService | None = None
        self.ready = False
        self.stopping = False
        self._stop_event = threading.Event()
        self._heartbeat_stop = threading.Event()
        self.worker_id = worker_id
        self.role = role
        self._heartbeat_thread: threading.Thread | None = None
        self._job_slots = threading.BoundedSemaphore(self.settings.worker_concurrency)

    def start(self) -> None:
        runtime = self.runtime_loader()
        self.embedding_service = EmbeddingService(
            runtime,
            batch_size=self.settings.embedding_batch_size,
            max_tokens=self.settings.embedding_max_tokens,
        )
        self.worker_id = self.worker_id or uuid.uuid4()
        try:
            db = self.session_factory()
            try:
                cleanup_workers(db)
                register_worker(
                    db,
                    worker_id=self.worker_id,
                    capacity=self.settings.worker_concurrency,
                    role=self.role,
                )
                mark_worker_ready(db, worker_id=self.worker_id)
            finally:
                db.close()
        except Exception:
            logger.warning("worker heartbeat registration failed")
            raise
        self.ready = True
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            daemon=True,
            name="worker-heartbeat",
        )
        self._heartbeat_thread.start()

    def stop(self) -> None:
        self.stopping = True
        self._stop_event.set()
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=2)
        if self.worker_id is not None:
            try:
                db = self.session_factory()
                try:
                    stop_worker(db, worker_id=self.worker_id)
                finally:
                    db.close()
            except Exception:
                logger.warning("worker heartbeat stop failed")

    def _heartbeat_loop(self) -> None:
        interval = self.settings.worker_heartbeat_interval_seconds
        while not self._heartbeat_stop.wait(interval):
            if self.worker_id is None:
                return
            db = None
            try:
                db = self.session_factory()
                refresh_worker(db, worker_id=self.worker_id)
            except Exception:
                if db is not None:
                    db.rollback()
                logger.warning("worker heartbeat refresh failed")
            finally:
                if db is not None:
                    db.close()

    def _run_loop(self) -> None:
        while not self.stopping:
            claimed = self.run_once()
            if not claimed:
                self._stop_event.wait(self.settings.worker_poll_interval_seconds)

    def run_once(self) -> bool:
        if not self.ready or self.embedding_service is None:
            raise RuntimeError("worker is not ready")
        if self.stopping:
            return False
        if not self._job_slots.acquire(blocking=False):
            return False
        db = None
        try:
            db = self.session_factory()
            lease = claim_next_job(db)
            if lease is None:
                return False
            stop_heartbeat = threading.Event()
            lease_lost = threading.Event()
            heartbeat = threading.Thread(
                target=_lease_heartbeat,
                kwargs={
                    "session_factory": self.session_factory,
                    "lease": lease,
                    "lease_seconds": self.settings.ingestion_lease_seconds,
                    "stop_event": stop_heartbeat,
                    "lease_lost": lease_lost,
                },
                daemon=True,
                name=f"ingestion-lease-{lease.job_id}",
            )
            heartbeat.start()
            try:
                outcome = process_claimed_job(
                    db,
                    lease=lease,
                    storage=self.storage,
                    embedding_service=self.embedding_service,
                    lease_lost=lease_lost.is_set,
                )
            finally:
                stop_heartbeat.set()
                heartbeat.join(timeout=2)
            self._report_outcome(db, lease, outcome)
            return True
        except Exception:
            if db is not None:
                db.rollback()
            _record_processing_failure(
                self.session_factory,
                worker_id=self.worker_id,
                failure_code="job_processing_failed",
            )
            logger.error("worker job execution failed")
            return False
        finally:
            if db is not None:
                db.close()
            self._job_slots.release()

    def _report_outcome(self, db, lease: JobLease, outcome: ProcessingOutcome) -> None:
        if outcome.status == "stale":
            logger.info("ingestion lease was fenced job_id=%s", lease.job_id)
            return
        if outcome.status in {"queued", "failed"} and outcome.failure_code:
            _record_processing_failure(
                self.session_factory,
                worker_id=self.worker_id,
                failure_code=outcome.failure_code,
            )
        logger.info(
            "ingestion job finished status=%s attempts=%s failure_code=%s",
            outcome.status,
            outcome.attempts,
            outcome.failure_code or "none",
        )
        action = {
            "ready": "document.ingestion_ready",
            "queued": "document.ingestion_retry",
            "failed": "document.ingestion_failed",
        }.get(outcome.status, "document.ingestion_failed")
        record_event(
            db,
            tenant_id=lease.tenant_id,
            actor_type="worker",
            actor_id="ingestion-worker",
            action=action,
            result="ok" if outcome.status != "failed" else "failed",
            request_id=f"job:{lease.job_id}",
            resource_type="document",
            resource_id=str(lease.document_id),
            metadata={
                "attempt_count": outcome.attempts,
                "failure_code": outcome.failure_code,
            },
        )
        db.commit()

    def run_forever(self) -> None:
        if not self.ready:
            self.start()
        workers = [
            threading.Thread(
                target=self._run_loop,
                daemon=True,
                name=f"ingestion-worker-{index + 1}",
            )
            for index in range(self.settings.worker_concurrency)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()


class CleanupWorker:
    """Process durable raw-object cleanup without loading the embedding runtime."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        session_factory: Callable | None = None,
        storage=None,
        worker_id: uuid.UUID | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.session_factory = session_factory or cleanup_session_factory(self.settings)
        self.storage = storage or LocalFileStorage(self.settings.storage_path)
        self.worker_id = worker_id
        self.ready = False
        self.stopping = False
        self._heartbeat_stop = threading.Event()
        self._stop_event = threading.Event()
        self._heartbeat_thread: threading.Thread | None = None

    def start(self) -> None:
        self.worker_id = self.worker_id or uuid.uuid4()
        db = self.session_factory()
        try:
            register_worker(
                db,
                worker_id=self.worker_id,
                capacity=self.settings.cleanup_worker_concurrency,
                role="document_cleanup",
            )
            mark_worker_ready(db, worker_id=self.worker_id)
        finally:
            db.close()
        self.ready = True
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            daemon=True,
            name="cleanup-heartbeat",
        )
        self._heartbeat_thread.start()

    def stop(self) -> None:
        self.stopping = True
        self._stop_event.set()
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=2)
        if self.worker_id is not None:
            db = None
            try:
                db = self.session_factory()
                stop_worker(db, worker_id=self.worker_id)
            except Exception:
                if db is not None:
                    db.rollback()
                logger.warning("cleanup worker heartbeat stop failed")
            finally:
                if db is not None:
                    db.close()

    def _heartbeat_loop(self) -> None:
        interval = self.settings.worker_heartbeat_interval_seconds
        while not self._heartbeat_stop.wait(interval):
            if self.worker_id is None:
                return
            db = None
            try:
                db = self.session_factory()
                refresh_worker(db, worker_id=self.worker_id)
            except Exception:
                if db is not None:
                    db.rollback()
                logger.warning("cleanup worker heartbeat refresh failed")
            finally:
                if db is not None:
                    db.close()

    def run_once(self) -> bool:
        if not self.ready:
            raise RuntimeError("cleanup worker is not ready")
        if self.stopping:
            return False
        db = None
        try:
            db = self.session_factory()
            reconciler = DocumentCleanupReconciler(
                storage=self.storage,
                lease_seconds=self.settings.cleanup_lease_seconds,
                retry_base_seconds=self.settings.cleanup_retry_base_seconds,
                retry_max_seconds=self.settings.cleanup_retry_max_seconds,
                on_failure=self._record_processing_failure,
            )
            return reconciler.reconcile_once(db)
        except Exception:
            if db is not None:
                db.rollback()
            self._record_processing_failure("cleanup_processing_failed")
            logger.error("cleanup reconciliation failed")
            return False
        finally:
            if db is not None:
                db.close()

    def _record_processing_failure(self, failure_code: str) -> None:
        _record_processing_failure(
            self.session_factory,
            worker_id=self.worker_id,
            failure_code=failure_code,
        )

    def run_forever(self) -> None:
        if not self.ready:
            self.start()
        workers = [
            threading.Thread(
                target=self._run_loop,
                daemon=True,
                name=f"cleanup-worker-{index + 1}",
            )
            for index in range(self.settings.cleanup_worker_concurrency)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()

    def _run_loop(self) -> None:
        while not self.stopping:
            processed = self.run_once()
            if not processed:
                self._stop_event.wait(self.settings.cleanup_poll_interval_seconds)


@dataclass
class _ManagedChild:
    role: str
    worker_id: uuid.UUID
    capacity: int
    target: Callable[[Settings, uuid.UUID], None]
    process: multiprocessing.Process | None = None
    restart_at: float = 0


@dataclass(frozen=True)
class _WorkerFailure:
    worker_id: uuid.UUID
    role: str
    capacity: int
    code: str
    occurred_at: datetime


def _run_ingestion_child(settings: Settings, worker_id: uuid.UUID) -> None:
    worker = IngestionWorker(settings=settings, worker_id=worker_id)
    _install_child_signal_handlers(worker.stop)
    worker.run_forever()
    worker.stop()


def _run_cleanup_child(settings: Settings, worker_id: uuid.UUID) -> None:
    worker = CleanupWorker(settings=settings, worker_id=worker_id)
    _install_child_signal_handlers(worker.stop)
    worker.run_forever()
    worker.stop()


def _install_child_signal_handlers(stop_callback: Callable[[], None]) -> None:
    def request_stop(_signum, _frame) -> None:
        stop_callback()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)


class WorkerSupervisor:
    """Supervise isolated ingestion and cleanup child processes."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        process_factory: Callable = multiprocessing.Process,
        session_factory: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.process_factory = process_factory
        self.session_factory = session_factory or worker_failure_session_factory(
            self.settings
        )
        self.sleep = sleep
        self.stopping = False
        self._children: dict[str, _ManagedChild] = {}
        self._failures: Queue[_WorkerFailure] = Queue(maxsize=32)
        self._failure_reporter: threading.Thread | None = None

    @property
    def children(self) -> dict[str, _ManagedChild]:
        return dict(self._children)

    def start(self) -> None:
        if self.stopping or self._children:
            return
        children = (
            _ManagedChild(
                "ingestion",
                uuid.uuid4(),
                self.settings.worker_concurrency,
                _run_ingestion_child,
            ),
            _ManagedChild(
                "document_cleanup",
                uuid.uuid4(),
                self.settings.cleanup_worker_concurrency,
                _run_cleanup_child,
            ),
        )
        self._children = {child.role: child for child in children}
        self.monitor_once()

    def _spawn(self, child: _ManagedChild) -> None:
        try:
            process = self.process_factory(
                target=child.target,
                args=(self.settings, child.worker_id),
                name=f"talipot-{child.role}",
            )
            process.start()
        except OSError, RuntimeError:
            self._schedule_restart(child, "child_spawn_failed")
            return
        child.process = process

    def monitor_once(self) -> None:
        for child in self._children.values():
            if self.stopping:
                return
            if child.process is not None:
                if child.process.is_alive():
                    continue
                child.process.join(timeout=0)
                child.process = None
                self._schedule_restart(child, "child_process_exit")
            if not self.stopping and time.monotonic() >= child.restart_at:
                self._spawn(child)

    def _schedule_restart(self, child: _ManagedChild, failure_code: str) -> None:
        child.restart_at = (
            time.monotonic() + self.settings.worker_supervisor_restart_backoff_seconds
        )
        logger.warning(
            "worker restart scheduled role=%s code=%s", child.role, failure_code
        )
        self._queue_failure(child, failure_code)

    def _queue_failure(self, child: _ManagedChild, failure_code: str) -> None:
        failure = _WorkerFailure(
            child.worker_id,
            child.role,
            child.capacity,
            failure_code,
            datetime.now(UTC),
        )
        try:
            self._failures.put_nowait(failure)
        except Full:
            logger.warning("worker failure report queue full role=%s", child.role)
        if self._failure_reporter is None:
            reporter = threading.Thread(
                target=self._report_failures,
                daemon=True,
                name="worker-failure-reporter",
            )
            try:
                reporter.start()
            except RuntimeError:
                logger.warning("worker failure reporter could not start")
                return
            self._failure_reporter = reporter

    def _report_failures(self) -> None:
        while not self.stopping:
            try:
                failure = self._failures.get(timeout=0.25)
            except Empty:
                continue
            self._record_failure(failure)

    def _wait(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not self.stopping:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self.sleep(min(remaining, 0.1))

    def _record_failure(self, failure: _WorkerFailure) -> None:
        try:
            with self.session_factory() as db:
                db.execute(text("SET LOCAL statement_timeout = '2s'"))
                db.execute(text("SET LOCAL lock_timeout = '1s'"))
                record_worker_failure(
                    db,
                    worker_id=failure.worker_id,
                    failure_code=failure.code,
                    role=failure.role,
                    capacity=failure.capacity,
                    occurred_at=failure.occurred_at,
                )
        except Exception:
            logger.warning("worker failure heartbeat update failed")

    def stop(self) -> None:
        self.stopping = True
        processes = [
            child.process
            for child in self._children.values()
            if child.process is not None
        ]
        for process in processes:
            if process.is_alive():
                process.terminate()
        for process in processes:
            process.join(timeout=5)
        for process in processes:
            if process.is_alive():
                process.kill()
                process.join(timeout=5)
        self._children.clear()

    def run_forever(self) -> None:
        try:
            self.start()
            while not self.stopping:
                self._wait(self.settings.worker_poll_interval_seconds)
                self.monitor_once()
        finally:
            self.stop()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Talipot RAG worker supervisor."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="claim and process at most one job, then exit",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    supervisor = WorkerSupervisor()
    worker: IngestionWorker | None = None
    once_shutdown = threading.Event()

    def request_stop(_signum, _frame) -> None:
        once_shutdown.set()
        if worker is not None:
            worker.stop()
        supervisor.stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        if args.once:
            worker = IngestionWorker()
            worker.start()
            if once_shutdown.is_set():
                worker.stop()
            worker.run_once()
            worker.stop()
        else:
            logger.info("worker supervisor starting")
            supervisor.run_forever()
    except Exception:
        logger.error("worker startup failed")
        return 1
    finally:
        if worker is not None:
            worker.stop()
        supervisor.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
