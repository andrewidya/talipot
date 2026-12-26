from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter, LoginRateLimiter
from talipot.core.request_id import resolve_request_id
from talipot.core.security import (
    derive_csrf_token,
    generate_secret,
    hash_password,
    hash_secret,
    normalize_email,
    secrets_equal,
    verify_password,
)
from talipot.db.session import SessionLocal


def test_passwords_are_hashed_and_verified() -> None:
    password_hash = hash_password("correct horse battery staple")

    assert password_hash != "correct horse battery staple"
    assert verify_password(password_hash, "correct horse battery staple")
    assert not verify_password(password_hash, "wrong password")


def test_secrets_are_random_and_hashed() -> None:
    first = generate_secret()
    second = generate_secret()

    assert first != second
    assert hash_secret(first) != first


def test_csrf_derivation_is_deterministic_and_session_bound() -> None:
    session_secret = "server-secret" * 4
    first_hash = hash_secret("first-session-cookie")
    second_hash = hash_secret("second-session-cookie")

    first_token = derive_csrf_token(first_hash, session_secret)

    assert first_token == derive_csrf_token(first_hash, session_secret)
    assert first_token != derive_csrf_token(second_hash, session_secret)
    assert first_token != derive_csrf_token(first_hash, session_secret + "changed")
    assert secrets_equal(first_token, derive_csrf_token(first_hash, session_secret))
    tampered_token = first_token[:-1] + ("0" if first_token[-1] != "0" else "1")
    assert not secrets_equal(first_token, tampered_token)


def test_email_normalization_and_rate_limit() -> None:
    limiter = LoginRateLimiter(attempts=2, window_seconds=60)
    key = ["ip:127.0.0.1", "email:USER@example.com"]

    assert normalize_email(" USER@Example.COM ") == "user@example.com"
    assert limiter.retry_after(key) is None
    limiter.record_failure(key)
    limiter.record_failure(key)
    assert limiter.retry_after(key) is not None
    limiter.clear(key)
    assert limiter.retry_after(key) is None


def test_rate_limiter_evicts_oldest_keys() -> None:
    limiter = LoginRateLimiter(attempts=2, window_seconds=60, max_keys=2)

    limiter.record_failure(["first"])
    limiter.record_failure(["second"])
    limiter.record_failure(["third"])

    assert len(limiter._failures) == 2
    assert "first" not in limiter._failures


def test_database_rate_limiter_is_shared_across_instances(db_session) -> None:
    key = "test-upload-ip:127.0.0.1"
    first_worker = DatabaseRateLimiter(SessionLocal, attempts=1, window_seconds=60)
    restarted_worker = DatabaseRateLimiter(SessionLocal, attempts=1, window_seconds=60)

    assert first_worker.consume([key]) is None
    assert restarted_worker.consume([key]) is not None


def test_app_error_has_stable_fields() -> None:
    error = AppError("forbidden", "Denied", 403)

    assert error.code == "forbidden"
    assert error.status_code == 403


def test_request_id_accepts_safe_values_and_replaces_invalid_values() -> None:
    assert resolve_request_id("req-test-123") == "req-test-123"
    assert resolve_request_id("not safe/for headers") != "not safe/for headers"
    assert resolve_request_id(None).startswith("req_")


def test_production_always_uses_secure_cookies() -> None:
    settings = Settings(
        app_env="production",
        app_base_url="https://console.example.com",
        api_base_url="https://api.example.com",
        database_url="postgresql+psycopg://app:secret@db.example.com/talipot",
        session_secret="a" * 32,
        cookie_secure=False,
        cors_origins="https://console.example.com",
    )
    assert settings.effective_cookie_secure
    settings.validate_production()


def test_production_configuration_rejects_development_defaults() -> None:
    settings = Settings(app_env="production")

    try:
        settings.validate_production()
    except ValueError as error:
        assert "Invalid production configuration" in str(error)
    else:
        raise AssertionError("production defaults must fail closed")
