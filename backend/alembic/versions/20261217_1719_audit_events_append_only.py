"""enforce append-only audit events

Revision ID: 7c2e6a9f4b11
Revises: fe0291fa1842
Create Date: 2026-12-17 17:19:00

"""

from typing import Sequence, Union

import pgvector.sqlalchemy  # noqa: F401
import sqlalchemy as sa
from alembic import op

revision: str = "7c2e6a9f4b11"
down_revision: Union[str, Sequence[str], None] = "fe0291fa1842"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION prevent_audit_event_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'audit_events are append-only';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER audit_events_append_only
            BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW
            EXECUTE FUNCTION prevent_audit_event_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events")
    )
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_audit_event_mutation()"))
