import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.models.audit_event import AuditEvent
from app.services.bootstrap import bootstrap_workspace


def test_bootstrap_creates_owner_labels_and_audit(db_session) -> None:
    result = bootstrap_workspace(
        db_session,
        name="Acme Knowledge",
        slug="acme-knowledge",
        email="owner@example.com",
        display_name="Owner",
        password="a long secure password",
        labels=["finance"],
    )
    db_session.commit()
    assert result.membership.role == "owner"
    assert result.membership.acl_roles == ["finance", "public"]
    assert (
        db_session.scalar(
            select(AuditEvent).where(AuditEvent.tenant_id == result.tenant.id)
        )
        is not None
    )

    with pytest.raises(AppError) as error:
        bootstrap_workspace(
            db_session,
            name="Second",
            slug="second",
            email="second@example.com",
            display_name="Second",
            password="a long secure password",
        )
    assert error.value.status_code == 409
