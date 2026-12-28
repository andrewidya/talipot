from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, case, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from talipot.core.config import Settings, get_settings
from talipot.core.rbac import Principal
from talipot.models.api_key import ApiKey
from talipot.models.audit_event import AuditEvent
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.document_cleanup_outbox import DocumentCleanupOutbox
from talipot.models.ingestion_job import IngestionJob
from talipot.models.membership import Membership
from talipot.models.worker_heartbeat import WorkerHeartbeat

logger = logging.getLogger("talipot.observability")

WINDOWS = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


def resolve_window(window: str | None) -> tuple[str, timedelta]:
    selected = window or "24h"
    if selected not in WINDOWS:
        raise ValueError("Unsupported observability window")
    return selected, WINDOWS[selected]


def build_summary(
    db: Session,
    *,
    principal: Principal,
    window: str = "24h",
    settings: Settings | None = None,
) -> dict[str, Any]:
    selected_window, duration = resolve_window(window)
    now = datetime.now(UTC)
    is_manager = principal.role in {"owner", "admin"}

    if is_manager:
        snapshot = _safe_section(
            lambda: _manager_snapshot(db, principal),
            "snapshot_unavailable",
        )
        ingestion = _safe_section(
            lambda: _manager_ingestion(db, principal, now),
            "ingestion_unavailable",
        )
        activity = _safe_section(
            lambda: _activity(db, principal, now - duration),
            "activity_unavailable",
        )
        workers = _safe_section(
            lambda: _workers(db, settings or get_settings(), now),
            "workers_unavailable",
        )
    else:
        snapshot = _safe_section(
            lambda: _visible_snapshot(db, principal),
            "snapshot_unavailable",
        )
        ingestion = _safe_section(
            lambda: _visible_ingestion(db, principal),
            "ingestion_unavailable",
        )
        activity = {"available": False, "error_code": "role_restricted"}
        workers = {"available": False, "error_code": "role_restricted"}

    return {
        "generated_at": now,
        "role": principal.role,
        "window": selected_window,
        "snapshot": snapshot,
        "ingestion": ingestion,
        "activity": activity,
        "workers": workers,
    }


def _safe_section(loader, error_code: str) -> dict[str, Any]:
    try:
        return {"available": True, **loader()}
    except Exception:
        logger.warning("observability section unavailable code=%s", error_code)
        return {"available": False, "error_code": error_code}


def _manager_snapshot(db: Session, principal: Principal) -> dict[str, Any]:
    tenant_id = principal.tenant_id
    status_counts = dict(
        db.execute(
            select(Document.status, func.count())
            .where(Document.tenant_id == tenant_id)
            .group_by(Document.status)
        ).all()
    )
    return {
        "members_count": db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.tenant_id == tenant_id)
        ),
        "collections_count": db.scalar(
            select(func.count())
            .select_from(Collection)
            .where(Collection.tenant_id == tenant_id)
        ),
        "documents_count": db.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.tenant_id == tenant_id)
        ),
        "documents_by_status": {
            status: int(status_counts.get(status, 0))
            for status in ("queued", "processing", "ready", "failed")
        },
        "chunks_count": db.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.tenant_id == tenant_id)
        ),
        "active_api_keys_count": db.scalar(
            select(func.count())
            .select_from(ApiKey)
            .where(
                ApiKey.tenant_id == tenant_id,
                ApiKey.revoked_at.is_(None),
                or_(ApiKey.expires_at.is_(None), ApiKey.expires_at > datetime.now(UTC)),
            )
        ),
    }


def _visible_document_query(db: Session, principal: Principal):
    return select(Document).where(
        Document.tenant_id == principal.tenant_id,
        Document.allowed_roles.overlap(list(principal.acl_roles)),
    )


def _visible_snapshot(db: Session, principal: Principal) -> dict[str, Any]:
    visible_documents = _visible_document_query(db, principal).subquery()
    status_counts = dict(
        db.execute(
            select(visible_documents.c.status, func.count())
            .select_from(visible_documents)
            .group_by(visible_documents.c.status)
        ).all()
    )
    visible_collection_count = db.scalar(
        select(func.count())
        .select_from(Collection)
        .where(
            Collection.tenant_id == principal.tenant_id,
            exists(
                select(Document.id).where(
                    Document.tenant_id == principal.tenant_id,
                    Document.collection_id == Collection.id,
                    Document.allowed_roles.overlap(list(principal.acl_roles)),
                )
            ),
        )
    )
    documents_count = sum(int(status_counts.get(status, 0)) for status in status_counts)
    return {
        "collections_count": visible_collection_count,
        "documents_count": documents_count,
        "documents_by_status": {
            status: int(status_counts.get(status, 0))
            for status in ("queued", "processing", "ready", "failed")
        },
    }


