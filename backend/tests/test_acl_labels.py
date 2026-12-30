import pytest

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.acl_labels import create_label, list_labels


def test_acl_labels_are_normalized_and_role_protected(db_session) -> None:
    tenant = Tenant(name="Acme", slug="acme")
    owner = User(
        email="owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    viewer = User(
        email="viewer@example.com",
        display_name="Viewer",
        password_hash=hash_password("viewer password"),
    )
    db_session.add_all([tenant, owner, viewer])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant.id,
                user_id=owner.id,
                role="owner",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant.id,
                user_id=viewer.id,
                role="viewer",
                acl_roles=["public"],
            ),
        ]
    )
    db_session.commit()
    owner_principal = Principal(owner.id, tenant.id, "owner", ("public",))
    viewer_principal = Principal(viewer.id, tenant.id, "viewer", ("public",))

    label = create_label(db_session, principal=owner_principal, name=" Finance ")
    db_session.commit()
    assert label.name == "finance"
    assert [
        item.name for item in list_labels(db_session, principal=viewer_principal)
    ] == ["finance"]

    with pytest.raises(AppError) as duplicate:
        create_label(db_session, principal=owner_principal, name="FINANCE")
    assert duplicate.value.status_code == 409

    with pytest.raises(AppError) as denied:
        create_label(db_session, principal=viewer_principal, name="legal")
    assert denied.value.status_code == 403
