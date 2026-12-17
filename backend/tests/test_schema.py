import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.base import Base
from app.models import (
    AclLabel,
    AuditEvent,
    Invitation,
    Membership,
    SessionRecord,
    Tenant,
    User,
)


def test_phase_one_tables_and_constraints_are_declared() -> None:
    assert set(Base.metadata.tables) == {
        "tenants",
        "users",
        "memberships",
        "sessions",
        "invitations",
        "acl_labels",
        "audit_events",
    }

    membership_constraints = {
        constraint.name for constraint in Membership.__table__.constraints
    }
    assert "uq_memberships_tenant_user" in membership_constraints
    assert "ck_memberships_role" in membership_constraints
    assert "ck_memberships_acl_roles" in membership_constraints

    invitation_constraints = {
        constraint.name for constraint in Invitation.__table__.constraints
    }
    assert "ck_invitations_email_lower" in invitation_constraints
    assert "ck_invitations_role" in invitation_constraints

    label_constraints = {
        constraint.name for constraint in AclLabel.__table__.constraints
    }
    assert "ck_acl_labels_name_format" in label_constraints

    for table in (Tenant, User, SessionRecord, AuditEvent):
        assert all(column.name != "embedding" for column in table.__table__.columns)
    assert AuditEvent.__table__.c.tenant_id.nullable


def test_phase_one_database_extension_and_vector_scope(test_engine) -> None:
    with test_engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
            == "vector"
        )
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND udt_name = 'vector'
                """
                )
            )
            == 0
        )
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND indexdef ILIKE '%USING hnsw%'
                """
                )
            )
            == 0
        )


def test_audit_events_are_append_only_in_database(test_engine) -> None:
    with test_engine.begin() as connection:
        tenant_id = connection.scalar(
            text(
                """
                INSERT INTO tenants (name, slug)
                VALUES ('Schema Test', 'schema-test')
                RETURNING id
                """
            )
        )
        event_id = connection.scalar(
            text(
                """
                INSERT INTO audit_events
                    (tenant_id, actor_type, actor_id, action, result, request_id)
                VALUES (
                    :tenant_id, 'system', 'schema-test', 'schema.test', 'ok',
                    'schema-test'
                )
                RETURNING id
                """
            ),
            {"tenant_id": tenant_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("UPDATE audit_events SET result = 'changed' WHERE id = :event_id"),
            {"event_id": event_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM audit_events WHERE id = :event_id"),
            {"event_id": event_id},
        )

    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE tenants CASCADE"))
