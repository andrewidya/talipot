from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from talipot.core.config import Settings, get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import LoginRateLimiter
from talipot.core.rbac import Principal, require_role
from talipot.core.security import (
    derive_csrf_token,
    generate_secret,
    hash_password,
    hash_secret,
    normalize_email,
    verify_password,
)
from talipot.models.membership import Membership
from talipot.models.session import SessionRecord
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.api_keys import ApiKeyCredentials, verify_api_key

DUMMY_PASSWORD_HASH = hash_password("dummy-login-password-that-is-never-valid")


@dataclass(frozen=True)
class AuthenticatedSession:
    session: SessionRecord
    user: User
    tenant: Tenant
    membership: Membership

    @property
    def principal(self) -> Principal:
        return Principal(
            user_id=self.user.id,
            tenant_id=self.tenant.id,
            role=self.membership.role,
            acl_roles=tuple(self.membership.acl_roles),
            auth_type="session",
        )

    @property
    def actor_type(self) -> str:
        return "user"

    @property
    def actor_id(self) -> str:
        return str(self.user.id)


@dataclass(frozen=True)
class AuthenticatedApiKey:
    credentials: ApiKeyCredentials
    tenant: Tenant

    @property
    def principal(self) -> Principal:
        return self.credentials.principal

    @property
    def user(self) -> None:
        return None

    @property
    def membership(self) -> None:
        return None

    @property
    def session(self) -> None:
        return None

    @property
    def actor_type(self) -> str:
        return "api_key"

    @property
    def actor_id(self) -> str:
        return str(self.credentials.key.id)


@dataclass(frozen=True)
class CreatedSession:
    authenticated: AuthenticatedSession
    session_token: str
    csrf_token: str


def login(
    db: Session,
    *,
    email: str,
    password: str,
    ip: str,
    user_agent: str | None,
    existing_token: str | None,
    limiter: LoginRateLimiter,
    settings: Settings,
) -> CreatedSession:
    normalized_email = normalize_email(email)
    keys = [f"ip:{ip}", f"email:{normalized_email}"]
    retry_after = limiter.retry_after(keys)
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many sign-in attempts. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )

    user = db.scalar(
        select(User).where(User.email == normalized_email).with_for_update()
    )
    membership = None
    if user is not None:
        membership = db.scalar(
            select(Membership)
            .where(Membership.user_id == user.id)
            .order_by(Membership.created_at)
            .limit(1)
        )

    if user is None:
        verify_password(DUMMY_PASSWORD_HASH, password)
        limiter.record_failure(keys)
        raise AppError("unauthenticated", "Invalid email or password.", 401)
    if membership is None or not verify_password(user.password_hash, password):
        limiter.record_failure(keys)
        raise AppError("unauthenticated", "Invalid email or password.", 401)

    limiter.clear(keys)
    if existing_token:
        old_session = db.scalar(
            select(SessionRecord).where(
                SessionRecord.token_hash == hash_secret(existing_token)
            )
        )
        if old_session is not None:
            old_session.revoked_at = datetime.now(UTC)

    tenant = db.get(Tenant, membership.tenant_id)
    if tenant is None:
        raise AppError("unauthenticated", "Invalid email or password.", 401)

    return create_session(
        db,
        user=user,
        tenant=tenant,
        membership=membership,
        ip=ip,
        user_agent=user_agent,
        settings=settings,
    )


def create_session(
    db: Session,
    *,
    user: User,
    tenant: Tenant,
    membership: Membership,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
) -> CreatedSession:
    now = datetime.now(UTC)
    normalized_ip = None
    if ip:
        try:
            normalized_ip = str(ip_address(ip))
        except ValueError:
            normalized_ip = None
    session_token = generate_secret()
    session_token_hash = hash_secret(session_token)
    csrf_token = derive_csrf_token(
        session_token_hash,
        settings.session_secret.get_secret_value(),
    )
    session = SessionRecord(
        user_id=user.id,
        tenant_id=tenant.id,
        token_hash=hash_secret(session_token),
        csrf_hash=hash_secret(csrf_token),
        last_seen_at=now,
        idle_expires_at=now + timedelta(hours=settings.session_idle_hours),
        absolute_expires_at=now + timedelta(days=settings.session_absolute_days),
        ip=normalized_ip,
        user_agent=user_agent,
    )
    db.add(session)
    db.flush()
    return CreatedSession(
        authenticated=AuthenticatedSession(
            session=session,
            user=user,
            tenant=tenant,
            membership=membership,
        ),
        session_token=session_token,
        csrf_token=csrf_token,
    )


