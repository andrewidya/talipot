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
