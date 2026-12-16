from urllib.parse import urlsplit

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rbac import Principal
from app.core.security import hash_secret, secrets_equal
from app.db.session import get_db
from app.services.auth import AuthenticatedSession, get_authenticated_session


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedSession:
    token = request.cookies.get(get_settings().session_cookie_name)
    authenticated = get_authenticated_session(db, token)
    request.state.authenticated = authenticated
    request.state.db = db
    return authenticated


def get_current_principal(
    authenticated: AuthenticatedSession = Depends(get_current_auth),
) -> Principal:
    return authenticated.principal


def require_csrf(
    request: Request,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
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
    if not token or not secrets_equal(
        hash_secret(token), authenticated.session.csrf_hash
    ):
        raise AppError("forbidden", "A valid CSRF token is required.", 403)
    return authenticated
