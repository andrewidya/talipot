import base64
import binascii
import secrets
import string
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.acl_label import AclLabel
from talipot.models.api_key import ApiKey
from talipot.services.audit import record_event

API_KEY_PREFIX = "tlpt"
API_KEY_SCOPE_READ = "read"
API_KEY_SCOPE_INGEST = "ingest"
API_KEY_SCOPES = frozenset({API_KEY_SCOPE_READ, API_KEY_SCOPE_INGEST})
API_KEY_PREFIX_ALPHABET = string.ascii_letters + string.digits
_password_hasher = PasswordHasher()


@dataclass(frozen=True)
class ApiKeyCredentials:
    key: ApiKey
    token: str

    @property
    def principal(self) -> Principal:
        return Principal(
            user_id=None,
            tenant_id=self.key.tenant_id,
            role=None,
            acl_roles=tuple(self.key.acl_roles),
            auth_type="api_key",
            api_key_id=self.key.id,
            scopes=tuple(self.key.scopes),
        )


def generate_api_key() -> tuple[str, str, str]:
    prefix = "".join(secrets.choice(API_KEY_PREFIX_ALPHABET) for _ in range(10))
    secret = (
        base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    )
    token = f"{API_KEY_PREFIX}_{prefix}_{secret}"
    return token, prefix, _password_hasher.hash(token)


def parse_api_key(token: str) -> tuple[str, str]:
    parts = token.split("_", 2)
    if len(parts) != 3 or parts[0] != API_KEY_PREFIX:
        raise ValueError("invalid api key format")
    prefix, secret = parts[1], parts[2]
    if not 8 <= len(prefix) <= 12 or not prefix.isalnum() or not secret:
        raise ValueError("invalid api key format")
    try:
        decoded = base64.urlsafe_b64decode(secret + "=" * (-len(secret) % 4))
    except binascii.Error, ValueError:
        raise ValueError("invalid api key format") from None
    if len(decoded) != 32:
        raise ValueError("invalid api key format")
    return prefix, secret


def verify_api_key(
    db: Session,
    token: str,
    *,
    now: datetime | None = None,
    request_id: str = "req_unknown",
) -> ApiKeyCredentials:
    try:
        prefix, _ = parse_api_key(token)
    except ValueError as error:
        raise AppError("unauthenticated", "Authentication is required.", 401) from error

    key = db.scalar(select(ApiKey).where(ApiKey.prefix == prefix))
    if key is None:
        raise AppError("unauthenticated", "Authentication is required.", 401)
    try:
        _password_hasher.verify(key.secret_hash, token)
    except InvalidHashError, VerificationError, VerifyMismatchError:
        _record_auth_denial(db, key, request_id=request_id, code="invalid")
        raise AppError("unauthenticated", "Authentication is required.", 401) from None

    current = now or datetime.now(UTC)
    if key.revoked_at is not None:
        _record_auth_denial(db, key, request_id=request_id, code="revoked")
        raise AppError("unauthenticated", "Authentication is required.", 401)
    if key.expires_at is not None and current >= key.expires_at:
        _record_auth_denial(db, key, request_id=request_id, code="expired")
        raise AppError("unauthenticated", "Authentication is required.", 401)
    key.last_used_at = current
    db.flush()
    return ApiKeyCredentials(key=key, token=token)


def _record_auth_denial(
    db: Session, key: ApiKey, *, request_id: str, code: str
) -> None:
    try:
        db.rollback()
        record_event(
            db,
            tenant_id=key.tenant_id,
            actor_type="api_key",
            actor_id=str(key.id),
            action="api_key.authentication_denied",
            result="denied",
            request_id=request_id,
            resource_type="api_key",
            resource_id=str(key.id),
            metadata={"code": code},
        )
        db.commit()
    except Exception:
        db.rollback()


def require_api_key_scope(principal: Principal, scope: str) -> None:
    if not principal.is_api_key or not principal.has_scope(scope):
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )


def require_effective_read(principal: Principal) -> None:
    if principal.is_api_key and not principal.has_scope(API_KEY_SCOPE_READ):
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )


def validate_api_key_acl(
    db: Session, *, principal: Principal, acl_roles: list[str]
) -> list[str]:
    labels = sorted({label.strip().lower() for label in acl_roles})
    if not labels or len(labels) > 64 or any(len(label) > 64 for label in labels):
        raise AppError("validation_error", "At least one ACL label is required.", 422)
    if not set(labels).issubset(principal.acl_roles):
        raise AppError(
            "forbidden", "You cannot assign an ACL label you do not hold.", 403
        )
    known = set(
        db.scalars(
            select(AclLabel.name).where(
                AclLabel.tenant_id == principal.tenant_id,
                AclLabel.name.in_(labels),
            )
        ).all()
    )
    if known != set(labels):
        raise AppError("validation_error", "One or more ACL labels are unknown.", 422)
    return labels


def create_key(
    db: Session,
    *,
    principal: Principal,
    name: str,
    scopes: list[str],
    acl_roles: list[str],
    expires_at: datetime | None,
) -> tuple[ApiKey, str]:
    if principal.is_api_key or principal.role not in {"owner", "admin"}:
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )
    normalized_name = name.strip()
    requested_scopes = list(dict.fromkeys(scopes))
    if not normalized_name or len(normalized_name) > 120:
        raise AppError("validation_error", "API key name is invalid.", 422)
    if not requested_scopes or not set(requested_scopes).issubset(API_KEY_SCOPES):
        raise AppError("validation_error", "API key scopes are invalid.", 422)
    if expires_at is not None and expires_at <= datetime.now(UTC):
        raise AppError("validation_error", "API key expiry must be in the future.", 422)
    labels = validate_api_key_acl(db, principal=principal, acl_roles=acl_roles)
    token, prefix, secret_hash = generate_api_key()
    key = ApiKey(
        tenant_id=principal.tenant_id,
        name=normalized_name,
        prefix=prefix,
        secret_hash=secret_hash,
        scopes=requested_scopes,
        acl_roles=labels,
        expires_at=expires_at,
    )
    db.add(key)
    db.flush()
    return key, token


def list_keys(
    db: Session, *, tenant_id: UUID, limit: int, cursor: str | None
) -> tuple[list[ApiKey], str | None]:
    from talipot.core.pagination import decode_cursor, encode_cursor

    page_size = min(max(limit, 1), 100)
    query = select(ApiKey).where(ApiKey.tenant_id == tenant_id)
    if cursor:
        created_at, key_id = decode_cursor(cursor)
        query = query.where(
            (ApiKey.created_at > created_at)
            | ((ApiKey.created_at == created_at) & (ApiKey.id > key_id))
        )
    keys = list(
        db.scalars(
            query.order_by(ApiKey.created_at, ApiKey.id).limit(page_size + 1)
        ).all()
    )
    next_cursor = None
    if len(keys) > page_size:
        keys = keys[:page_size]
        next_cursor = encode_cursor(keys[-1].created_at, keys[-1].id)
    return keys, next_cursor


def revoke_key(db: Session, *, tenant_id: UUID, key_id: UUID) -> ApiKey:
    key = db.scalar(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.tenant_id == tenant_id)
    )
    if key is None:
        raise AppError("not_found", "API key not found.", 404)
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        db.flush()
    return key
