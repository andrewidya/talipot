"""enforce document and collection tenant pairing

Revision ID: 5f9c2e7a1b4d
Revises: a4f8c1d2e9b0
Create Date: 2026-12-18 00:30:00

"""

from collections.abc import Sequence

import pgvector.sqlalchemy  # noqa: F401
import sqlalchemy as sa

from alembic import op

revision: str = "5f9c2e7a1b4d"
down_revision: str | Sequence[str] | None = "a4f8c1d2e9b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_collections_tenant_id_id", "collections", ["tenant_id", "id"]
    )
    op.drop_constraint("documents_collection_id_fkey", "documents", type_="foreignkey")
    op.create_foreign_key(
        "fk_documents_collection_tenant",
        "documents",
        "collections",
        ["tenant_id", "collection_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_documents_collection_tenant", "documents", type_="foreignkey"
    )
    op.create_foreign_key(
        "documents_collection_id_fkey",
        "documents",
        "collections",
        ["collection_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        "uq_collections_tenant_id_id", "collections", type_="unique"
    )
