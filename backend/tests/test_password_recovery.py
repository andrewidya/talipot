from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from queue import Queue
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select, update
from sqlalchemy.orm import sessionmaker

from talipot.api.deps import get_db
from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.rbac import Principal
from talipot.core.security import hash_password, hash_secret, verify_password
from talipot.db.session import SessionLocal
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.audit_event import AuditEvent
from talipot.models.invitation import Invitation
from talipot.models.membership import Membership
from talipot.models.password_reset import PasswordReset
from talipot.models.session import SessionRecord
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.auth import create_session, get_authenticated_session
from talipot.services.invitations import create_invitation
from talipot.services.members import remove_member, update_member
from talipot.services.password_recovery import (
    change_password,
    issue_cli_reset,
    issue_invitation_reset,
    issue_member_reset,
)


def _seed_recovery_accounts(db_session):
    tenant = Tenant(name="Recovery", slug="recovery")
    owner = User(
        email="recovery-owner@example.com",
        display_name="Owner",
        password_hash=hash_password("owner current password"),
    )
    editor = User(
        email="recovery-editor@example.com",
        display_name="Original Editor",
        password_hash=hash_password("editor current password"),
    )
    db_session.add_all([tenant, owner, editor])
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
                user_id=editor.id,
                role="editor",
                acl_roles=["public"],
            ),
            AclLabel(tenant_id=tenant.id, name="public"),
        ]
    )
    db_session.commit()
    return tenant, owner, editor


def _login_owner(db_session, owner: User):
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app, headers={"Origin": "http://localhost:5173"})
    response = client.post(
        "/v1/auth/login",
        json={"email": owner.email, "password": "owner current password"},
    )
    assert response.status_code == 200
    csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
    return client, csrf


def _invite_returning_editor(db_session, tenant, owner, editor):
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    remove_member(db_session, principal=principal, user_id=editor.id)
    return create_invitation(
        db_session,
        principal=principal,
        email=editor.email,
        role="editor",
        acl_roles=["public"],
        created_by=owner.id,
        settings=Settings(),
    )


def _reset_token(response) -> str:
    return response.json()["reset_url"].rsplit("#", 1)[1]


def test_member_reset_is_single_use_and_revokes_target_sessions(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert issued.status_code == 200
        token = _reset_token(issued)
        reset = db_session.scalar(
            select(PasswordReset).where(PasswordReset.token_hash == hash_secret(token))
        )
        assert reset is not None
        assert reset.token_hash != token

        reset_client = TestClient(app)
        confirmed = reset_client.post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "editor replacement password"},
        )
        assert confirmed.status_code == 204
        assert not reset_client.cookies

        editor_user = db_session.get(User, editor.id)
        assert editor_user is not None
        assert verify_password(editor_user.password_hash, "editor replacement password")
        reset = db_session.scalar(
            select(PasswordReset).where(PasswordReset.token_hash == hash_secret(token))
        )
        assert reset is not None
        assert reset.consumed_at is not None
        assert db_session.scalar(
            select(AuditEvent).where(AuditEvent.action == "password.reset_confirmed")
        )
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


def test_member_reset_wrong_issuer_password_preserves_existing_link(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, csrf = _login_owner(db_session, owner)
    try:
        first = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert first.status_code == 200
        token = _reset_token(first)
        denied = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "wrong owner password"},
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "forbidden"

        confirmed = TestClient(app).post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "editor replacement password"},
        )
        assert confirmed.status_code == 204
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


@pytest.mark.parametrize("issuance_path", ["members", "invitations"])
def test_cross_workspace_denial_does_not_spend_target_quota(
    db_session, monkeypatch, issuance_path
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    foreign_tenant = Tenant(name="Foreign", slug="foreign")
    foreign_owner = User(
        email="foreign-owner@example.com",
        display_name="Foreign Owner",
        password_hash=owner.password_hash,
    )
    db_session.add_all([foreign_tenant, foreign_owner])
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=foreign_tenant.id,
            user_id=foreign_owner.id,
            role="owner",
            acl_roles=["public"],
        )
    )
    route = f"/v1/members/{editor.id}/password-reset"
    if issuance_path == "invitations":
        created = _invite_returning_editor(db_session, tenant, owner, editor)
        route = f"/v1/invitations/{created.invitation.id}"
    db_session.commit()
    monkeypatch.setattr(
        f"talipot.api.v1.{issuance_path}.password_reset_limiter",
        DatabaseRateLimiter(SessionLocal, attempts=1, window_seconds=60),
    )

    owner_client, owner_csrf = _login_owner(db_session, owner)
    foreign_client, foreign_csrf = _login_owner(db_session, foreign_owner)
    payload = {"current_password": "owner current password"}
    try:
        denied = foreign_client.post(
            route, headers={"X-CSRF-Token": foreign_csrf}, json=payload
        )
        throttled = foreign_client.post(
            route, headers={"X-CSRF-Token": foreign_csrf}, json=payload
        )
        issued = owner_client.post(
            route, headers={"X-CSRF-Token": owner_csrf}, json=payload
        )
        assert denied.status_code == 404
        assert throttled.status_code == 429
        assert issued.status_code == 200
    finally:
        foreign_client.close()
        owner_client.close()
        app.dependency_overrides.clear()


