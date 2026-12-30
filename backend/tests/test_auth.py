from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.security import hash_password, hash_secret
from talipot.main import app
from talipot.models.membership import Membership
from talipot.models.session import SessionRecord
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.auth import get_authenticated_session, login, logout


def _seed_member(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    user = User(
        email="ana@example.com",
        display_name="Ana",
        password_hash=hash_password("correct horse battery staple"),
    )
    db_session.add_all([tenant, user])
    db_session.flush()
    membership = Membership(
        tenant_id=tenant.id,
        user_id=user.id,
        role="owner",
        acl_roles=["public", "finance"],
    )
    db_session.add(membership)
    db_session.commit()
    return user, tenant


def test_login_creates_and_rotates_session(db_session) -> None:
    user, tenant = _seed_member(db_session)
    settings = Settings()
    limiter = LoginRateLimiter()

    first = login(
        db_session,
        email=user.email,
        password="correct horse battery staple",
        ip="127.0.0.1",
        user_agent="pytest",
        existing_token=None,
        limiter=limiter,
        settings=settings,
    )
    db_session.commit()
    assert first.authenticated.tenant.id == tenant.id
    assert get_authenticated_session(db_session, first.session_token).user.id == user.id

    second = login(
        db_session,
        email=user.email,
        password="correct horse battery staple",
        ip="127.0.0.1",
        user_agent="pytest",
        existing_token=first.session_token,
        limiter=limiter,
        settings=settings,
    )
    db_session.commit()
    with pytest.raises(AppError) as error:
        get_authenticated_session(db_session, first.session_token)
    assert error.value.status_code == 401
    assert (
        get_authenticated_session(db_session, second.session_token).user.id == user.id
    )
    assert first.csrf_token != second.csrf_token


def test_invalid_login_and_rate_limit(db_session) -> None:
    user, _ = _seed_member(db_session)
    limiter = LoginRateLimiter(attempts=2, window_seconds=60)
    settings = Settings()

    for _ in range(2):
        with pytest.raises(AppError) as error:
            login(
                db_session,
                email=user.email,
                password="wrong password",
                ip="127.0.0.1",
                user_agent=None,
                existing_token=None,
                limiter=limiter,
                settings=settings,
            )
        assert error.value.status_code == 401

    with pytest.raises(AppError) as error:
        login(
            db_session,
            email=user.email,
            password="correct horse battery staple",
            ip="127.0.0.1",
            user_agent=None,
            existing_token=None,
            limiter=limiter,
            settings=settings,
        )
    assert error.value.status_code == 429


def test_expired_session_and_logout(db_session) -> None:
    user, _ = _seed_member(db_session)
    settings = Settings()
    created = login(
        db_session,
        email=user.email,
        password="correct horse battery staple",
        ip="127.0.0.1",
        user_agent=None,
        existing_token=None,
        limiter=LoginRateLimiter(),
        settings=settings,
    )
    db_session.commit()

    created.authenticated.session.idle_expires_at = datetime.now(UTC) - timedelta(
        seconds=1
    )
    db_session.commit()
    with pytest.raises(AppError) as error:
        get_authenticated_session(db_session, created.session_token)
    assert error.value.status_code == 401

    created = login(
        db_session,
        email=user.email,
        password="correct horse battery staple",
        ip="127.0.0.1",
        user_agent=None,
        existing_token=None,
        limiter=LoginRateLimiter(),
        settings=settings,
    )
    logout(db_session, created.authenticated)
    db_session.commit()
    with pytest.raises(AppError):
        get_authenticated_session(db_session, created.session_token)


def test_session_heartbeat_is_persisted_at_bounded_interval(db_session) -> None:
    user, _ = _seed_member(db_session)
    settings = Settings(session_heartbeat_minutes=5)
    created = login(
        db_session,
        email=user.email,
        password="correct horse battery staple",
        ip="127.0.0.1",
        user_agent=None,
        existing_token=None,
        limiter=LoginRateLimiter(),
        settings=settings,
    )
    db_session.commit()
    original_seen = created.authenticated.session.last_seen_at
    created.authenticated.session.last_seen_at = original_seen - timedelta(minutes=6)
    db_session.commit()

    refreshed = get_authenticated_session(
        db_session,
        created.session_token,
        now=original_seen,
        settings=settings,
    )

    assert refreshed.session.last_seen_at == original_seen
    db_session.expire_all()
    persisted = get_authenticated_session(
        db_session,
        created.session_token,
        now=original_seen,
        settings=settings,
    )
    assert persisted.session.last_seen_at == original_seen


def test_auth_endpoints_set_cookie_and_require_csrf(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            login_response = client.post(
                "/v1/auth/login",
                json={
                    "email": "ana@example.com",
                    "password": "correct horse battery staple",
                },
            )
            assert login_response.status_code == 200
            assert "talipot_session=" in login_response.headers["set-cookie"]

            session_response = client.get("/v1/auth/session")
            assert session_response.status_code == 200
            assert session_response.json()["role"] == "owner"

            csrf_response = client.get("/v1/auth/csrf")
            assert csrf_response.status_code == 200
            assert csrf_response.headers["Cache-Control"] == "no-store"
            csrf_token = csrf_response.json()["csrf_token"]
            csrf_hash = db_session.query(SessionRecord).one().csrf_hash
            assert csrf_hash == hash_secret(csrf_token)
            repeated_csrf_response = client.get("/v1/auth/csrf")
            assert repeated_csrf_response.status_code == 200
            assert repeated_csrf_response.json()["csrf_token"] == csrf_token
            assert db_session.query(SessionRecord).one().csrf_hash == csrf_hash

            assert client.post("/v1/auth/logout").status_code == 403
            assert (
                client.post(
                    "/v1/auth/logout",
                    headers={
                        "Origin": "https://attacker.example",
                        "X-CSRF-Token": csrf_token,
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/v1/auth/logout",
                    headers={"X-CSRF-Token": csrf_token},
                ).status_code
                == 204
            )
            assert client.get("/v1/auth/session").status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_legacy_csrf_token_remains_valid_during_rollout(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
            login_response = client.post(
                "/v1/auth/login",
                json={
                    "email": "ana@example.com",
                    "password": "correct horse battery staple",
                },
            )
            assert login_response.status_code == 200
            legacy_token = "legacy-csrf-token"
            session = db_session.query(SessionRecord).one()
            session.csrf_hash = hash_secret(legacy_token)
            db_session.commit()

            response = client.post(
                "/v1/auth/logout",
                headers={"X-CSRF-Token": legacy_token},
            )

            assert response.status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_csrf_token_cannot_cross_sessions(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with (
            TestClient(
                app, headers={"Origin": "http://localhost:5173"}
            ) as first_client,
            TestClient(
                app, headers={"Origin": "http://localhost:5173"}
            ) as second_client,
        ):
            login_payload = {
                "email": "ana@example.com",
                "password": "correct horse battery staple",
            }
            assert (
                first_client.post("/v1/auth/login", json=login_payload).status_code
                == 200
            )
            assert (
                second_client.post("/v1/auth/login", json=login_payload).status_code
                == 200
            )
            first_token = first_client.get("/v1/auth/csrf").json()["csrf_token"]
            second_token = second_client.get("/v1/auth/csrf").json()["csrf_token"]
            assert first_token != second_token

            denied = second_client.post(
                "/v1/auth/logout",
                headers={"X-CSRF-Token": first_token},
            )

            assert denied.status_code == 403
            assert second_client.get("/v1/auth/session").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_csrf_token_remains_valid_across_same_session_contexts(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with (
            TestClient(
                app, headers={"Origin": "http://localhost:5173"}
            ) as first_client,
            TestClient(
                app, headers={"Origin": "http://localhost:5173"}
            ) as second_client,
        ):
            login_response = first_client.post(
                "/v1/auth/login",
                json={
                    "email": "ana@example.com",
                    "password": "correct horse battery staple",
                },
            )
            assert login_response.status_code == 200
            session_cookie = first_client.cookies.get("talipot_session")
            assert session_cookie is not None
            second_client.cookies.set("talipot_session", session_cookie)

            first_token = first_client.get("/v1/auth/csrf").json()["csrf_token"]
            second_token = second_client.get("/v1/auth/csrf").json()["csrf_token"]
            assert second_token == first_token

            response = second_client.post(
                "/v1/auth/logout",
                headers={"X-CSRF-Token": first_token},
            )

            assert response.status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_login_rejects_oversized_password_before_authentication(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/v1/auth/login",
                json={"email": "ana@example.com", "password": "x" * 257},
            )
            assert response.status_code == 422
            assert "talipot_session" not in response.headers.get("set-cookie", "")
    finally:
        app.dependency_overrides.clear()


def test_login_rejects_oversized_request_body(db_session) -> None:
    _seed_member(db_session)
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/v1/auth/login",
                content=(b"{" + b'"padding":"' + b"x" * 70_000 + b'"}'),
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 413
            assert "talipot_session" not in response.headers.get("set-cookie", "")
    finally:
        app.dependency_overrides.clear()


def test_legacy_session_cookie_is_not_authenticated() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/v1/auth/session",
            headers={"Cookie": "rag_session=legacy-session"},
        )

    assert response.status_code == 401
