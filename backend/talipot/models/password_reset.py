import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base

if TYPE_CHECKING:
    from talipot.models.invitation import Invitation
    from talipot.models.tenant import Tenant
    from talipot.models.user import User


class PasswordReset(Base):
    __tablename__ = "password_resets"
    __table_args__ = (
        CheckConstraint(
            "issuance_path IN ('members', 'pending_invitation', 'cli')",
            name="ck_password_resets_issuance_path",
        ),
        CheckConstraint(
            "target_role IS NULL OR target_role IN "
            "('owner', 'admin', 'editor', 'viewer')",
            name="ck_password_resets_target_role",
        ),
        CheckConstraint(
            "issuer_role IS NULL OR issuer_role IN "
            "('owner', 'admin', 'editor', 'viewer')",
            name="ck_password_resets_issuer_role",
        ),
        CheckConstraint(
            "(issuance_path = 'cli' AND issuer_user_id IS NULL) OR "
            "(issuance_path IN ('members', 'pending_invitation') AND "
            "issuer_user_id IS NOT NULL AND tenant_id IS NOT NULL)",
            name="ck_password_resets_provenance",
        ),
        CheckConstraint(
            "(issuance_path = 'pending_invitation' AND "
            "source_invitation_id IS NOT NULL) OR "
            "(issuance_path IN ('members', 'cli') AND source_invitation_id IS NULL)",
            name="ck_password_resets_invitation_provenance",
        ),
        Index(
            "uq_password_resets_open_user",
            "user_id",
            unique=True,
            postgresql_where=text(
                "consumed_at IS NULL AND revoked_at IS NULL AND superseded_at IS NULL"
            ),
        ),
        Index("ix_password_resets_tenant_issuer", "tenant_id", "issuer_user_id"),
        Index("ix_password_resets_source_invitation", "source_invitation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE")
    )
    issuer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    source_invitation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invitations.id", ondelete="CASCADE")
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    issuance_path: Mapped[str] = mapped_column(String(32), nullable=False)
    issuer_role: Mapped[str | None] = mapped_column(String(16))
    target_role: Mapped[str | None] = mapped_column(String(16))
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(
        foreign_keys=[user_id], back_populates="password_resets"
    )
    tenant: Mapped[Tenant | None] = relationship(back_populates="password_resets")
    issuer: Mapped[User | None] = relationship(
        foreign_keys=[issuer_user_id], back_populates="issued_password_resets"
    )
    source_invitation: Mapped[Invitation | None] = relationship(
        back_populates="password_resets"
    )