@pytest.mark.parametrize("issuance_path", ["members", "invitations"])
def test_reset_endpoint_reuses_one_connection_and_commits_denied_actor_attempts(
    db_session, test_engine, monkeypatch, issuance_path
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    route = f"/v1/members/{editor.id}/password-reset"
    if issuance_path == "invitations":
        created = _invite_returning_editor(db_session, tenant, owner, editor)
        route = f"/v1/invitations/{created.invitation.id}"
    db_session.commit()
    engine = create_engine(test_engine.url, pool_size=1, max_overflow=0, pool_timeout=1)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(
        f"talipot.api.v1.{issuance_path}.password_reset_limiter",
        DatabaseRateLimiter(factory, attempts=2, window_seconds=60),
    )

    def get_request_db():
        with factory() as db:
            yield db

    owner_client, csrf = _login_owner(db_session, owner)
    app.dependency_overrides[get_db] = get_request_db
    try:
        headers = {"X-CSRF-Token": csrf}
        denied = owner_client.post(
            route, headers=headers, json={"current_password": "incorrect password"}
        )
        proof = {"current_password": "owner current password"}
        issued = owner_client.post(route, headers=headers, json=proof)
        throttled = owner_client.post(route, headers=headers, json=proof)

        assert denied.status_code == 403
        assert issued.status_code == 200
        assert throttled.status_code == 429
        assert len(db_session.scalars(select(PasswordReset.id)).all()) == 1
    finally:
        owner_client.close()
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.mark.parametrize("issuance_path", ["members", "invitations"])
def test_target_quota_uses_the_issuance_connection_and_rolls_back_with_it(
    db_session, test_engine, issuance_path
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    settings = Settings()
    owner_membership = db_session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant.id, Membership.user_id == owner.id
        )
    )
    owner_session = create_session(
        db_session,
        user=owner,
        tenant=tenant,
        membership=owner_membership,
        ip=None,
        user_agent=None,
        settings=settings,
    )
    issue_reset = issue_member_reset
    target = {"target_user_id": editor.id}
    if issuance_path == "invitations":
        created = _invite_returning_editor(db_session, tenant, owner, editor)
        issue_reset = issue_invitation_reset
        target = {"invitation_id": created.invitation.id}
    db_session.commit()
    engine = create_engine(test_engine.url, pool_size=1, max_overflow=0, pool_timeout=1)
    factory = sessionmaker(bind=engine, autoflush=False)
    limiter = DatabaseRateLimiter(factory, attempts=1, window_seconds=60)

    def issue(db):
        return issue_reset(
            db,
            authenticated=get_authenticated_session(db, owner_session.session_token),
            csrf_token=owner_session.csrf_token,
            current_password="owner current password",
            settings=settings,
            limiter=limiter,
            **target,
        )

    try:
        with factory() as db:
            issue(db)
            db.rollback()
        with factory.begin() as db:
            issued_id = issue(db).reset.id
        with factory() as db, pytest.raises(AppError) as throttled:
            issue(db)
        assert throttled.value.status_code == 429
        assert db_session.scalars(select(PasswordReset.id)).all() == [issued_id]
    finally:
        engine.dispose()


def test_reset_issuance_rejects_session_revoked_after_actor_quota_commit(
    db_session, test_engine
) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, csrf = _login_owner(db_session, owner)
    auth = get_authenticated_session(
        db_session, owner_client.cookies.get(Settings().session_cookie_name)
    )
    session_id = auth.session.id

    def revoke_after_actor_commit(_session):
        with test_engine.begin() as connection:
            connection.execute(
                update(SessionRecord)
                .where(SessionRecord.id == session_id)
                .values(revoked_at=datetime.now(UTC))
            )

    event.listen(db_session, "after_commit", revoke_after_actor_commit, once=True)
    try:
        response = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert response.status_code == 401
        assert db_session.scalar(select(PasswordReset.id)) is None
    finally:
        event.remove(db_session, "after_commit", revoke_after_actor_commit)
        owner_client.close()
        app.dependency_overrides.clear()


