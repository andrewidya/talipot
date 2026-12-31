from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from talipot.core.config import Settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.rbac import can_grant_role, require_role
from talipot.core.security import (
    derive_csrf_token,
    generate_secret,
    hash_secret,
    normalize_email,
    secrets_equal,
    verify_password,
)
from talipot.models.invitation import Invitation
from talipot.models.member_removal import MemberRemoval
from talipot.models.membership import Membership
from talipot.models.password_reset import PasswordReset
from talipot.models.session import SessionRecord
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession, revoke_all_user_sessions

RESET_LIFETIME = timedelta(minutes=15)
INVALID_RESET_MESSAGE = "This reset link is invalid or expired."


@dataclass(frozen=True)
class IssuedPasswordReset:
    token: str
    reset: PasswordReset


def require_console_reset_quota(
    db: Session, limiter: DatabaseRateLimiter, key: str
) -> None:
    retry_after = limiter.consume_in_transaction(db, [key])
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many password reset attempts. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )


def change_password(
    db: Session,
    *,
    authenticated: AuthenticatedSession,
    csrf_token: str,
    current_password: str,
    new_password: str,
    settings: Settings,
    request_id: str,
    ip: str | None,
    user_agent: str | None,
) -> None:
    user, session = _lock_credential_context(
        db, user_id=authenticated.user.id, session_id=authenticated.session.id
    )
    _validate_session_proof(
        session,
        csrf_token=csrf_token,
        current_password=current_password,
        user=user,
        settings=settings,
    )
    _reject_password_reuse(user.password_hash, new_password)
    user.password_hash = _hash_new_password(new_password)
    _invalidate_account_resets(db, user.id)
    revoke_all_user_sessions(db, user_id=user.id)
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(user.id),
        action="password.changed",
        result="ok",
        request_id=request_id,
        ip=ip,
        user_agent=user_agent,
    )


def issue_member_reset(
    db: Session,
    *,
    authenticated: AuthenticatedSession,
    target_user_id: UUID,
    csrf_token: str,
    current_password: str,
    settings: Settings,
    limiter: DatabaseRateLimiter,
) -> IssuedPasswordReset:
    require_role(authenticated.principal, "owner", "admin")
    db.execute(
        select(Tenant)
        .where(Tenant.id == authenticated.tenant.id)
        .with_for_update(key_share=True)
    )
    membership = db.scalar(
        select(Membership)
        .options(joinedload(Membership.user))
        .where(
            Membership.tenant_id == authenticated.tenant.id,
            Membership.user_id == target_user_id,
        )
        .execution_options(populate_existing=True)
    )
    if membership is None:
        raise AppError("not_found", "Member not found.", 404)
    if target_user_id == authenticated.user.id or not can_grant_role(
        authenticated.membership.role, membership.role
    ):
        raise AppError("forbidden", "You cannot issue a reset for that member.", 403)
    issuer, target, _session = _lock_issuance_context(
        db,
        issuer_user_id=authenticated.user.id,
        target_user_id=target_user_id,
        session_id=authenticated.session.id,
        csrf_token=csrf_token,
        current_password=current_password,
        settings=settings,
    )
    membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == authenticated.tenant.id,
            Membership.user_id == target.id,
        )
        .execution_options(populate_existing=True)
    )
    issuer_membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == authenticated.tenant.id,
            Membership.user_id == issuer.id,
        )
        .execution_options(populate_existing=True)
    )
    if (
        membership is None
        or issuer_membership is None
        or issuer_membership.role not in {"owner", "admin"}
        or not can_grant_role(issuer_membership.role, membership.role)
    ):
        raise AppError("forbidden", "You cannot issue a reset for that member.", 403)
    require_console_reset_quota(
        db, limiter, f"password-issuance-target:{membership.tenant_id}:{target.id}"
    )
    return _issue_reset(
        db,
        user=target,
        tenant_id=authenticated.tenant.id,
        issuer=issuer,
        issuer_role=issuer_membership.role,
        target_role=membership.role,
        issuance_path="members",
        source_invitation=None,
        settings=settings,
    )


