import base64
import binascii
import json
import logging
from datetime import datetime
from ipaddress import ip_address
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from talipot.core.errors import AppError
from talipot.core.rbac import Principal, require_role
from talipot.models.audit_event import AuditEvent

logger = logging.getLogger("talipot.audit")

SENSITIVE_KEYS = {
    "authorization",
    "authorization_header",
    "api_key",
    "api_key_secret",
    "csrf",
    "csrf_token",
    "document_content",
    "invite_token",
    "password",
    "password_hash",
    "refresh_token",
    "secret",
    "session",
    "session_token",
    "storage_key",
    "storage_path",
    "token",
}

_BOUNDED_AUDIT_METADATA_KEYS = {
    "chunk.accessed": {"count"},
    "chunk.access_denied": {"count"},
    "document.retry": {"attempt_count"},
    "document.reindex": {"attempt_count"},
    "document.ingestion_ready": {"attempt_count", "failure_code"},
    "document.ingestion_retry": {"attempt_count", "failure_code"},
    "document.ingestion_failed": {"attempt_count", "failure_code"},
}


def redact_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if key.lower() in SENSITIVE_KEYS
            else redact_metadata(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_metadata(item) for item in value]
    return value


def _bounded_audit_metadata(action: str, metadata: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = _BOUNDED_AUDIT_METADATA_KEYS.get(action)
    if allowed_keys is None:
        return redact_metadata(metadata)

    bounded: dict[str, Any] = {}
    for key in allowed_keys:
        value = metadata.get(key)
        if key == "count" or key == "attempt_count":
            if (
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value <= 100_000
            ):
                bounded[key] = value
        elif key == "failure_code" and isinstance(value, str) and 0 < len(value) <= 64:
            bounded[key] = value
    return bounded


def record_event(
    db: Session,
    *,
    tenant_id: UUID | None,
    actor_type: str,
    actor_id: str,
    action: str,
    result: str,
    request_id: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    normalized_ip = None
    if ip:
        try:
            normalized_ip = str(ip_address(ip))
        except ValueError:
            normalized_ip = None
    event = AuditEvent(
        tenant_id=tenant_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        result=result,
        request_id=request_id,
        ip=normalized_ip,
        user_agent=user_agent,
        event_metadata=_bounded_audit_metadata(action, metadata or {}),
    )
    try:
        db.add(event)
        db.flush()
    except Exception:
        logger.warning(
            "audit write failed request_id=%s action=%s",
            request_id,
            action,
        )
        raise
    return event


def _encode_cursor(event: AuditEvent) -> str:
    payload = {"created_at": event.created_at.isoformat(), "id": str(event.id)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
        return datetime.fromisoformat(payload["created_at"]), UUID(payload["id"])
    except (
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        binascii.Error,
        UnicodeError,
    ) as error:
        raise AppError("invalid_cursor", "The audit cursor is invalid.", 422) from error


def list_events(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
    cursor: str | None = None,
    actor: str | None = None,
    action: str | None = None,
    result: str | None = None,
    resource_type: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> tuple[list[AuditEvent], str | None]:
    require_role(principal, "owner", "admin")
    conditions = [AuditEvent.tenant_id == principal.tenant_id]
    if actor:
        conditions.append(AuditEvent.actor_id == actor)
    if action:
        conditions.append(AuditEvent.action == action)
    if result:
        conditions.append(AuditEvent.result == result)
    if resource_type:
        conditions.append(AuditEvent.resource_type == resource_type)
    if start:
        conditions.append(AuditEvent.created_at >= start)
    if end:
        conditions.append(AuditEvent.created_at <= end)
    if cursor:
        created_at, event_id = _decode_cursor(cursor)
        conditions.append(
            or_(
                AuditEvent.created_at < created_at,
                and_(AuditEvent.created_at == created_at, AuditEvent.id < event_id),
            )
        )

    events = list(
        db.scalars(
            select(AuditEvent)
            .where(*conditions)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .limit(min(max(limit, 1), 100) + 1)
        ).all()
    )
    next_cursor = None
    if len(events) > min(max(limit, 1), 100):
        events = events[: min(max(limit, 1), 100)]
        next_cursor = _encode_cursor(events[-1])
    return events, next_cursor