def test_reset_rejects_current_password_without_consuming_link(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert issued.headers["cache-control"] == "no-store"
        assert issued.headers["referrer-policy"] == "no-referrer"
        token = _reset_token(issued)
        rejected = TestClient(app).post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "editor current password"},
        )
        assert rejected.status_code == 422
        reset = db_session.scalar(
            select(PasswordReset).where(PasswordReset.token_hash == hash_secret(token))
        )
        assert reset is not None
        assert reset.consumed_at is None
        assert reset.revoked_at is None
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


def test_reset_replay_invalid_and_expiry_are_generic(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        token = _reset_token(issued)
        reset_client = TestClient(app)
        first = reset_client.post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "editor replacement password"},
        )
        replay = reset_client.post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "another replacement password"},
        )
        unknown = reset_client.post(
            "/v1/password-reset/confirm",
            json={
                "token": "unknown-reset-token",
                "new_password": "another replacement password",
            },
        )
        assert first.status_code == 204
        assert replay.status_code == unknown.status_code == 400
        assert replay.json()["error"]["code"] == unknown.json()["error"]["code"]
        assert replay.json()["error"]["message"] == unknown.json()["error"]["message"]
        reset_client.close()

        issued_again = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        expired_token = _reset_token(issued_again)
        expired = db_session.scalar(
            select(PasswordReset).where(
                PasswordReset.token_hash == hash_secret(expired_token)
            )
        )
        assert expired is not None
        expired.expires_at = datetime.now(UTC)
        db_session.commit()
        boundary = TestClient(app).post(
            "/v1/password-reset/confirm",
            json={
                "token": expired_token,
                "new_password": "editor another password",
            },
        )
        assert boundary.status_code == 400
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


def test_password_change_invalidates_links_and_all_sessions(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    owner_client, owner_csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/members/{editor.id}/password-reset",
            headers={"X-CSRF-Token": owner_csrf},
            json={"current_password": "owner current password"},
        )
        assert issued.status_code == 200
        token = _reset_token(issued)

        editor_client = TestClient(app, headers={"Origin": "http://localhost:5173"})
        login = editor_client.post(
            "/v1/auth/login",
            json={
                "email": editor.email,
                "password": "editor current password",
            },
        )
        assert login.status_code == 200
        csrf = editor_client.get("/v1/auth/csrf").json()["csrf_token"]
        changed = editor_client.post(
            "/v1/auth/password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "editor current password",
                "new_password": "editor changed password",
            },
        )
        assert changed.status_code == 204
        assert editor_client.get("/v1/auth/session").status_code == 401

        invalid = TestClient(app).post(
            "/v1/password-reset/confirm",
            json={"token": token, "new_password": "another password value"},
        )
        assert invalid.status_code == 400
        editor_client.close()
    finally:
        owner_client.close()
        app.dependency_overrides.clear()


def test_password_change_rejects_reuse_without_mutating_state(db_session) -> None:
    _tenant, _owner, editor = _seed_recovery_accounts(db_session)
    editor_client = TestClient(app, headers={"Origin": "http://localhost:5173"})
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        login = editor_client.post(
            "/v1/auth/login",
            json={
                "email": editor.email,
                "password": "editor current password",
            },
        )
        assert login.status_code == 200
        csrf = editor_client.get("/v1/auth/csrf").json()["csrf_token"]
        response = editor_client.post(
            "/v1/auth/password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "editor current password",
                "new_password": "editor current password",
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "password_policy"
        assert editor_client.get("/v1/auth/session").status_code == 200
        assert (
            db_session.scalar(
                select(AuditEvent).where(AuditEvent.action == "password.changed")
            )
            is None
        )
    finally:
        editor_client.close()
        app.dependency_overrides.clear()


def test_password_change_rolls_back_when_success_audit_fails(
    db_session, monkeypatch
) -> None:
    _tenant, _owner, editor = _seed_recovery_accounts(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr(
        "talipot.services.password_recovery.record_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("audit unavailable")
        ),
    )
    client = TestClient(
        app,
        headers={"Origin": "http://localhost:5173"},
        raise_server_exceptions=False,
    )
    try:
        login = client.post(
            "/v1/auth/login",
            json={
                "email": editor.email,
                "password": "editor current password",
            },
        )
        assert login.status_code == 200
        csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
        response = client.post(
            "/v1/auth/password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "editor current password",
                "new_password": "editor replacement password",
            },
        )
        assert response.status_code == 500
        db_session.rollback()
        editor_user = db_session.get(User, editor.id)
        assert editor_user is not None
        assert verify_password(editor_user.password_hash, "editor current password")
    finally:
        client.close()
        app.dependency_overrides.clear()


