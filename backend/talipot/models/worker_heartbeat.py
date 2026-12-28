import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from talipot.db.base import Base


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    __table_args__ = (
        CheckConstraint(
            "status IN ('starting', 'ready', 'stopping', 'stopped')",
            name="ck_worker_heartbeats_status",
        ),
        CheckConstraint(
            "capacity > 0 AND capacity <= 128",
            name="ck_worker_heartbeats_capacity",
        ),
        CheckConstraint(
            "role IN ('ingestion', 'document_cleanup')",
            name="ck_worker_heartbeats_role",
        ),
        CheckConstraint(
            "restart_count >= 0 AND restart_count <= 1000000",
            name="ck_worker_heartbeats_restart_count",
        ),
        UniqueConstraint("worker_id", name="uq_worker_heartbeats_worker_id"),
        Index("ix_worker_heartbeats_status", "status"),
        Index("ix_worker_heartbeats_last_heartbeat_at", "last_heartbeat_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    last_heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    capacity: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'starting'")
    )
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'ingestion'")
    )
    restart_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    last_failure_code: Mapped[str | None] = mapped_column(String(64))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
