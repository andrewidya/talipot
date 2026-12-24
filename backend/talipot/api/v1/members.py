from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.core.errors import AppError
from talipot.db.session import get_db
from talipot.schemas.generated.models import (
    Member,
    MemberList,
    Role,
    UpdateMemberRequest,
    UserSummary,
)
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.members import list_members, remove_member, update_member

router = APIRouter(prefix="/members", tags=["members"])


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
    remove_member(db, principal=authenticated.principal, user_id=member_id)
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
