import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.models.idempotency_key import IdempotencyKey


@dataclass(frozen=True)
class IdempotencyReservation:
    record: IdempotencyKey
    replay: bool


def hash_payload(payload: Any) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def reserve(
    db: Session,
    *,
    tenant_id: UUID,
    route: str,
    key: str | None,
    request_hash: str,
) -> IdempotencyReservation | None:
    if key is None:
        return None
    key = key.strip()
    if not key:
        raise AppError("validation_error", "Idempotency-Key cannot be blank.", 422)
    if len(key) > get_settings().idempotency_key_max_length:
        raise AppError("validation_error", "Idempotency-Key is too long.", 422)

    while True:
        now = datetime.now(UTC)
        existing = db.scalar(
            select(IdempotencyKey)
            .where(
                IdempotencyKey.tenant_id == tenant_id,
                IdempotencyKey.route == route,
                IdempotencyKey.key == key,
            )
            .with_for_update()
        )
        if existing is not None and existing.expires_at <= now:
            db.delete(existing)
            db.flush()
            existing = None
        if existing is not None:
            if existing.request_hash != request_hash:
                raise AppError(
                    "conflict",
                    "The idempotency key was already used with a different payload.",
                    409,
                )
            return IdempotencyReservation(existing, existing.response_status != 0)

        try:
            with db.begin_nested():
                record = IdempotencyKey(
                    tenant_id=tenant_id,
                    route=route,
                    key=key,
                    request_hash=request_hash,
                    response_status=0,
                    response_body={},
                    expires_at=now
                    + timedelta(hours=get_settings().idempotency_ttl_hours),
                )
                db.add(record)
                db.flush()
            return IdempotencyReservation(record, False)
        except IntegrityError:
            continue


def complete(
    db: Session,
    reservation: IdempotencyReservation | None,
    *,
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    if reservation is None or reservation.replay:
        return
    reservation.record.response_status = response_status
    reservation.record.response_body = response_body
    db.flush()
