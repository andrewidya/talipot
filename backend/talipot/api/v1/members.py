from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.db.session import SessionLocal, get_db
from talipot.schemas.generated.models import (
    Member,
    MemberList,
    PasswordResetIssuanceRequest,
    PasswordResetIssuanceResponse,
    Role,
    UpdateMemberRequest,
    UserSummary,
)
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.members import list_members, remove_member, update_member
from talipot.services.password_recovery import (
    issue_member_reset,
    require_console_reset_quota,
)

router = APIRouter(prefix="/members", tags=["members"])
settings = get_settings()
password_reset_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.password_console_rate_limit_attempts,
    window_seconds=settings.password_console_rate_limit_window_seconds,
)


def _member_schema(membership) -> Member:
    return Member(
        user=UserSummary(
            id=membership.user.id,
            email=membership.user.email,
            display_name=membership.user.display_name,
        ),
        role=Role(membership.role),
        acl_roles=membership.acl_roles,
        created_at=membership.created_at,
        last_active_at=None,
    )


@router.get("", response_model=MemberList)
def list_endpoint(
    limit: int = 20,
    cursor: str | None = None,
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> MemberList:
    memberships, next_cursor = list_members(
        db,
        principal=authenticated.principal,
        limit=min(max(limit, 1), 100),
        cursor=cursor,
    )
    return MemberList(
        items=[_member_schema(item) for item in memberships], next_cursor=next_cursor
    )


@router.patch("/{user_id}", response_model=Member)
def update_endpoint(
    user_id: str,
    payload: UpdateMemberRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Member:
    try:
        member_id = UUID(user_id)
    except ValueError as error:
        raise AppError("validation_error", "Member ID is invalid.", 422) from error
    membership = update_member(
        db,
        principal=authenticated.principal,
        user_id=member_id,
        role=payload.role.value if payload.role is not None else None,
        acl_roles=payload.acl_roles,
        session_id=authenticated.session.id,
    )
    normalized_acl_roles = (
        [str(getattr(label, "root", label)) for label in payload.acl_roles]
        if payload.acl_roles is not None
        else None
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action=(
            "member.access_changed"
            if payload.role is not None and payload.acl_roles is not None
            else "member.role_changed"
            if payload.role is not None
            else "member.acl_changed"
        ),
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="user",
        resource_id=user_id,
        metadata={
            "role": payload.role.value if payload.role else None,
            "acl_roles": normalized_acl_roles,
        },
    )
    db.commit()
    return _member_schema(membership)


@router.delete("/{user_id}", status_code=204)
def remove_endpoint(
    user_id: str,
    response: Response,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    try:
        member_id = UUID(user_id)
    except ValueError as error:
        raise AppError("validation_error", "Member ID is invalid.", 422) from error
    remove_member(
        db,
        principal=authenticated.principal,
        user_id=member_id,
        session_id=authenticated.session.id,
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="member.removed",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="user",
        resource_id=user_id,
    )
    db.commit()


@router.post(
    "/{user_id}/password-reset",
    response_model=PasswordResetIssuanceResponse,
)
def issue_password_reset_endpoint(
    user_id: str,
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
            target_user_id = UUID(user_id)
        except ValueError as error:
            raise AppError("not_found", "Member not found.", 404) from error
        issued = issue_member_reset(
            db,
            authenticated=authenticated,
            target_user_id=target_user_id,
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
            resource_type="user",
            resource_id=str(target_user_id),
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"issuance_path": "members"},
        )
        db.commit()
    except AppError as error:
        _record_reset_denial(
            db,
            authenticated=authenticated,
            request=request,
            issuance_path="members",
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
    issuance_path: str,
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
            metadata={"issuance_path": issuance_path, "code": error.code},
        )
        db.commit()
    except Exception:
        db.rollback()
