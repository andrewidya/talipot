from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from queue import Queue

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from talipot.api.deps import get_db
from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.core.security import hash_password
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.audit_event import AuditEvent
from talipot.models.member_removal import MemberRemoval
from talipot.models.membership import Membership
from talipot.models.session import SessionRecord
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.auth import create_session
from talipot.services.members import remove_member, update_member


def _seed_members(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    owner = User(
        email="owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner password"),
    )
    editor = User(
        email="editor@example.com",
        display_name="Editor",
        password_hash=hash_password("editor password"),
    )
    viewer = User(
        email="viewer@example.com",
        display_name="Viewer",
        password_hash=hash_password("viewer password"),
    )
    db_session.add_all([tenant, owner, editor, viewer])
    db_session.flush()
    db_session.add_all(
        [
            Membership(
                tenant_id=tenant.id,
                user_id=owner.id,
                role="owner",
                acl_roles=["public", "finance"],
            ),
            Membership(
                tenant_id=tenant.id,
                user_id=editor.id,
                role="editor",
                acl_roles=["public"],
            ),
            Membership(
                tenant_id=tenant.id,
                user_id=viewer.id,
                role="viewer",
                acl_roles=["public"],
            ),
            AclLabel(tenant_id=tenant.id, name="public"),
            AclLabel(tenant_id=tenant.id, name="finance"),
        ]
    )
    db_session.commit()
    return tenant, owner, editor, viewer


def test_owner_can_update_and_remove_member(db_session) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    principal = Principal(owner.id, tenant.id, "owner", ("public", "finance"))
    updated = update_member(
        db_session,
        principal=principal,
        user_id=editor.id,
        role="viewer",
        acl_roles=["finance"],
    )
    db_session.commit()
    assert updated.role == "viewer"
    assert updated.acl_roles == ["finance"]
    remove_member(db_session, principal=principal, user_id=editor.id)
    db_session.commit()
    assert db_session.get(Membership, updated.id) is None
    removal = db_session.scalar(
        select(MemberRemoval).where(
            MemberRemoval.tenant_id == tenant.id,
            MemberRemoval.user_id == editor.id,
        )
    )
    assert removal is not None
    assert removal.role == "viewer"


def test_member_removal_evidence_tracks_latest_role(db_session) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    principal = Principal(owner.id, tenant.id, "owner", ("public", "finance"))

    remove_member(db_session, principal=principal, user_id=editor.id)
    db_session.commit()
    db_session.add(
        Membership(
            tenant_id=tenant.id,
            user_id=editor.id,
            role="admin",
            acl_roles=["public"],
        )
    )
    db_session.commit()
    remove_member(db_session, principal=principal, user_id=editor.id)
    db_session.commit()

    evidence = db_session.scalar(
        select(MemberRemoval).where(
            MemberRemoval.tenant_id == tenant.id,
            MemberRemoval.user_id == editor.id,
        )
    )
    assert evidence is not None
    assert evidence.role == "admin"


def test_member_removal_and_audit_roll_back_together(db_session, monkeypatch) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr(
        "talipot.api.v1.members.record_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("audit unavailable")
        ),
    )
    try:
        with TestClient(
            app,
            headers={"Origin": "http://localhost:5173"},
            raise_server_exceptions=False,
        ) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            response = client.delete(
                f"/v1/members/{editor.id}",
                headers={"X-CSRF-Token": csrf},
            )
        assert response.status_code == 500
        db_session.rollback()
        assert db_session.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant.id,
                Membership.user_id == editor.id,
            )
        )
        assert (
            db_session.scalar(
                select(MemberRemoval).where(
                    MemberRemoval.tenant_id == tenant.id,
                    MemberRemoval.user_id == editor.id,
                )
            )
            is None
        )
    finally:
        app.dependency_overrides.clear()


def test_admin_cannot_manage_owner_or_grant_admin(db_session) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    admin = User(
        email="admin@example.com",
        display_name="Admin",
        password_hash=hash_password("admin password"),
    )
    db_session.add(admin)
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=tenant.id, user_id=admin.id, role="admin", acl_roles=["public"]
        )
    )
    db_session.commit()
    principal = Principal(admin.id, tenant.id, "admin", ("public",))

    with pytest.raises(AppError) as owner_error:
        update_member(
            db_session,
            principal=principal,
            user_id=owner.id,
            role="viewer",
            acl_roles=None,
        )
    assert owner_error.value.status_code == 403
    with pytest.raises(AppError) as role_error:
        update_member(
            db_session,
            principal=principal,
            user_id=editor.id,
            role="admin",
            acl_roles=None,
        )
    assert role_error.value.status_code == 403


def test_last_owner_cannot_be_demoted_or_removed(db_session) -> None:
    tenant, owner, _, _ = _seed_members(db_session)
    principal = Principal(owner.id, tenant.id, "owner", ("public", "finance"))

    with pytest.raises(AppError) as demote_error:
        update_member(
            db_session,
            principal=principal,
            user_id=owner.id,
            role="admin",
            acl_roles=None,
        )
    assert demote_error.value.status_code == 409
    with pytest.raises(AppError) as remove_error:
        remove_member(db_session, principal=principal, user_id=owner.id)
    assert remove_error.value.status_code == 409


