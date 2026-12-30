from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from talipot.api.v1 import api_keys as api_keys_api
from talipot.core.security import hash_password
from talipot.db.session import get_db
from talipot.main import app
from talipot.models.acl_label import AclLabel
from talipot.models.api_key import ApiKey
from talipot.models.idempotency_key import IdempotencyKey
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User


def _seed_owner(db_session):
    tenant = Tenant(name="Security Tenant", slug="security-tenant")
    user = User(
        email="security-owner@example.com",
        display_name="Security Owner",
        password_hash=hash_password("correct horse battery staple"),
    )
    db_session.add_all([tenant, user])
    db_session.flush()
    db_session.add(
        Membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role="owner",
            acl_roles=["public"],
        )
    )
    db_session.add(AclLabel(tenant_id=tenant.id, name="public"))
    db_session.commit()
    return user


def _client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    from fastapi.testclient import TestClient

    return TestClient(app)


def test_key_secret_is_one_time_and_idempotency_is_redacted(db_session) -> None:
    _seed_owner(db_session)
    client = _client(db_session)
    try:
        with client:
            login = client.post(
                "/v1/auth/login",
                json={
                    "email": "security-owner@example.com",
                    "password": "correct horse battery staple",
                },
            )
            assert login.status_code == 200
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            headers = {
                "Origin": "http://localhost:5173",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": "create-key-1",
            }
            created = client.post(
                "/v1/api-keys",
                headers=headers,
                json={"name": "agent", "scopes": ["read"], "acl_roles": ["public"]},
            )
            assert created.status_code == 201
            secret = created.json()["secret"]
            replay = client.post(
                "/v1/api-keys",
                headers=headers,
                json={"name": "agent", "scopes": ["read"], "acl_roles": ["public"]},
            )
            assert replay.status_code == 201
            assert "secret" not in replay.json()
            listed = client.get("/v1/api-keys")
            assert listed.status_code == 200
            assert all("secret" not in item for item in listed.json()["items"])
            assert secret not in str(listed.json())
            record = db_session.scalar(select(IdempotencyKey))
            assert record is not None
            assert secret not in str(record.response_body)
    finally:
        app.dependency_overrides.clear()


def test_in_flight_api_key_creation_replays_without_a_second_secret(
    db_session, monkeypatch, wait_for_database_lock
) -> None:
    owner = _seed_owner(db_session)
    client = _client(db_session)
    session_factory = sessionmaker(bind=db_session.get_bind(), autoflush=False)
    response_stored = Event()
    release_creation = Event()
    complete = api_keys_api.complete

    def pause_before_commit(*args, **kwargs):
        complete(*args, **kwargs)
        response_stored.set()
        assert release_creation.wait(timeout=15)

    monkeypatch.setattr(api_keys_api, "complete", pause_before_commit)
    try:
        with client, session_factory() as first_db, session_factory() as second_db:
            login = client.post(
                "/v1/auth/login",
                json={"email": owner.email, "password": "correct horse battery staple"},
            )
            assert login.status_code == 200
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            sessions = {"first": first_db, "retry": second_db}
            first_pid = first_db.scalar(select(func.pg_backend_pid()))
            retry_pid = second_db.scalar(select(func.pg_backend_pid()))

            def request_session(request: Request):
                yield sessions[request.headers["X-Test-Session"]]

            def submit_creation(session_name: str):
                return client.post(
                    "/v1/api-keys",
                    headers={
                        "Origin": "http://localhost:5173",
                        "X-CSRF-Token": csrf,
                        "Idempotency-Key": "in-flight-key",
                        "X-Test-Session": session_name,
                    },
                    json={"name": "agent", "scopes": ["read"], "acl_roles": ["public"]},
                )

            app.dependency_overrides[get_db] = request_session
            with ThreadPoolExecutor(max_workers=2) as executor:
                creation = executor.submit(submit_creation, "first")
                try:
                    assert response_stored.wait(timeout=5)
                    retry = executor.submit(submit_creation, "retry")
                    wait_for_database_lock(waiter_pid=retry_pid, blocker_pid=first_pid)
                finally:
                    release_creation.set()
                created = creation.result(timeout=10)
                replay = retry.result(timeout=10)
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == replay.status_code == 201
    safe_response = created.json()
    assert safe_response.pop("secret")
    assert "secret" not in replay.json()
    assert replay.json() == safe_response
    assert db_session.scalar(select(func.count()).select_from(ApiKey)) == 1
    assert db_session.scalar(select(IdempotencyKey.response_body)) == safe_response


def test_bearer_key_uses_read_scope_and_cannot_access_session_routes(
    db_session,
) -> None:
    _seed_owner(db_session)
    client = _client(db_session)
    try:
        with client:
            client.post(
                "/v1/auth/login",
                json={
                    "email": "security-owner@example.com",
                    "password": "correct horse battery staple",
                },
            )
            csrf = client.get("/v1/auth/csrf").json()["csrf_token"]
            created = client.post(
                "/v1/api-keys",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
                json={"name": "reader", "scopes": ["read"], "acl_roles": ["public"]},
            )
            secret = created.json()["secret"]
            client.cookies.clear()
            bearer = {"Authorization": f"Bearer {secret}"}
            assert client.get("/v1/collections", headers=bearer).status_code == 200
            assert client.get("/v1/workspace", headers=bearer).status_code == 403
            assert (
                client.get(
                    "/v1/collections", headers={"Authorization": "Bearer invalid"}
                ).status_code
                == 401
            )
    finally:
        app.dependency_overrides.clear()