def get_authenticated_session(
    db: Session,
    token: str | None,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> AuthenticatedSession:
    if not token:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    session = db.scalar(
        select(SessionRecord).where(
            SessionRecord.token_hash == hash_secret(token),
            SessionRecord.revoked_at.is_(None),
        )
    )
    if session is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)

    current = now or datetime.now(UTC)
    session_settings = settings or get_settings()
    if current >= session.absolute_expires_at or current >= session.idle_expires_at:
        session.revoked_at = current
        db.flush()
        raise AppError("unauthenticated", "Your session has expired.", 401)

    heartbeat = timedelta(minutes=session_settings.session_heartbeat_minutes)
    if current - session.last_seen_at >= heartbeat:
        session.last_seen_at = current
        session.idle_expires_at = current + timedelta(
            hours=session_settings.session_idle_hours
        )
        db.commit()
    user = db.get(User, session.user_id)
    tenant = db.get(Tenant, session.tenant_id)
    membership = db.scalar(
        select(Membership).where(
            Membership.tenant_id == session.tenant_id,
            Membership.user_id == session.user_id,
        )
    )
    if user is None or tenant is None or membership is None:
        session.revoked_at = current
        db.flush()
        raise AppError("unauthenticated", "Authentication is required.", 401)

    return AuthenticatedSession(
        session=session,
        user=user,
        tenant=tenant,
        membership=membership,
    )


def get_authenticated_api_key(
    db: Session, authorization: str | None, *, request_id: str = "req_unknown"
) -> AuthenticatedApiKey:
    if not authorization:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token.strip():
        raise AppError("unauthenticated", "Authentication is required.", 401)
    credentials = verify_api_key(db, token.strip(), request_id=request_id)
    tenant = db.get(Tenant, credentials.key.tenant_id)
    if tenant is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    db.commit()
    return AuthenticatedApiKey(credentials=credentials, tenant=tenant)


def authorize_workspace_access_change(
    db: Session,
    *,
    principal: Principal,
    session_id: UUID | None,
    target_user_id: UUID | None = None,
) -> str:
    require_role(principal, "owner", "admin")
    actor_id = principal.user_id
    if actor_id is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    tenant_id = principal.tenant_id
    db.execute(
        select(Tenant).where(Tenant.id == tenant_id).with_for_update(key_share=True)
    )
    account_ids = {actor_id}
    if target_user_id is not None:
        account_ids.add(target_user_id)
    # Match credential mutations: lock accounts in ID order before session rows.
    db.execute(
        select(User.id)
        .join(Membership, Membership.user_id == User.id)
        .where(User.id.in_(account_ids), Membership.tenant_id == tenant_id)
        .order_by(User.id)
        .with_for_update(of=User)
    )
    if session_id is not None:
        _recheck_workspace_session(
            db, session_id=session_id, tenant_id=tenant_id, actor_id=actor_id
        )
    actor_role = db.scalar(
        select(Membership.role).where(
            Membership.tenant_id == tenant_id, Membership.user_id == actor_id
        )
    )
    if actor_role not in {"owner", "admin"}:
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )
    return actor_role


def _recheck_workspace_session(
    db: Session, *, session_id: UUID, tenant_id: UUID, actor_id: UUID
) -> None:
    session = db.scalar(
        select(SessionRecord)
        .where(
            SessionRecord.id == session_id,
            SessionRecord.tenant_id == tenant_id,
            SessionRecord.user_id == actor_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = datetime.now(UTC)
    if (
        session is None
        or session.revoked_at is not None
        or now >= session.absolute_expires_at
        or now >= session.idle_expires_at
    ):
        raise AppError("unauthenticated", "Authentication is required.", 401)


def get_csrf_token(authenticated: AuthenticatedSession) -> str:
    settings = get_settings()
    return derive_csrf_token(
        authenticated.session.token_hash,
        settings.session_secret.get_secret_value(),
    )


def logout(db: Session, authenticated: AuthenticatedSession) -> None:
    authenticated.session.revoked_at = datetime.now(UTC)
    db.flush()


def revoke_user_sessions(db: Session, *, tenant_id: UUID, user_id: UUID) -> None:
    db.execute(
        update(SessionRecord)
        .where(
            SessionRecord.tenant_id == tenant_id,
            SessionRecord.user_id == user_id,
            SessionRecord.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


def revoke_all_user_sessions(db: Session, *, user_id: UUID) -> None:
    db.execute(
        update(SessionRecord)
        .where(
            SessionRecord.user_id == user_id,
            SessionRecord.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