@pytest.mark.parametrize(
    ("change", "expected_status"), [("demotion", 403), ("revocation", 401)]
)
def test_member_mutation_rechecks_actor_after_waiting_for_workspace(
    db_session, test_engine, wait_for_database_lock, change, expected_status
) -> None:
    tenant, owner, editor, _ = _seed_members(db_session)
    owner_membership = db_session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant.id, Membership.user_id == owner.id
        )
    )
    active = create_session(
        db_session,
        user=owner,
        tenant=tenant,
        membership=owner_membership,
        ip=None,
        user_agent=None,
        settings=Settings(),
    ).authenticated
    db_session.commit()
    principal, session_id, editor_id = active.principal, active.session.id, editor.id
    factory = sessionmaker(bind=test_engine)
    waiter_pids = Queue()

    def mutate_with_stale_access() -> None:
        with factory.begin() as db:
            waiter_pids.put(db.scalar(select(func.pg_backend_pid())))
            if change == "demotion":
                update_member(
                    db,
                    principal=principal,
                    user_id=editor_id,
                    role="viewer",
                    acl_roles=None,
                    session_id=session_id,
                )
            else:
                remove_member(
                    db, principal=principal, user_id=editor_id, session_id=session_id
                )

    db_session.execute(
        select(Tenant).where(Tenant.id == tenant.id).with_for_update(key_share=True)
    )
    blocker_pid = db_session.scalar(select(func.pg_backend_pid()))
    if change == "demotion":
        owner_membership.role = "viewer"
    else:
        active.session.revoked_at = datetime.now(UTC)
    db_session.flush()
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(mutate_with_stale_access)
        try:
            wait_for_database_lock(
                waiter_pid=waiter_pids.get(timeout=5), blocker_pid=blocker_pid
            )
        finally:
            db_session.commit()
        with pytest.raises(AppError) as denied:
            pending.result(timeout=5)

    assert denied.value.status_code == expected_status
    assert (
        db_session.scalar(
            select(Membership.role).where(
                Membership.tenant_id == tenant.id, Membership.user_id == editor_id
            )
        )
        == "editor"
    )


def test_member_and_acl_endpoints_enforce_roles(db_session) -> None:
    _tenant, owner, editor, viewer = _seed_members(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            members_response = client.get("/v1/members")
            assert members_response.status_code == 200
            assert len(members_response.json()["items"]) == 3
            update_response = client.patch(
                f"/v1/members/{editor.id}",
                headers={"X-CSRF-Token": csrf},
                json={"role": "viewer", "acl_roles": ["finance"]},
            )
            assert update_response.status_code == 200
            assert update_response.json()["role"] == "viewer"
            assert client.get("/v1/acl-labels").status_code == 200
            label_response = client.post(
                "/v1/acl-labels",
                headers={"X-CSRF-Token": csrf},
                json={"name": "legal"},
            )
            assert label_response.status_code == 201

        db_session.rollback()
        db_session.query(SessionRecord).delete()
        db_session.query(Membership).filter(Membership.user_id == owner.id).update(
            {Membership.role: "viewer"}
        )
        db_session.commit()
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            client.post(
                "/v1/auth/login",
                json={"email": viewer.email, "password": "viewer password"},
            )
            assert client.get("/v1/members").status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_member_list_cursor_paginates_within_tenant(db_session) -> None:
    _tenant, owner, _editor, _viewer = _seed_members(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            first = client.get("/v1/members?limit=2")
            assert first.status_code == 200
            assert len(first.json()["items"]) == 2
            assert first.json()["next_cursor"]

            second = client.get(
                f"/v1/members?limit=2&cursor={first.json()['next_cursor']}"
            )
            assert second.status_code == 200
            assert len(second.json()["items"]) == 1
            first_ids = {item["user"]["id"] for item in first.json()["items"]}
            second_ids = {item["user"]["id"] for item in second.json()["items"]}
            assert first_ids.isdisjoint(second_ids)
    finally:
        app.dependency_overrides.clear()


def test_member_audit_distinguishes_role_and_acl_changes(db_session) -> None:
    _tenant, owner, editor, viewer = _seed_members(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]

            role_response = client.patch(
                f"/v1/members/{editor.id}",
                headers={"X-CSRF-Token": csrf},
                json={"role": "viewer"},
            )
            acl_response = client.patch(
                f"/v1/members/{viewer.id}",
                headers={"X-CSRF-Token": csrf},
                json={"acl_roles": ["finance"]},
            )

        assert role_response.status_code == 200
        assert acl_response.status_code == 200
        actions = [
            event.action
            for event in db_session.query(AuditEvent)
            .order_by(AuditEvent.created_at, AuditEvent.id)
            .all()
        ]
        assert "member.role_changed" in actions
        assert "member.acl_changed" in actions
    finally:
        app.dependency_overrides.clear()


def test_member_change_rolls_back_when_audit_write_fails(
    db_session, monkeypatch
) -> None:
    _tenant, owner, editor, _viewer = _seed_members(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr(
        "talipot.api.v1.members.record_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("audit unavailable")
        ),
    )
    try:
        with TestClient(
            app,
            headers={"Origin": "http://localhost:5173"},
            raise_server_exceptions=False,
        ) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={"email": owner.email, "password": "owner password"},
                ).status_code
                == 200
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            response = client.patch(
                f"/v1/members/{editor.id}",
                headers={"X-CSRF-Token": csrf},
                json={"role": "viewer"},
            )

        assert response.status_code == 500
        assert response.json()["error"]["code"] == "internal_error"
        db_session.rollback()
        membership = db_session.scalar(
            select(Membership).where(Membership.user_id == editor.id)
        )
        assert membership.role == "editor"
    finally:
        app.dependency_overrides.clear()
