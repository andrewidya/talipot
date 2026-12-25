from __future__ import annotations

import argparse
import logging
import signal
import threading
import uuid
from collections.abc import Callable

from talipot.core.config import Settings, get_settings
from talipot.core.ml_models import EmbeddingRuntime, load_embedding_runtime
from talipot.db.session import SessionLocal
from talipot.services.audit import record_event
from talipot.services.embeddings import EmbeddingService
from talipot.services.ingestion import (
    JobLease,
    claim_next_job,
    process_claimed_job,
    renew_job_lease,
)
from talipot.services.observability import (
    cleanup_workers,
    mark_worker_ready,
    refresh_worker,
    register_worker,
    stop_worker,
)
from talipot.services.storage import LocalFileStorage

logger = logging.getLogger("talipot.worker")


def _lease_heartbeat(
    *,
    session_factory: Callable,
    lease: JobLease,
    lease_seconds: int,
    stop_event: threading.Event,
    lease_lost: threading.Event,
) -> None:
    """Renew a claimed job from a session that is isolated from processing."""
    heartbeat_db = session_factory()
    interval = max(1.0, lease_seconds / 3)
    try:
        while not stop_event.wait(interval):
            try:
                renewed = renew_job_lease(
                    heartbeat_db,
                    job_id=lease.job_id,
                    lease_token=lease.lease_token,
                    lease_seconds=lease_seconds,
                )
            except Exception:
                heartbeat_db.rollback()
                logger.error("ingestion lease renewal failed")
                continue
            if not renewed:
                lease_lost.set()
                return
    finally:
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
        self.worker_id: uuid.UUID | None = None
        self._heartbeat_thread: threading.Thread | None = None
        self._job_slots = threading.BoundedSemaphore(self.settings.worker_concurrency)

    def start(self) -> None:
        runtime = self.runtime_loader()
        self.embedding_service = EmbeddingService(
            runtime,
            batch_size=self.settings.embedding_batch_size,
            max_tokens=self.settings.embedding_max_tokens,
        )
        self.worker_id = uuid.uuid4()
        try:
            db = self.session_factory()
            try:
                cleanup_workers(db)
                register_worker(
                    db,
                    worker_id=self.worker_id,
                    capacity=self.settings.worker_concurrency,
                )
                mark_worker_ready(db, worker_id=self.worker_id)
            finally:
                db.close()
        except Exception:
            logger.warning("worker heartbeat registration failed")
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
            if outcome.status != "stale":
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
            if outcome.status == "stale":
                logger.info("ingestion lease was fenced job_id=%s", lease.job_id)
            return True
        except Exception:
            if db is not None:
                db.rollback()
            logger.error("worker job execution failed")
            return False
        finally:
            if db is not None:
                db.close()
            self._job_slots.release()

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


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Talipot RAG ingestion worker."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="claim and process at most one job, then exit",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    worker = IngestionWorker()
    stop_event = threading.Event()

    def request_stop(_signum, _frame) -> None:
        stop_event.set()
        worker.stop()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        logger.info("ingestion worker starting")
        worker.start()
        logger.info("ingestion worker ready")
        if args.once:
            worker.run_once()
        else:
            worker.run_forever()
    except Exception:
        logger.error("worker startup failed")
        return 1
    finally:
        worker.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
