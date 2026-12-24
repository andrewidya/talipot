import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base
from talipot.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from talipot.models.tenant import Tenant


class ApiKey(TimestampMixin, Base):
    __tablename__ = "api_keys"
    __table_args__ = (
        CheckConstraint(
            "length(btrim(name)) BETWEEN 1 AND 120", name="ck_api_keys_name"
        ),
        CheckConstraint("prefix ~ '^[A-Za-z0-9]{8,12}$'", name="ck_api_keys_prefix"),
        CheckConstraint(
            "scopes::text[] <@ ARRAY['read', 'ingest']::text[] "
            "AND cardinality(scopes) BETWEEN 1 AND 2",
            name="ck_api_keys_scopes",
        ),
        CheckConstraint("cardinality(acl_roles) > 0", name="ck_api_keys_acl_roles"),
        UniqueConstraint("prefix", name="uq_api_keys_prefix"),
        Index("ix_api_keys_tenant_created", "tenant_id", "created_at"),
        Index("ix_api_keys_tenant_active", "tenant_id", "revoked_at", "expires_at"),
        Index("ix_api_keys_prefix", "prefix", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    acl_roles: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    tenant: Mapped[Tenant] = relationship(back_populates="api_keys")
