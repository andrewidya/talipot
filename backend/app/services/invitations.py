from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.rbac import Principal, can_grant_role, require_role
from app.core.security import (
    generate_secret,
    hash_password,
    hash_secret,
    normalize_email,
)
from app.models.acl_label import AclLabel
from app.models.invitation import Invitation
from app.models.membership import Membership
from app.models.tenant import Tenant
from app.models.user import User
from app.services.auth import CreatedSession, create_session


@dataclass(frozen=True)
class CreatedInvitation:
    invitation: Invitation
    token: str


@dataclass(frozen=True)
class InvitationDetails:
    invitation: Invitation
    tenant: Tenant


def _validate_labels(db: Session, tenant_id: UUID, labels: list[str]) -> list[str]:
    normalized = sorted({label.strip().lower() for label in labels if label.strip()})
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
    display_name: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
) -> CreatedSession:
    invitation = db.scalar(
        select(Invitation)
        .where(Invitation.token_hash == hash_secret(token))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if invitation is None or invitation.revoked_at is not None:
        raise AppError("not_found", "Invitation not found.", 404)
    if invitation.accepted_at is not None or invitation.expires_at <= now:
        raise AppError("invite_expired", "This invitation is no longer valid.", 410)
    if normalize_email(email) != invitation.email:
        raise AppError("forbidden", "The invitation email does not match.", 403)
    if len(password) < 12:
        raise AppError(
            "validation_error", "Password must be at least 12 characters.", 422
        )

    user = db.scalar(select(User).where(User.email == invitation.email))
    if user is None:
        user = User(
            email=invitation.email,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
    elif (
        db.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.tenant_id == invitation.tenant_id,
            )
        )
        is not None
    ):
        raise AppError(
            "conflict", "That email already has a workspace membership.", 409
        )
    else:
        user.display_name = display_name.strip()
        user.password_hash = hash_password(password)

    membership = Membership(
        tenant_id=invitation.tenant_id,
        user_id=user.id,
        role=invitation.role,
        acl_roles=list(invitation.acl_roles),
    )
    db.add(membership)
    invitation.accepted_at = now
    db.flush()
    tenant = db.get(Tenant, invitation.tenant_id)
    if tenant is None:
        raise AppError("not_found", "Invitation not found.", 404)
    return create_session(
        db,
        user=user,
        tenant=tenant,
        membership=membership,
        ip=ip,
        user_agent=user_agent,
        settings=settings,
    )


def revoke_invitation(
    db: Session, *, principal: Principal, invitation_id: UUID
) -> None:
    require_role(principal, "owner", "admin")
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.tenant_id == principal.tenant_id,
        )
    )
    if invitation is None:
        raise AppError("not_found", "Invitation not found.", 404)
    if not can_grant_role(principal.role, invitation.role):
        raise AppError("forbidden", "You cannot revoke that invitation.", 403)
    if invitation.accepted_at is not None:
        raise AppError("conflict", "Accepted invitations cannot be revoked.", 409)
    invitation.revoked_at = datetime.now(UTC)
    db.flush()


def list_invitations(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
) -> list[Invitation]:
    require_role(principal, "owner", "admin")
    return list(
        db.scalars(
            select(Invitation)
            .where(
                Invitation.tenant_id == principal.tenant_id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
            .order_by(Invitation.created_at.desc())
            .limit(limit)
        ).all()
    )
