from urllib.parse import urlsplit

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.rbac import Principal
from talipot.core.security import derive_csrf_token, hash_secret, secrets_equal
from talipot.db.session import SessionLocal, get_db
from talipot.services.auth import (
    AuthenticatedApiKey,
    AuthenticatedSession,
    get_authenticated_api_key,
    get_authenticated_session,
)

AuthenticatedContext = AuthenticatedSession | AuthenticatedApiKey
_api_key_rate_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=get_settings().api_key_rate_limit_attempts,
    window_seconds=get_settings().api_key_rate_limit_window_seconds,
)


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedContext:
    request.state.db = db
    session_token = request.cookies.get(get_settings().session_cookie_name)
    authorization = request.headers.get("Authorization")
    if session_token and authorization:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    if authorization:
        authenticated = get_authenticated_api_key(
            db,
            authorization,
            request_id=getattr(request.state, "request_id", "req_unknown"),
        )
        request.state.authenticated = authenticated
        retry_after = _api_key_rate_limiter.consume(
            [
                f"api-key:{authenticated.principal.api_key_id}",
                f"tenant:{authenticated.principal.tenant_id}",
            ]
        )
        if retry_after is not None:
            raise AppError(
                "rate_limited",
                "Too many requests. Try again later.",
                429,
                details=[{"field": "retry_after", "message": str(retry_after)}],
            )
    else:
        authenticated = get_authenticated_session(db, session_token)
    request.state.authenticated = authenticated
    request.state.db = db
    return authenticated


def get_current_principal(
    authenticated: AuthenticatedContext = Depends(get_current_auth),
) -> Principal:
    return authenticated.principal


def require_csrf(
    request: Request,
    authenticated: AuthenticatedContext = Depends(get_current_auth),
) -> AuthenticatedSession:
    if not isinstance(authenticated, AuthenticatedSession):
        raise AppError("forbidden", "A console session is required.", 403)
    return _validate_csrf(request, authenticated)


def require_csrf_context(
    request: Request,
    authenticated: AuthenticatedContext = Depends(get_current_auth),
) -> AuthenticatedContext:
    if isinstance(authenticated, AuthenticatedSession):
        return _validate_csrf(request, authenticated)
    return authenticated


def get_current_session(
    authenticated: AuthenticatedContext = Depends(get_current_auth),
) -> AuthenticatedSession:
    if not isinstance(authenticated, AuthenticatedSession):
        raise AppError("forbidden", "A console session is required.", 403)
    return authenticated


def require_bearer_or_session(
    request: Request,
    authenticated: AuthenticatedContext = Depends(get_current_auth),
) -> AuthenticatedContext:
    if isinstance(authenticated, AuthenticatedSession):
        return _validate_csrf(request, authenticated)
    return authenticated


def _validate_csrf(
    request: Request, authenticated: AuthenticatedSession
) -> AuthenticatedSession:
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin is None:
        referer = request.headers.get("referer")
        parsed = urlsplit(referer) if referer else None
        origin = (
            f"{parsed.scheme}://{parsed.netloc}" if parsed and parsed.netloc else None
        )
    if origin not in settings.cors_origin_list:
        raise AppError("forbidden", "A valid request origin is required.", 403)
    token = request.headers.get("X-CSRF-Token")
    expected_token = derive_csrf_token(
        authenticated.session.token_hash,
        settings.session_secret.get_secret_value(),
    )
    is_derived_token = bool(token) and secrets_equal(token, expected_token)
    is_legacy_token = bool(token) and secrets_equal(
        hash_secret(token), authenticated.session.csrf_hash
    )
    if not is_derived_token and not is_legacy_token:
        raise AppError("forbidden", "A valid CSRF token is required.", 403)
    return authenticated
