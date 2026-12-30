import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base
from talipot.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from talipot.models.document import Document
    from talipot.models.tenant import Tenant


class Collection(TimestampMixin, Base):
    __tablename__ = "collections"
    __table_args__ = (
        CheckConstraint(
            "length(btrim(name)) BETWEEN 1 AND 120", name="ck_collections_name"
        ),
        CheckConstraint(
            "chunk_size BETWEEN 128 AND 2048", name="ck_collections_chunk_size"
        ),
        CheckConstraint(
            "chunk_overlap BETWEEN 0 AND 512", name="ck_collections_chunk_overlap"
        ),
        CheckConstraint(
            "chunk_overlap < chunk_size", name="ck_collections_overlap_less_than_size"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_collections_tenant_id_id"),
        Index(
            "uq_collections_tenant_name_normalized",
            "tenant_id",
            text("lower(name)"),
            unique=True,
        ),
        Index("ix_collections_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    chunk_size: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("512")
    )
    chunk_overlap: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("64")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=func.now(),
        nullable=False,
    )

    tenant: Mapped[Tenant] = relationship(back_populates="collections")
    documents: Mapped[list[Document]] = relationship(back_populates="collection")