def _manager_ingestion(
    db: Session, principal: Principal, now: datetime
) -> dict[str, Any]:
    tenant_id = principal.tenant_id
    counts = dict(
        db.execute(
            select(IngestionJob.status, func.count())
            .where(IngestionJob.tenant_id == tenant_id)
            .group_by(IngestionJob.status)
        ).all()
    )
    oldest = db.scalar(
        select(func.min(IngestionJob.run_after)).where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.status == "queued",
        )
    )
    retrying = db.scalar(
        select(func.count())
        .select_from(IngestionJob)
        .where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.status == "queued",
            IngestionJob.attempts > 0,
            IngestionJob.run_after > now,
        )
    )
    cleanup_pending = db.scalar(
        select(func.count())
        .select_from(DocumentCleanupOutbox)
        .where(
            DocumentCleanupOutbox.tenant_id == tenant_id,
            DocumentCleanupOutbox.status == "pending",
        )
    )
    cleanup_failed = db.scalar(
        select(func.count())
        .select_from(DocumentCleanupOutbox)
        .where(
            DocumentCleanupOutbox.tenant_id == tenant_id,
            DocumentCleanupOutbox.status == "pending",
            DocumentCleanupOutbox.failure_code.is_not(None),
        )
    )
    oldest_cleanup = db.scalar(
        select(func.min(DocumentCleanupOutbox.created_at)).where(
            DocumentCleanupOutbox.tenant_id == tenant_id,
            DocumentCleanupOutbox.status == "pending",
        )
    )
    return {
        "queued_count": int(counts.get("queued", 0)),
        "processing_count": int(counts.get("processing", 0)),
        "ready_count": int(counts.get("ready", 0)),
        "failed_count": int(counts.get("failed", 0)),
        "retrying_count": int(retrying or 0),
        "oldest_queued_at": oldest,
        "oldest_queued_age_seconds": max(0.0, (now - oldest).total_seconds())
        if oldest
        else None,
        "cleanup_pending_count": int(cleanup_pending or 0),
        "cleanup_failed_count": int(cleanup_failed or 0),
        "oldest_cleanup_at": oldest_cleanup,
    }


def _visible_ingestion(db: Session, principal: Principal) -> dict[str, Any]:
    snapshot = _visible_snapshot(db, principal)
    counts = snapshot["documents_by_status"]
    return {
        "queued_count": counts["queued"],
        "processing_count": counts["processing"],
        "ready_count": counts["ready"],
        "failed_count": counts["failed"],
    }


def _activity(db: Session, principal: Principal, start: datetime) -> dict[str, Any]:
    events = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == principal.tenant_id,
            AuditEvent.created_at >= start,
            AuditEvent.action.in_(("search.completed", "search.failed")),
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(10_000)
    ).all()
    latencies: list[float] = []
    success_count = 0
    failure_count = 0
    for event in events:
        if event.action == "search.completed":
            success_count += 1
        else:
            failure_count += 1
        event_metadata = event.event_metadata or {}
        latency = event_metadata.get("latency_ms")
        if (
            isinstance(latency, (int, float))
            and not isinstance(latency, bool)
            and 0 <= latency <= 600_000
        ):
            latencies.append(float(latency))
    mcp_count = db.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.tenant_id == principal.tenant_id,
            AuditEvent.created_at >= start,
            AuditEvent.action.like("mcp.search%"),
        )
    )
    return {
        "search_count": success_count,
        "search_failure_count": failure_count,
        "mcp_search_count": int(mcp_count or 0),
        "average_latency_ms": sum(latencies) / len(latencies) if latencies else None,
    }


def _workers(db: Session, settings: Settings, now: datetime) -> dict[str, Any]:
    stale_before = now - timedelta(seconds=settings.worker_liveness_timeout_seconds)
    restart_window_start = now - timedelta(
        seconds=settings.worker_supervisor_restart_backoff_seconds
        + settings.worker_poll_interval_seconds
    )
    rows = db.scalars(
        select(WorkerHeartbeat)
        .where(
            or_(
                WorkerHeartbeat.last_heartbeat_at >= stale_before,
                WorkerHeartbeat.status != "stopped",
                and_(
                    WorkerHeartbeat.stopped_at == WorkerHeartbeat.last_failure_at,
                    WorkerHeartbeat.last_failure_at >= restart_window_start,
                ),
            )
        )
        .order_by(WorkerHeartbeat.last_heartbeat_at.desc())
        .limit(100)
    ).all()
    return {
        "workers": [
            {
                "worker_id": row.worker_id,
                "role": row.role,
                "status": row.status,
                "started_at": row.started_at,
                "last_heartbeat_at": row.last_heartbeat_at,
                "stopped_at": row.stopped_at,
                "capacity": row.capacity,
                "restart_count": row.restart_count,
                "last_failure_code": row.last_failure_code,
                "last_failure_at": row.last_failure_at,
                "stale": row.status != "stopped"
                and row.last_heartbeat_at < stale_before,
            }
            for row in rows
        ]
    }


