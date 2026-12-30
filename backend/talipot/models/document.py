import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base
from talipot.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from talipot.models.chunk import Chunk
    from talipot.models.collection import Collection
    from talipot.models.ingestion_job import IngestionJob
    from talipot.models.tenant import Tenant


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed')",
            name="ck_documents_status",
        ),
        CheckConstraint(
            "cardinality(allowed_roles) > 0", name="ck_documents_allowed_roles"
        ),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 26214400", name="ck_documents_size_bytes"
        ),
        CheckConstraint(
            "embedding_dimension IS NULL OR embedding_dimension = 384",
            name="ck_documents_embedding_dimension",
        ),
        CheckConstraint(
            "embedding_prefix IS NULL OR embedding_prefix = 'passage: '",
            name="ck_documents_embedding_prefix",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "collection_id"],
            ["collections.tenant_id", "collections.id"],
            ondelete="RESTRICT",
            name="fk_documents_collection_tenant",
        ),
        UniqueConstraint(
            "tenant_id",
            "collection_id",
            "content_hash",
            name="uq_documents_tenant_collection_hash",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_documents_tenant_id_id"),
        UniqueConstraint("storage_key", name="uq_documents_storage_key"),
        Index(
            "ix_documents_tenant_collection_created",
            "tenant_id",
            "collection_id",
            "created_at",
        ),
        Index(
            "ix_documents_tenant_status_created", "tenant_id", "status", "created_at"
        ),
        Index(
            "ix_documents_allowed_roles_gin", "allowed_roles", postgresql_using="gin"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    collection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'")
    )
    allowed_roles: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    document_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parser_version: Mapped[str | None] = mapped_column(String(64))
    chunker_version: Mapped[str | None] = mapped_column(String(64))
    embedding_model: Mapped[str | None] = mapped_column(String(128))
    embedding_revision: Mapped[str | None] = mapped_column(String(128))
    embedding_dimension: Mapped[int | None] = mapped_column(Integer)
    embedding_prefix: Mapped[str | None] = mapped_column(String(32))

    tenant: Mapped[Tenant] = relationship(
        back_populates="documents", overlaps="documents"
    )
    collection: Mapped[Collection] = relationship(
        back_populates="documents", overlaps="tenant"
    )
    ingestion_job: Mapped[IngestionJob] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        overlaps="tenant",
    )
