from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from talipot.core.errors import AppError
from talipot.core.pagination import decode_cursor, encode_cursor
from talipot.core.rbac import (
    Principal,
    can_grant_role,
    can_manage_target,
    require_role,
)
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.services.auth import revoke_user_sessions
from talipot.services.invitations import _validate_labels


def list_members(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[Membership], str | None]:
    require_role(principal, "owner", "admin")
    page_size = min(max(limit, 1), 100)
    query = (
        select(Membership)
        .options(joinedload(Membership.user))
        .where(Membership.tenant_id == principal.tenant_id)
    )
    if cursor:
        created_at, membership_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Membership.created_at > created_at,
                and_(
                    Membership.created_at == created_at,
                    Membership.id > membership_id,
                ),
            )
        )
    memberships = list(
        db.scalars(
            query.order_by(Membership.created_at, Membership.id).limit(page_size + 1)
        ).all()
    )
    next_cursor = None
    if len(memberships) > page_size:
        memberships = memberships[:page_size]
        next_cursor = encode_cursor(memberships[-1].created_at, memberships[-1].id)
    return memberships, next_cursor


def update_member(
    db: Session,
    *,
    principal: Principal,
    user_id: UUID,
    role: str | None,
    acl_roles: list[str] | None,
) -> Membership:
    require_role(principal, "owner", "admin")
    db.execute(select(Tenant).where(Tenant.id == principal.tenant_id).with_for_update())
    membership = db.scalar(
        select(Membership)
        .options(joinedload(Membership.user))
        .where(
            Membership.tenant_id == principal.tenant_id,
            Membership.user_id == user_id,
        )
    )
    if membership is None:
        raise AppError("not_found", "Member not found.", 404)
    if not can_manage_target(principal.role, membership.role):
        raise AppError("forbidden", "You cannot manage that member.", 403)

    next_role = role or membership.role
    if role is not None and not can_grant_role(principal.role, next_role):
        raise AppError("forbidden", "You cannot grant that role.", 403)
    next_labels = (
        _validate_labels(db, principal.tenant_id, acl_roles)
        if acl_roles is not None
        else list(membership.acl_roles)
    )
    if next_role == "owner":
        raise AppError("forbidden", "Owner cannot be granted through role update.", 403)

    if membership.role == "owner" and next_role != "owner":
        owner_count = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.tenant_id == principal.tenant_id,
                Membership.role == "owner",
            )
        )
        if owner_count == 1:
            raise AppError("conflict", "The workspace must keep one owner.", 409)

    membership.role = next_role
    membership.acl_roles = next_labels
    revoke_user_sessions(db, tenant_id=principal.tenant_id, user_id=user_id)
    db.flush()
    return membership


def remove_member(db: Session, *, principal: Principal, user_id: UUID) -> None:
    require_role(principal, "owner", "admin")
    db.execute(select(Tenant).where(Tenant.id == principal.tenant_id).with_for_update())
    membership = db.scalar(
        select(Membership).where(
            Membership.tenant_id == principal.tenant_id,
            Membership.user_id == user_id,
        )
    )
    if membership is None:
        raise AppError("not_found", "Member not found.", 404)
    if not can_manage_target(principal.role, membership.role):
        raise AppError("forbidden", "You cannot manage that member.", 403)
    if membership.role == "owner":
        owner_count = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.tenant_id == principal.tenant_id,
                Membership.role == "owner",
            )
        )
        if owner_count == 1:
            raise AppError("conflict", "The workspace must keep one owner.", 409)
    db.delete(membership)
    revoke_user_sessions(db, tenant_id=principal.tenant_id, user_id=user_id)
    db.flush()
