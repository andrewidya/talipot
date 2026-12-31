import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base
from talipot.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from talipot.models.membership import Membership
    from talipot.models.password_reset import PasswordReset
    from talipot.models.session import SessionRecord


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    memberships: Mapped[list[Membership]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[SessionRecord]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    password_resets: Mapped[list[PasswordReset]] = relationship(
        foreign_keys="PasswordReset.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    issued_password_resets: Mapped[list[PasswordReset]] = relationship(
        foreign_keys="PasswordReset.issuer_user_id",
        back_populates="issuer",
        passive_deletes="all",
    )
