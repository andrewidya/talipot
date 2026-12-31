import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base
from talipot.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from talipot.models.acl_label import AclLabel
    from talipot.models.api_key import ApiKey
    from talipot.models.audit_event import AuditEvent
    from talipot.models.chunk import Chunk
    from talipot.models.collection import Collection
    from talipot.models.document import Document
    from talipot.models.invitation import Invitation
    from talipot.models.membership import Membership
    from talipot.models.password_reset import PasswordReset
    from talipot.models.session import SessionRecord


class Tenant(TimestampMixin, Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)

    memberships: Mapped[list[Membership]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[SessionRecord]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    invitations: Mapped[list[Invitation]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    acl_labels: Mapped[list[AclLabel]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    api_keys: Mapped[list[ApiKey]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    audit_events: Mapped[list[AuditEvent]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    password_resets: Mapped[list[PasswordReset]] = relationship(
        back_populates="tenant", passive_deletes="all"
    )
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="document,chunks",
    )
    collections: Mapped[list[Collection]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    documents: Mapped[list[Document]] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="collection,documents",
    )
