"""add worker runtime cleanup outbox and role metadata

Revision ID: f4a7b8c9d0e1
Revises: e9f0a1b2c3d4
Create Date: 2026-12-28 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f4a7b8c9d0e1"
down_revision: str | Sequence[str] | None = "e9f0a1b2c3d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "worker_heartbeats",
        sa.Column(
            "role",
            sa.String(length=32),
            server_default=sa.text("'ingestion'"),
            nullable=False,
        ),
    )
    op.add_column(
        "worker_heartbeats",
        sa.Column(
            "restart_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "worker_heartbeats",
        sa.Column("last_failure_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "worker_heartbeats",
        sa.Column(
            "last_failure_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_worker_heartbeats_role",
        "worker_heartbeats",
        "role IN ('ingestion', 'document_cleanup')",
    )
    op.create_check_constraint(
        "ck_worker_heartbeats_restart_count",
        "worker_heartbeats",
        "restart_count >= 0 AND restart_count <= 1000000",
    )

    op.create_table(
        "document_cleanup_outbox",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "run_after",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("lease_token", sa.UUID(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_message", sa.String(length=256), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed')",
            name="ck_document_cleanup_outbox_status",
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND attempts <= 1000000",
            name="ck_document_cleanup_outbox_attempts",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "document_id",
            name="uq_document_cleanup_outbox_tenant_document",
        ),
    )
    op.create_index(
        "ix_document_cleanup_outbox_tenant_status_run_after",
        "document_cleanup_outbox",
        ["tenant_id", "status", "run_after"],
    )
    op.create_index(
        "ix_document_cleanup_outbox_status_lease_expires",
        "document_cleanup_outbox",
        ["status", "lease_expires_at"],
    )
    op.create_index(
        "ix_document_cleanup_outbox_tenant_status_created",
        "document_cleanup_outbox",
        ["tenant_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_cleanup_outbox_tenant_status_created",
        table_name="document_cleanup_outbox",
    )
    op.drop_index(
        "ix_document_cleanup_outbox_status_lease_expires",
        table_name="document_cleanup_outbox",
    )
    op.drop_index(
        "ix_document_cleanup_outbox_tenant_status_run_after",
        table_name="document_cleanup_outbox",
    )
    op.drop_table("document_cleanup_outbox")

    op.drop_constraint(
        "ck_worker_heartbeats_restart_count",
        "worker_heartbeats",
        type_="check",
    )
    op.drop_constraint(
        "ck_worker_heartbeats_role",
        "worker_heartbeats",
        type_="check",
    )
    op.drop_column("worker_heartbeats", "last_failure_at")
    op.drop_column("worker_heartbeats", "last_failure_code")
    op.drop_column("worker_heartbeats", "restart_count")
    op.drop_column("worker_heartbeats", "role")
