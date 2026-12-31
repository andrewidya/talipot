from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter, LoginRateLimiter
from talipot.core.security import normalize_email
from talipot.db.session import SessionLocal, get_db
from talipot.models.membership import Membership
from talipot.models.user import User
from talipot.schemas.generated.models import (
    AuthResponse,
    CsrfResponse,
    LoginRequest,
    PasswordChangeRequest,
    Role,
    SessionContext,
    UserSummary,
    WorkspaceSummary,
)
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession, get_csrf_token, login, logout
from talipot.services.password_recovery import change_password

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
login_limiter = LoginRateLimiter(
    attempts=settings.login_rate_limit_attempts,
    window_seconds=settings.login_rate_limit_window_seconds,
)
password_console_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.password_console_rate_limit_attempts,
    window_seconds=settings.password_console_rate_limit_window_seconds,
)


def _user_summary(authenticated: AuthenticatedSession) -> UserSummary:
    return UserSummary(
        id=authenticated.user.id,
        email=authenticated.user.email,
        display_name=authenticated.user.display_name,
    )


def _workspace_summary(authenticated: AuthenticatedSession) -> WorkspaceSummary:
    return WorkspaceSummary(
        id=authenticated.tenant.id,
        name=authenticated.tenant.name,
        slug=authenticated.tenant.slug,
    )


def _auth_response(authenticated: AuthenticatedSession) -> AuthResponse:
    return AuthResponse(
        user=_user_summary(authenticated),
        workspace=_workspace_summary(authenticated),
        role=Role(authenticated.membership.role),
        acl_roles=authenticated.membership.acl_roles,
    )


@router.post("/login", response_model=AuthResponse)
def login_endpoint(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    try:
        created = login(
            db,
            email=str(payload.email),
            password=payload.password,
            ip=request.client.host if request.client else "unknown",
            user_agent=request.headers.get("user-agent"),
            existing_token=request.cookies.get(settings.session_cookie_name),
            limiter=login_limiter,
            settings=settings,
        )
    except AppError:
        user = db.scalar(
            select(User).where(User.email == normalize_email(str(payload.email)))
        )
        membership = None
        if user is not None:
            membership = db.scalar(
                select(Membership).where(Membership.user_id == user.id)
            )
        record_event(
            db,
            tenant_id=membership.tenant_id if membership else None,
            actor_type="user" if user else "anonymous",
            actor_id=str(user.id) if user else normalize_email(str(payload.email)),
            action="auth.login_failed",
            result="denied",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        db.commit()
        raise
    record_event(
        db,
        tenant_id=created.authenticated.tenant.id,
        actor_type="user",
        actor_id=str(created.authenticated.user.id),
        action="auth.login_succeeded",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        created.session_token,
        max_age=int(timedelta(days=settings.session_absolute_days).total_seconds()),
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )
    return _auth_response(created.authenticated)


@router.post("/logout", status_code=204)
def logout_endpoint(
    request: Request,
    response: Response,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    logout(db, authenticated)
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="auth.logout",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.get("/session", response_model=SessionContext)
def session_endpoint(
    authenticated: AuthenticatedSession = Depends(get_current_session),
) -> SessionContext:
    return SessionContext(
        user=_user_summary(authenticated),
        workspace=_workspace_summary(authenticated),
        role=Role(authenticated.membership.role),
        acl_roles=authenticated.membership.acl_roles,
    )


@router.get("/csrf", response_model=CsrfResponse)
def csrf_endpoint(
    authenticated: AuthenticatedSession = Depends(get_current_session),
) -> CsrfResponse:
    return CsrfResponse(csrf_token=get_csrf_token(authenticated))


@router.post("/password", status_code=204)
def change_password_endpoint(
    payload: PasswordChangeRequest,
    request: Request,
    response: Response,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    retry_after = password_console_limiter.consume(
        [
            f"password-change-user:{authenticated.user.id}",
            "password-change-ip:"
            f"{request.client.host if request.client else 'unknown'}",
        ]
    )
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many password attempts. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )
    change_password(
        db,
        authenticated=authenticated,
        csrf_token=request.headers["X-CSRF-Token"],
        current_password=payload.current_password,
        new_password=payload.new_password,
        settings=settings,
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
