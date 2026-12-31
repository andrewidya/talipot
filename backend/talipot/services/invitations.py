from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.pagination import decode_cursor, encode_cursor
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.rbac import Principal, can_grant_role, require_role
from talipot.core.security import (
    generate_secret,
    hash_password,
    hash_secret,
    normalize_email,
    verify_password,
)
from talipot.models.acl_label import AclLabel
from talipot.models.invitation import Invitation
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.auth import (
    DUMMY_PASSWORD_HASH,
    CreatedSession,
    authorize_workspace_access_change,
    create_session,
)
from talipot.services.password_recovery import (
    invalidate_ineligible_console_resets,
    invalidate_invitation_resets,
)

invitation_rate_limiter = LoginRateLimiter()


@dataclass(frozen=True)
class CreatedInvitation:
    invitation: Invitation
    token: str


@dataclass(frozen=True)
class InvitationDetails:
    invitation: Invitation
    tenant: Tenant


def _validate_labels(db: Session, tenant_id: UUID, labels: list[str]) -> list[str]:
    normalized = sorted(
        {
            str(getattr(label, "root", label)).strip().lower()
            for label in labels
            if str(getattr(label, "root", label)).strip()
        }
    )
    if not normalized:
        raise AppError("validation_error", "At least one ACL label is required.", 422)
    existing = set(
        db.scalars(
            select(AclLabel.name).where(
                AclLabel.tenant_id == tenant_id,
                AclLabel.name.in_(normalized),
            )
        ).all()
    )
    missing = sorted(set(normalized) - existing)
    if missing:
        raise AppError(
            "acl_label_unknown",
            "One or more ACL labels do not exist.",
            422,
            details=[{"field": "acl_roles", "message": ", ".join(missing)}],
        )
    return normalized