def issue_invitation_reset(
    db: Session,
    *,
    authenticated: AuthenticatedSession,
    invitation_id: UUID,
    csrf_token: str,
    current_password: str,
    settings: Settings,
    limiter: DatabaseRateLimiter,
) -> IssuedPasswordReset:
    require_role(authenticated.principal, "owner")
    db.execute(
        select(Tenant)
        .where(Tenant.id == authenticated.tenant.id)
        .with_for_update(key_share=True)
    )
    invitation = db.scalar(
        select(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.tenant_id == authenticated.tenant.id,
        )
        .execution_options(populate_existing=True)
    )
    if invitation is None:
        raise AppError("not_found", "Invitation not found.", 404)
    now = datetime.now(UTC)
    if (
        invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= now
    ):
        raise AppError("not_found", "Invitation not found.", 404)
    target = db.scalar(select(User).where(User.email == invitation.email))
    if target is None:
        raise AppError(
            "forbidden", "That invitation is not eligible for recovery.", 403
        )
    membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == authenticated.tenant.id,
            Membership.user_id == target.id,
        )
        .execution_options(populate_existing=True)
    )
    evidence = db.scalar(
        select(MemberRemoval)
        .where(
            MemberRemoval.tenant_id == authenticated.tenant.id,
            MemberRemoval.user_id == target.id,
        )
        .execution_options(populate_existing=True)
    )
    if membership is not None or evidence is None or evidence.role == "owner":
        raise AppError(
            "forbidden", "That invitation is not eligible for recovery.", 403
        )
    issuer, locked_target, _session = _lock_issuance_context(
        db,
        issuer_user_id=authenticated.user.id,
        target_user_id=target.id,
        session_id=authenticated.session.id,
        csrf_token=csrf_token,
        current_password=current_password,
        settings=settings,
    )
    invitation = db.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    issuer_membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == authenticated.tenant.id,
            Membership.user_id == issuer.id,
        )
        .execution_options(populate_existing=True)
    )
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= datetime.now(UTC)
    ):
        raise AppError("not_found", "Invitation not found.", 404)
    if issuer_membership is None or issuer_membership.role != "owner":
        raise AppError(
            "forbidden", "You cannot issue a reset for that invitation.", 403
        )
    require_console_reset_quota(
        db,
        limiter,
        f"password-issuance-invitation:{invitation.tenant_id}:{invitation.id}",
    )
    return _issue_reset(
        db,
        user=locked_target,
        tenant_id=authenticated.tenant.id,
        issuer=issuer,
        issuer_role=issuer_membership.role,
        target_role=evidence.role,
        issuance_path="pending_invitation",
        source_invitation=invitation,
        settings=settings,
    )