def test_returning_member_reset_then_existing_account_acceptance(db_session) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    invitation = _invite_returning_editor(db_session, tenant, owner, editor)
    db_session.commit()

    owner_client, csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/invitations/{invitation.invitation.id}",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert issued.status_code == 200
        token = _reset_token(issued)
    finally:
        owner_client.close()

    reset = TestClient(app).post(
        "/v1/password-reset/confirm",
        json={"token": token, "new_password": "editor replacement password"},
    )
    assert reset.status_code == 204

    accepted = TestClient(app).post(
        f"/v1/invitations/{invitation.token}/accept",
        json={
            "flow": "existing_account",
            "email": editor.email,
            "password": "editor replacement password",
        },
    )
    assert accepted.status_code == 200
    assert db_session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant.id,
            Membership.user_id == editor.id,
        )
    )
    app.dependency_overrides.clear()


def test_deleted_invitation_cannot_leave_a_confirmable_reset(
    db_session,
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    invitation = _invite_returning_editor(db_session, tenant, owner, editor)
    db_session.commit()

    owner_client, csrf = _login_owner(db_session, owner)
    try:
        issued = owner_client.post(
            f"/v1/invitations/{invitation.invitation.id}",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": "owner current password"},
        )
        assert issued.status_code == 200
        token = _reset_token(issued)
    finally:
        owner_client.close()

    db_session.execute(
        delete(Invitation).where(Invitation.id == invitation.invitation.id)
    )
    db_session.commit()
    assert (
        db_session.scalar(
            select(PasswordReset).where(PasswordReset.token_hash == hash_secret(token))
        )
        is None
    )

    response = TestClient(app).post(
        "/v1/password-reset/confirm",
        json={"token": token, "new_password": "editor replacement password"},
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    ("change", "expected_status"), [("demotion", 403), ("revocation", 401)]
)
def test_stale_actor_cannot_revoke_invitation_or_its_reset(
    db_session, test_engine, wait_for_database_lock, change, expected_status
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    created = _invite_returning_editor(db_session, tenant, owner, editor)
    db_session.commit()
    invitation_id = created.invitation.id
    route = f"/v1/invitations/{invitation_id}"
    factory = sessionmaker(bind=test_engine)
    waiter_pids = Queue()

    def get_revoke_request_db():
        with factory() as db:
            waiter_pids.put(db.scalar(select(func.pg_backend_pid())))
            yield db

    owner_client, csrf = _login_owner(db_session, owner)
    headers = {"X-CSRF-Token": csrf}
    try:
        issued = owner_client.post(
            route,
            headers=headers,
            json={"current_password": "owner current password"},
        )
        assert issued.status_code == 200
        auth = get_authenticated_session(
            db_session, owner_client.cookies.get(Settings().session_cookie_name)
        )
        db_session.execute(
            select(Tenant).where(Tenant.id == tenant.id).with_for_update(key_share=True)
        )
        blocker_pid = db_session.scalar(select(func.pg_backend_pid()))
        if change == "demotion":
            auth.membership.role = "viewer"
        else:
            auth.session.revoked_at = datetime.now(UTC)
        db_session.flush()

        app.dependency_overrides[get_db] = get_revoke_request_db
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(owner_client.delete, route, headers=headers)
            try:
                wait_for_database_lock(
                    waiter_pid=waiter_pids.get(timeout=5), blocker_pid=blocker_pid
                )
            finally:
                db_session.commit()
            denied = pending.result(timeout=5)
    finally:
        owner_client.close()
        app.dependency_overrides.clear()
    assert denied.status_code == expected_status
    reset = db_session.scalar(
        select(PasswordReset).where(PasswordReset.source_invitation_id == invitation_id)
    )
    assert reset is not None and reset.revoked_at is None
    invitation = db_session.get(Invitation, invitation_id, populate_existing=True)
    assert invitation is not None and invitation.revoked_at is None


def test_workspace_lock_allows_concurrent_membership_foreign_key_insert(
    test_engine, db_session
) -> None:
    tenant = Tenant(name="Lock Test", slug="lock-test")
    target = User(
        email="lock-target@example.com",
        display_name="Lock Target",
        password_hash=hash_password("target password"),
    )
    db_session.add_all([tenant, target])
    db_session.commit()
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    lock_acquired = Event()
    release_lock = Event()

    def hold_workspace_lock() -> None:
        with factory() as session:
            session.execute(
                select(Tenant)
                .where(Tenant.id == tenant.id)
                .with_for_update(key_share=True)
            )
            lock_acquired.set()
            assert release_lock.wait(5)
            session.commit()

    def insert_membership() -> None:
        with factory() as session:
            session.add(
                Membership(
                    tenant_id=tenant.id,
                    user_id=target.id,
                    role="viewer",
                    acl_roles=["public"],
                )
            )
            session.commit()

    with ThreadPoolExecutor(max_workers=2) as executor:
        holder = executor.submit(hold_workspace_lock)
        assert lock_acquired.wait(5)
        try:
            executor.submit(insert_membership).result(timeout=5)
        finally:
            release_lock.set()
            holder.result(timeout=5)


def test_member_update_waits_for_password_change_before_mutating_access(
    db_session, test_engine, wait_for_database_lock
) -> None:
    tenant, owner, editor = _seed_recovery_accounts(db_session)
    settings = Settings()
    membership_query = select(Membership).where(
        Membership.tenant_id == tenant.id, Membership.user_id == editor.id
    )
    membership = db_session.scalar(membership_query)
    session_arguments = {
        "user": editor,
        "tenant": tenant,
        "membership": membership,
        "ip": None,
        "user_agent": None,
        "settings": settings,
    }
    create_session(db_session, **session_arguments)
    current = create_session(db_session, **session_arguments)
    db_session.commit()
    factory = sessionmaker(bind=test_engine)
    principal = Principal(owner.id, tenant.id, "owner", ("public",))
    member_worker_pid = Queue()

    def update_access() -> None:
        with factory.begin() as db:
            member_worker_pid.put(db.scalar(select(func.pg_backend_pid())))
            update_member(
                db,
                principal=principal,
                user_id=editor.id,
                role="viewer",
                acl_roles=None,
            )

    with ThreadPoolExecutor(max_workers=1) as executor, factory() as password_db:
        blocker_pid = password_db.scalar(select(func.pg_backend_pid()))
        change_password(
            password_db,
            authenticated=current.authenticated,
            csrf_token=current.csrf_token,
            current_password="editor current password",
            new_password="editor replacement password",
            settings=settings,
            request_id="test",
            ip=None,
            user_agent=None,
        )
        pending_update = executor.submit(update_access)
        try:
            wait_for_database_lock(
                waiter_pid=member_worker_pid.get(timeout=5), blocker_pid=blocker_pid
            )
            # The access change waits at the account lock, before taking other locks.
            assert db_session.scalar(membership_query.with_for_update(nowait=True))
        finally:
            db_session.rollback()
            password_db.commit()
        pending_update.result(timeout=5)

    assert db_session.scalar(membership_query).role == "viewer"
    sessions = db_session.scalars(
        select(SessionRecord).where(SessionRecord.user_id == editor.id)
    ).all()
    assert len(sessions) == 2
    assert all(session.revoked_at is not None for session in sessions)


def test_cli_reset_works_without_role_evidence_and_is_audited(db_session) -> None:
    _tenant, _owner, editor = _seed_recovery_accounts(db_session)
    issued = issue_cli_reset(
        db_session,
        email=editor.email,
        settings=Settings(),
        operator_id="ops-test",
    )
    db_session.commit()
    assert issued.token
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "password.reset_issued")
    )
    assert event is not None
    assert event.actor_type == "infrastructure_operator"
    assert issued.token not in str(event.event_metadata)


def test_member_reset_missing_csrf_is_audited_without_issuing_link(db_session) -> None:
    _tenant, owner, editor = _seed_recovery_accounts(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            assert (
                client.post(
                    "/v1/auth/login",
                    json={
                        "email": owner.email,
                        "password": "owner current password",
                    },
                ).status_code
                == 200
            )
            response = client.post(
                f"/v1/members/{editor.id}/password-reset",
                json={"current_password": "owner current password"},
            )
        assert response.status_code == 403
        event = db_session.scalar(
            select(AuditEvent)
            .where(AuditEvent.action == "password.reset_denied")
            .order_by(AuditEvent.created_at.desc())
        )
        assert event is not None
        assert event.event_metadata == {
            "issuance_path": "members",
            "code": "forbidden",
        }
        assert db_session.scalar(select(PasswordReset)) is None
    finally:
        app.dependency_overrides.clear()