def create_invitation(
    db: Session,
    *,
    principal: Principal,
    email: str,
    role: str,
    acl_roles: list[str],
    created_by: UUID,
    settings: Settings,
) -> CreatedInvitation:
    require_role(principal, "owner", "admin")
    if not can_grant_role(principal.role, role):
        raise AppError("forbidden", "You cannot grant that role.", 403)

    normalized_email = normalize_email(email)
    existing_member = db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == principal.tenant_id,
            User.email == normalized_email,
        )
    )
    if existing_member is not None:
        raise AppError("conflict", "That email is already a workspace member.", 409)

    pending = db.scalar(
        select(Invitation).where(
            Invitation.tenant_id == principal.tenant_id,
            Invitation.email == normalized_email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
    )
    if pending is not None:
        raise AppError("conflict", "A pending invitation already exists.", 409)

    normalized_labels = _validate_labels(db, principal.tenant_id, acl_roles)
    token = generate_secret()
    now = datetime.now(UTC)
    invitation = Invitation(
        tenant_id=principal.tenant_id,
        email=normalized_email,
        token_hash=hash_secret(token),
        role=role,
        acl_roles=normalized_labels,
        expires_at=now + timedelta(days=settings.invitation_expiry_days),
        created_by=created_by,
    )
    db.add(invitation)
    db.flush()
    return CreatedInvitation(invitation=invitation, token=token)


def preview_invitation(db: Session, token: str) -> InvitationDetails:
    invitation = db.scalar(
        select(Invitation).where(Invitation.token_hash == hash_secret(token))
    )
    if invitation is None or invitation.revoked_at is not None:
        raise AppError("not_found", "Invitation not found.", 404)
    if invitation.accepted_at is not None or invitation.expires_at <= datetime.now(UTC):
        raise AppError("invite_expired", "This invitation is no longer valid.", 410)
    tenant = db.get(Tenant, invitation.tenant_id)
    if tenant is None:
        raise AppError("not_found", "Invitation not found.", 404)
    return InvitationDetails(invitation=invitation, tenant=tenant)


def accept_invitation(
    db: Session,
    *,
    token: str,
    email: str,
    display_name: str | None,
    password: str,
    flow: str = "create_account",
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
    limiter: LoginRateLimiter | None = None,
) -> CreatedSession:
    active_limiter = limiter or invitation_rate_limiter
    normalized_email = normalize_email(email)
    keys = [
        f"ip:{ip or 'unknown'}",
        f"token:{hash_secret(token)}",
        f"email:{normalized_email}",
    ]
    retry_after = active_limiter.retry_after(keys)
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many invitation attempts. Try again later.",
            429,
            details=[
                {
                    "field": "retry_after",
                    "message": str(retry_after),
                }
            ],
        )

    try:
        invitation = db.scalar(
            select(Invitation).where(Invitation.token_hash == hash_secret(token))
        )
        if invitation is None or invitation.revoked_at is not None:
            raise AppError("not_found", "Invitation not found.", 404)
        db.execute(
            select(Tenant)
            .where(Tenant.id == invitation.tenant_id)
            .with_for_update(key_share=True)
        )
        invitation = db.scalar(
            select(Invitation)
            .where(Invitation.id == invitation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if invitation is None:
            raise AppError("not_found", "Invitation not found.", 404)
        now = datetime.now(UTC)
        if invitation.accepted_at is not None or invitation.expires_at <= now:
            raise AppError("invite_expired", "This invitation is no longer valid.", 410)
        if invitation.revoked_at is not None:
            raise AppError("not_found", "Invitation not found.", 404)
        if normalized_email != invitation.email:
            raise AppError("forbidden", "The invitation email does not match.", 403)
        if flow == "create_account" and len(password) < 12:
            raise AppError(
                "validation_error", "Password must be at least 12 characters.", 422
            )

        user = _resolve_acceptance_user(
            db,
            invitation=invitation,
            flow=flow,
            display_name=display_name,
            password=password,
        )

        membership = Membership(
            tenant_id=invitation.tenant_id,
            user_id=user.id,
            role=invitation.role,
            acl_roles=list(invitation.acl_roles),
        )
        db.add(membership)
        invitation.accepted_at = now
        db.flush()
        invalidate_invitation_resets(db, invitation_id=invitation.id)
        invalidate_ineligible_console_resets(db, tenant_id=invitation.tenant_id)
        db.flush()
        tenant = db.get(Tenant, invitation.tenant_id)
        if tenant is None:
            raise AppError("not_found", "Invitation not found.", 404)
        active_limiter.clear(keys)
        return create_session(
            db,
            user=user,
            tenant=tenant,
            membership=membership,
            ip=ip,
            user_agent=user_agent,
            settings=settings,
        )
    except AppError:
        active_limiter.record_failure(keys)
        raise


def _resolve_acceptance_user(
    db: Session,
    *,
    invitation: Invitation,
    flow: str,
    display_name: str | None,
    password: str,
) -> User:
    invalid = AppError(
        "invitation_credentials_invalid",
        "The invitation credentials are invalid.",
        403,
    )
    if flow not in {"create_account", "existing_account"}:
        raise invalid
    if flow == "create_account" and not display_name:
        raise invalid
    if flow == "existing_account" and display_name is not None:
        raise invalid

    user = db.scalar(
        select(User)
        .where(User.email == invitation.email)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if flow == "create_account":
        password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
        verify_password(password_hash, password)
        if user is not None:
            raise invalid
        user = User(
            email=invitation.email,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        return user

    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_matches = verify_password(password_hash, password)
    if user is None or not password_matches:
        raise invalid
    has_membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.tenant_id == invitation.tenant_id,
        )
    )
    if has_membership is not None:
        raise invalid
    return user


def revoke_invitation(
    db: Session,
    *,
    principal: Principal,
    invitation_id: UUID,
    session_id: UUID | None = None,
) -> None:
    actor_role = authorize_workspace_access_change(
        db, principal=principal, session_id=session_id
    )
    invitation = db.scalar(
        select(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.tenant_id == principal.tenant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if invitation is None:
        raise AppError("not_found", "Invitation not found.", 404)
    if not can_grant_role(actor_role, invitation.role):
        raise AppError("forbidden", "You cannot revoke that invitation.", 403)
    if invitation.accepted_at is not None:
        raise AppError("conflict", "Accepted invitations cannot be revoked.", 409)
    invitation.revoked_at = datetime.now(UTC)
    invalidate_invitation_resets(db, invitation_id=invitation.id)
    db.flush()


def list_invitations(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[Invitation], str | None]:
    require_role(principal, "owner", "admin")
    page_size = min(max(limit, 1), 100)
    query = select(Invitation).where(
        Invitation.tenant_id == principal.tenant_id,
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
    )
    if cursor:
        created_at, invitation_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Invitation.created_at < created_at,
                and_(
                    Invitation.created_at == created_at,
                    Invitation.id < invitation_id,
                ),
            )
        )
    invitations = list(
        db.scalars(
            query.order_by(Invitation.created_at.desc(), Invitation.id.desc()).limit(
                page_size + 1
            )
        ).all()
    )
    next_cursor = None
    if len(invitations) > page_size:
        invitations = invitations[:page_size]
        next_cursor = encode_cursor(invitations[-1].created_at, invitations[-1].id)
    return invitations, next_cursor