def issue_cli_reset(
    db: Session,
    *,
    email: str,
    settings: Settings,
    operator_id: str,
) -> IssuedPasswordReset:
    user = db.scalar(
        select(User)
        .where(User.email == normalize_email(email))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise AppError("not_found", "Account not found.", 404)
    membership = db.scalar(
        select(Membership)
        .where(Membership.user_id == user.id)
        .order_by(Membership.created_at)
    )
    tenant_id = membership.tenant_id if membership is not None else None
    now = datetime.now(UTC)
    old_resets = db.scalars(
        select(PasswordReset)
        .where(
            PasswordReset.user_id == user.id,
            PasswordReset.consumed_at.is_(None),
            PasswordReset.revoked_at.is_(None),
            PasswordReset.superseded_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for old_reset in old_resets:
        old_reset.superseded_at = now
    token = generate_secret()
    reset = PasswordReset(
        user_id=user.id,
        tenant_id=tenant_id,
        token_hash=hash_secret(token),
        issuance_path="cli",
        target_role=membership.role if membership is not None else None,
        issued_at=now,
        expires_at=now + RESET_LIFETIME,
    )
    db.add(reset)
    db.flush()
    record_event(
        db,
        tenant_id=tenant_id,
        actor_type="infrastructure_operator",
        actor_id=operator_id,
        action="password.reset_issued",
        result="ok",
        request_id="cli",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"issuance_path": "cli"},
    )
    return IssuedPasswordReset(token=token, reset=reset)


def confirm_password_reset(
    db: Session,
    *,
    token: str,
    new_password: str,
    request_id: str,
    ip: str | None,
    user_agent: str | None,
) -> None:
    reset = db.scalar(
        select(PasswordReset)
        .where(PasswordReset.token_hash == hash_secret(token))
        .execution_options(populate_existing=True)
    )
    if reset is None:
        raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    tenant = None
    if reset.tenant_id is not None:
        tenant = db.scalar(
            select(Tenant)
            .where(Tenant.id == reset.tenant_id)
            .with_for_update(key_share=True)
        )
        if tenant is None:
            raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    user = db.scalar(
        select(User)
        .where(User.id == reset.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    reset = db.scalar(
        select(PasswordReset)
        .where(PasswordReset.token_hash == hash_secret(token))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = datetime.now(UTC)
    if reset is None or _reset_is_unusable(reset, now):
        raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    if not _console_reset_is_eligible(db, reset=reset, user=user):
        raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    if reset.source_invitation_id is not None:
        invitation = db.scalar(
            select(Invitation)
            .where(Invitation.id == reset.source_invitation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            invitation is None
            or invitation.accepted_at is not None
            or invitation.revoked_at is not None
            or invitation.expires_at <= now
        ):
            raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    elif reset.issuance_path == "pending_invitation":
        raise AppError("invalid_reset_link", INVALID_RESET_MESSAGE, 400)
    _reject_password_reuse(user.password_hash, new_password)
    reset.consumed_at = now
    user.password_hash = _hash_new_password(new_password)
    revoke_all_user_sessions(db, user_id=user.id)
    record_event(
        db,
        tenant_id=reset.tenant_id,
        actor_type="user",
        actor_id=str(user.id),
        action="password.reset_confirmed",
        result="ok",
        request_id=request_id,
        ip=ip,
        user_agent=user_agent,
    )


def _issue_reset(
    db: Session,
    *,
    user: User,
    tenant_id: UUID,
    issuer: User,
    issuer_role: str,
    issuance_path: str,
    source_invitation: Invitation | None,
    target_role: str,
    settings: Settings,
) -> IssuedPasswordReset:
    now = datetime.now(UTC)
    old_resets = db.scalars(
        select(PasswordReset)
        .where(
            PasswordReset.user_id == user.id,
            PasswordReset.consumed_at.is_(None),
            PasswordReset.revoked_at.is_(None),
            PasswordReset.superseded_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for old_reset in old_resets:
        old_reset.superseded_at = now
    token = generate_secret()
    reset = PasswordReset(
        user_id=user.id,
        tenant_id=tenant_id,
        issuer_user_id=None if issuance_path == "cli" else issuer.id,
        source_invitation_id=source_invitation.id if source_invitation else None,
        token_hash=hash_secret(token),
        issuance_path=issuance_path,
        issuer_role=None if issuance_path == "cli" else issuer_role,
        target_role=target_role,
        issued_at=now,
        expires_at=now + RESET_LIFETIME,
    )
    db.add(reset)
    db.flush()
    return IssuedPasswordReset(token=token, reset=reset)


def _lock_credential_context(
    db: Session, *, user_id: UUID, session_id: UUID
) -> tuple[User, SessionRecord]:
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    session = db.scalar(
        select(SessionRecord)
        .where(SessionRecord.id == session_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or session is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    return user, session


def _lock_issuance_context(
    db: Session,
    *,
    issuer_user_id: UUID,
    target_user_id: UUID,
    session_id: UUID,
    csrf_token: str,
    current_password: str,
    settings: Settings,
) -> tuple[User, User, SessionRecord]:
    users = list(
        db.scalars(
            select(User)
            .where(User.id.in_({issuer_user_id, target_user_id}))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    by_id = {user.id: user for user in users}
    issuer = by_id.get(issuer_user_id)
    target = by_id.get(target_user_id)
    session = db.scalar(
        select(SessionRecord)
        .where(SessionRecord.id == session_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if issuer is None or target is None or session is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    _validate_session_proof(
        session,
        csrf_token=csrf_token,
        current_password=current_password,
        user=issuer,
        settings=settings,
    )
    return issuer, target, session


def _validate_session_proof(
    session: SessionRecord,
    *,
    csrf_token: str,
    current_password: str,
    user: User,
    settings: Settings,
) -> None:
    now = datetime.now(UTC)
    if (
        session.revoked_at is not None
        or now >= session.absolute_expires_at
        or now >= session.idle_expires_at
    ):
        raise AppError("unauthenticated", "Authentication is required.", 401)
    expected_csrf = derive_csrf_token(
        session.token_hash, settings.session_secret.get_secret_value()
    )
    if not secrets_equal(csrf_token, expected_csrf) and not secrets_equal(
        hash_secret(csrf_token), session.csrf_hash
    ):
        raise AppError("forbidden", "A valid CSRF token is required.", 403)
    if not verify_password(user.password_hash, current_password):
        raise AppError("forbidden", "Current password is incorrect.", 403)


def _reject_password_reuse(current_hash: str, new_password: str) -> None:
    if verify_password(current_hash, new_password):
        raise AppError(
            "password_policy",
            "The new password must differ from the current password.",
            422,
        )


def _hash_new_password(password: str) -> str:
    from talipot.core.security import hash_password

    return hash_password(password)


def _invalidate_account_resets(db: Session, user_id: UUID) -> None:
    db.execute(
        update(PasswordReset)
        .where(
            PasswordReset.user_id == user_id,
            PasswordReset.consumed_at.is_(None),
            PasswordReset.revoked_at.is_(None),
            PasswordReset.superseded_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


def _reset_is_unusable(reset: PasswordReset, now: datetime) -> bool:
    return (
        reset.consumed_at is not None
        or reset.revoked_at is not None
        or reset.superseded_at is not None
        or now >= reset.expires_at
    )


def _console_reset_is_eligible(
    db: Session, *, reset: PasswordReset, user: User
) -> bool:
    if reset.issuance_path == "cli":
        return True
    if reset.tenant_id is None or reset.issuer_user_id is None:
        return False
    if (
        reset.issuance_path == "pending_invitation"
        and reset.source_invitation_id is None
    ):
        return False
    target_membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == reset.tenant_id,
            Membership.user_id == user.id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    issuer_membership = db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == reset.tenant_id,
            Membership.user_id == reset.issuer_user_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if reset.issuance_path == "members":
        return (
            target_membership is not None
            and issuer_membership is not None
            and issuer_membership.role in {"owner", "admin"}
            and user.id != reset.issuer_user_id
            and can_grant_role(issuer_membership.role, target_membership.role)
        )
    if reset.issuance_path == "pending_invitation":
        return (
            issuer_membership is not None
            and issuer_membership.role == "owner"
            and target_membership is None
        )
    return False


def invalidate_ineligible_console_resets(db: Session, *, tenant_id: UUID) -> None:
    now = datetime.now(UTC)
    resets = db.scalars(
        select(PasswordReset)
        .where(
            PasswordReset.tenant_id == tenant_id,
            PasswordReset.issuance_path.in_(("members", "pending_invitation")),
            PasswordReset.consumed_at.is_(None),
            PasswordReset.revoked_at.is_(None),
            PasswordReset.superseded_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for reset in resets:
        target = db.scalar(
            select(User)
            .where(User.id == reset.user_id)
            .execution_options(populate_existing=True)
        )
        if target is None or not _console_reset_is_eligible(
            db, reset=reset, user=target
        ):
            reset.revoked_at = now


def invalidate_invitation_resets(db: Session, *, invitation_id: UUID) -> None:
    db.execute(
        update(PasswordReset)
        .where(
            PasswordReset.source_invitation_id == invitation_id,
            PasswordReset.issuance_path == "pending_invitation",
            PasswordReset.consumed_at.is_(None),
            PasswordReset.revoked_at.is_(None),
            PasswordReset.superseded_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
