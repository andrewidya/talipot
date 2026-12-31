from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.api.v1.auth import _auth_response
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter, LoginRateLimiter
from talipot.db.session import SessionLocal, get_db
from talipot.schemas.generated.models import (
    AcceptInvitationRequest,
    AuthResponse,
    CreatedInvitation,
    CreateInvitationRequest,
    InvitationPreview,
    ListInvitation,
    PasswordResetIssuanceRequest,
    PasswordResetIssuanceResponse,
    Role,
)
from talipot.schemas.generated.models import Invitation as InvitationSchema
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.invitations import (
    accept_invitation,
    create_invitation,
    list_invitations,
    preview_invitation,
    revoke_invitation,
)
from talipot.services.password_recovery import (
    issue_invitation_reset,
    require_console_reset_quota,
)

router = APIRouter(prefix="/invitations", tags=["invitations"])
settings = get_settings()
invitation_limiter = LoginRateLimiter(
    attempts=settings.invitation_rate_limit_attempts,
    window_seconds=settings.invitation_rate_limit_window_seconds,
)
password_reset_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.password_console_rate_limit_attempts,
    window_seconds=settings.password_console_rate_limit_window_seconds,
)


@router.get("/{identifier}", response_model=InvitationPreview)
def preview_endpoint(
    identifier: str, db: Session = Depends(get_db)
) -> InvitationPreview:
    details = preview_invitation(db, identifier)
    invitation = details.invitation
    return InvitationPreview(
        workspace={
            "id": details.tenant.id,
            "name": details.tenant.name,
            "slug": details.tenant.slug,
        },
        email=invitation.email,
        role=Role(invitation.role),
        acl_roles=invitation.acl_roles,
        expires_at=invitation.expires_at,
    )


@router.post("/{token}/accept", response_model=AuthResponse)
def accept_endpoint(
    token: str,
    payload: AcceptInvitationRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    created = accept_invitation(
        db,
        token=token,
        email=str(payload.email),
        display_name=payload.display_name,
        password=payload.password,
        flow=payload.flow.value,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        settings=settings,
        limiter=invitation_limiter,
    )
    record_event(
        db,
        tenant_id=created.authenticated.tenant.id,
        actor_type="user",
        actor_id=str(created.authenticated.user.id),
        action="invite.accepted",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        resource_type="invitation",
        resource_id=str(created.authenticated.membership.id),
    )
    db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        created.session_token,
        max_age=settings.session_absolute_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )
    return _auth_response(created.authenticated)


@router.get("", response_model=ListInvitation)
def list_endpoint(
    limit: int = 20,
    cursor: str | None = None,
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> ListInvitation:
    invitations, next_cursor = list_invitations(
        db,
        principal=authenticated.principal,
        limit=min(max(limit, 1), 100),
        cursor=cursor,
    )
    return ListInvitation(
        items=[
            InvitationSchema(
                id=invitation.id,
                email=invitation.email,
                role=Role(invitation.role),
                acl_roles=invitation.acl_roles,
                expires_at=invitation.expires_at,
                created_at=invitation.created_at,
            )
            for invitation in invitations
        ],
        next_cursor=next_cursor,
    )


@router.post("", response_model=CreatedInvitation, status_code=201)
def create_endpoint(
    payload: CreateInvitationRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CreatedInvitation:
    created = create_invitation(
        db,
        principal=authenticated.principal,
        email=str(payload.email),
        role=payload.role.value,
        acl_roles=payload.acl_roles,
        created_by=authenticated.user.id,
        settings=settings,
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="invite.created",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="invitation",
        resource_id=str(created.invitation.id),
        metadata={"email": created.invitation.email, "role": created.invitation.role},
    )
    db.commit()
    invitation = created.invitation
    return CreatedInvitation(
        id=invitation.id,
        email=invitation.email,
        role=Role(invitation.role),
        acl_roles=invitation.acl_roles,
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
        invite_url=f"{settings.app_base_url.rstrip('/')}/invitations/{created.token}",
    )


@router.delete("/{identifier}", status_code=204)
def revoke_endpoint(
    identifier: str,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    try:
        invitation_id = UUID(identifier)
    except ValueError as error:
        raise AppError("not_found", "Invitation not found.", 404) from error
    revoke_invitation(
        db,
        principal=authenticated.principal,
        invitation_id=invitation_id,
        session_id=authenticated.session.id,
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="invite.revoked",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="invitation",
        resource_id=str(invitation_id),
    )
    db.commit()


@router.post(
    "/{identifier}",
    response_model=PasswordResetIssuanceResponse,
)
def issue_returning_member_reset_endpoint(
    identifier: str,
    payload: PasswordResetIssuanceRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> PasswordResetIssuanceResponse:
    try:
        require_console_reset_quota(
            db,
            password_reset_limiter,
            f"password-issuance-actor:{authenticated.user.id}",
        )
        # Persist the actor attempt even if issuance is denied in the next transaction.
        db.commit()
        try:
            invitation_id = UUID(identifier)
        except ValueError as error:
            raise AppError("not_found", "Invitation not found.", 404) from error
        issued = issue_invitation_reset(
            db,
            authenticated=authenticated,
            invitation_id=invitation_id,
            csrf_token=request.headers["X-CSRF-Token"],
            current_password=payload.current_password,
            settings=settings,
            limiter=password_reset_limiter,
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="password.reset_issued",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="invitation",
            resource_id=str(invitation_id),
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"issuance_path": "pending_invitation"},
        )
        db.commit()
    except AppError as error:
        _record_reset_denial(
            db,
            authenticated=authenticated,
            request=request,
            error=error,
        )
        raise

    return PasswordResetIssuanceResponse(
        reset_url=f"{settings.app_base_url.rstrip('/')}/reset-password#{issued.token}",
        expires_at=issued.reset.expires_at,
    )


def _record_reset_denial(
    db: Session,
    *,
    authenticated: AuthenticatedSession,
    request: Request,
    error: AppError,
) -> None:
    request.state.password_reset_denial_audited = True
    try:
        db.rollback()
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="password.reset_denied",
            result="denied",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"issuance_path": "pending_invitation", "code": error.code},
        )
        db.commit()
    except Exception:
        db.rollback()