def register_worker(
    db: Session,
    *,
    worker_id: uuid.UUID,
    capacity: int,
    role: str = "ingestion",
) -> WorkerHeartbeat:
    now = datetime.now(UTC)
    lifecycle = {
        "capacity": capacity,
        "role": role,
        "status": "starting",
        "started_at": now,
        "stopped_at": None,
        "last_heartbeat_at": now,
    }
    statement = (
        insert(WorkerHeartbeat)
        .values(worker_id=worker_id, **lifecycle)
        .on_conflict_do_update(
            index_elements=[WorkerHeartbeat.worker_id], set_=lifecycle
        )
        .returning(WorkerHeartbeat)
        .execution_options(populate_existing=True)
    )
    heartbeat = db.execute(statement).scalar_one()
    db.commit()
    return heartbeat


def mark_worker_ready(db: Session, *, worker_id: uuid.UUID) -> bool:
    updated = db.execute(
        update(WorkerHeartbeat)
        .where(WorkerHeartbeat.worker_id == worker_id)
        .values(status="ready", last_heartbeat_at=datetime.now(UTC))
    )
    db.commit()
    return updated.rowcount == 1


def refresh_worker(db: Session, *, worker_id: uuid.UUID) -> bool:
    updated = db.execute(
        update(WorkerHeartbeat)
        .where(
            WorkerHeartbeat.worker_id == worker_id, WorkerHeartbeat.status == "ready"
        )
        .values(last_heartbeat_at=datetime.now(UTC))
    )
    db.commit()
    return updated.rowcount == 1


def stop_worker(db: Session, *, worker_id: uuid.UUID) -> bool:
    now = datetime.now(UTC)
    updated = db.execute(
        update(WorkerHeartbeat)
        .where(WorkerHeartbeat.worker_id == worker_id)
        .values(status="stopped", stopped_at=now, last_heartbeat_at=now)
    )
    db.commit()
    return updated.rowcount == 1


def record_worker_failure(
    db: Session,
    *,
    worker_id: uuid.UUID,
    failure_code: str,
    role: str = "ingestion",
    capacity: int = 1,
    occurred_at: datetime | None = None,
) -> bool:
    failed_at = occurred_at or datetime.now(UTC)
    code = failure_code[:64]
    # An asynchronous failure report can arrive after a replacement is ready.
    can_mark_stopped = WorkerHeartbeat.last_heartbeat_at <= failed_at
    is_latest_failure = or_(
        WorkerHeartbeat.last_failure_at.is_(None),
        WorkerHeartbeat.last_failure_at <= failed_at,
    )
    statement = (
        insert(WorkerHeartbeat)
        .values(
            worker_id=worker_id,
            role=role,
            capacity=capacity,
            status="stopped",
            started_at=failed_at,
            last_heartbeat_at=failed_at,
            stopped_at=failed_at,
            restart_count=1,
            last_failure_code=code,
            last_failure_at=failed_at,
        )
        .on_conflict_do_update(
            index_elements=[WorkerHeartbeat.worker_id],
            set_={
                "status": case(
                    (can_mark_stopped, "stopped"), else_=WorkerHeartbeat.status
                ),
                "stopped_at": case(
                    (can_mark_stopped, failed_at), else_=WorkerHeartbeat.stopped_at
                ),
                "last_heartbeat_at": func.greatest(
                    WorkerHeartbeat.last_heartbeat_at, failed_at
                ),
                "restart_count": func.least(
                    WorkerHeartbeat.restart_count + 1, 1_000_000
                ),
                "last_failure_code": case(
                    (is_latest_failure, code), else_=WorkerHeartbeat.last_failure_code
                ),
                "last_failure_at": func.greatest(
                    WorkerHeartbeat.last_failure_at, failed_at
                ),
            },
        )
    )
    db.execute(statement)
    db.commit()
    return True


def record_worker_processing_failure(
    db: Session,
    *,
    worker_id: uuid.UUID,
    failure_code: str,
) -> bool:
    now = datetime.now(UTC)
    updated = db.execute(
        update(WorkerHeartbeat)
        .where(
            WorkerHeartbeat.worker_id == worker_id,
            WorkerHeartbeat.status == "ready",
        )
        .values(
            last_failure_code=failure_code[:64],
            last_failure_at=now,
            last_heartbeat_at=now,
        )
    )
    db.commit()
    return updated.rowcount == 1


def cleanup_workers(db: Session, *, now: datetime | None = None) -> int:
    current_time = now or datetime.now(UTC)
    cutoff = current_time - timedelta(days=7)
    stale_before = current_time - timedelta(
        seconds=get_settings().worker_liveness_timeout_seconds
    )
    deleted = (
        db.query(WorkerHeartbeat)
        .filter(
            WorkerHeartbeat.last_heartbeat_at < cutoff,
            or_(
                WorkerHeartbeat.status == "stopped",
                WorkerHeartbeat.last_heartbeat_at < stale_before,
            ),
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return deleted
