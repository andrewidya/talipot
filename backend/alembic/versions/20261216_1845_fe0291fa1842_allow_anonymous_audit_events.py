"""allow anonymous audit events

Revision ID: fe0291fa1842
Revises: 2b829e9c0984
Create Date: 2026-12-16 18:45:07.195992

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


# revision identifiers, used by Alembic.
revision: str = 'fe0291fa1842'
down_revision: Union[str, Sequence[str], None] = '2b829e9c0984'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "audit_events",
        "tenant_id",
        existing_type=sa.UUID(),
        nullable=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    # The baseline migration already allows anonymous audit events. Keep the
    # downgrade data-safe instead of making existing anonymous rows invalid.
    pass
