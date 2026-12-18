"""enforce ingestion job and document tenant pairing

Revision ID: 8b3d6f1c2a7e
Revises: 5f9c2e7a1b4d
Create Date: 2026-12-18 01:10:00

"""

from collections.abc import Sequence

import pgvector.sqlalchemy  # noqa: F401

from alembic import op

revision: str = "8b3d6f1c2a7e"
down_revision: str | Sequence[str] | None = "5f9c2e7a1b4d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_documents_tenant_id_id", "documents", ["tenant_id", "id"]
    )
    op.drop_constraint(
        "ingestion_jobs_document_id_fkey", "ingestion_jobs", type_="foreignkey"
    )
    op.create_foreign_key(
        "fk_ingestion_jobs_document_tenant",
        "ingestion_jobs",
        "documents",
        ["tenant_id", "document_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_ingestion_jobs_document_tenant", "ingestion_jobs", type_="foreignkey"
    )
    op.create_foreign_key(
        "ingestion_jobs_document_id_fkey",
        "ingestion_jobs",
        "documents",
        ["document_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("uq_documents_tenant_id_id", "documents", type_="unique")
