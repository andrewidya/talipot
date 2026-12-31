"""add password recovery and member removal evidence

Revision ID: b7c4d2e8f1a9
Revises: f4a7b8c9d0e1
Create Date: 2026-12-31 09:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7c4d2e8f1a9"
down_revision: str | Sequence[str] | None = "f4a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "member_removals",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column(
            "removed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'editor', 'viewer')",
            name="ck_member_removals_role",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tenant_id", "user_id"),
    )

    op.create_table(
        "password_resets",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=True),
        sa.Column("issuer_user_id", sa.UUID(), nullable=True),
        sa.Column("source_invitation_id", sa.UUID(), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("issuance_path", sa.String(length=32), nullable=False),
        sa.Column("issuer_role", sa.String(length=16), nullable=True),
        sa.Column("target_role", sa.String(length=16), nullable=True),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "issuance_path IN ('members', 'pending_invitation', 'cli')",
            name="ck_password_resets_issuance_path",
        ),
        sa.CheckConstraint(
            "target_role IS NULL OR target_role IN "
            "('owner', 'admin', 'editor', 'viewer')",
            name="ck_password_resets_target_role",
        ),
        sa.CheckConstraint(
            "issuer_role IS NULL OR issuer_role IN "
            "('owner', 'admin', 'editor', 'viewer')",
            name="ck_password_resets_issuer_role",
        ),
        sa.CheckConstraint(
            "(issuance_path = 'cli' AND issuer_user_id IS NULL) OR "
            "(issuance_path IN ('members', 'pending_invitation') AND "
            "issuer_user_id IS NOT NULL AND tenant_id IS NOT NULL)",
            name="ck_password_resets_provenance",
        ),
        sa.CheckConstraint(
            "(issuance_path = 'pending_invitation' AND "
            "source_invitation_id IS NOT NULL) OR "
            "(issuance_path IN ('members', 'cli') AND source_invitation_id IS NULL)",
            name="ck_password_resets_invitation_provenance",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["issuer_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_invitation_id"], ["invitations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "uq_password_resets_open_user",
        "password_resets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text(
            "consumed_at IS NULL AND revoked_at IS NULL AND superseded_at IS NULL"
        ),
    )
    op.create_index(
        "ix_password_resets_tenant_issuer",
        "password_resets",
        ["tenant_id", "issuer_user_id"],
    )
    op.create_index(
        "ix_password_resets_source_invitation",
        "password_resets",
        ["source_invitation_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_password_resets_source_invitation", table_name="password_resets")
    op.drop_index("ix_password_resets_tenant_issuer", table_name="password_resets")
    op.drop_index("uq_password_resets_open_user", table_name="password_resets")
    op.drop_table("password_resets")
    op.drop_table("member_removals")
