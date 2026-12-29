from datetime import UTC, datetime, timedelta

import pytest

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.models.idempotency_key import IdempotencyKey
from talipot.models.tenant import Tenant
from talipot.services.idempotency import complete, hash_payload, reserve


def test_payload_hash_is_canonical() -> None:
    assert hash_payload({"b": 2, "a": 1}) == hash_payload({"a": 1, "b": 2})


def test_idempotency_replays_completed_response(db_session) -> None:
    tenant = Tenant(name="Idempotency", slug="idempotency")
    db_session.add(tenant)
    db_session.flush()
    request_hash = hash_payload({"name": "Policies"})

    reservation = reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/collections",
        key="request-1",
        request_hash=request_hash,
    )
    complete(
        db_session,
        reservation,
        response_status=201,
        response_body={"id": "collection-id"},
    )
    db_session.commit()

    replay = reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/collections",
        key="request-1",
        request_hash=request_hash,
    )
    assert replay is not None
    assert replay.replay is True
    assert replay.record.response_status == 201
    assert replay.record.response_body == {"id": "collection-id"}


def test_idempotency_rejects_payload_mismatch(db_session) -> None:
    tenant = Tenant(name="Idempotency Conflict", slug="idempotency-conflict")
    db_session.add(tenant)
    db_session.flush()
    reservation = reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/collections",
        key="request-1",
        request_hash="a" * 64,
    )
    complete(db_session, reservation, response_status=201, response_body={})
    db_session.commit()

    with pytest.raises(AppError, match="different payload"):
        reserve(
            db_session,
            tenant_id=tenant.id,
            route="/v1/collections",
            key="request-1",
            request_hash="b" * 64,
        )


@pytest.mark.parametrize("key", ["", "   ", "\t\n"])
def test_blank_idempotency_keys_are_rejected(db_session, key: str) -> None:
    tenant = Tenant(name="Blank Key", slug=f"blank-key-{ord(key[0]) if key else 0}")
    db_session.add(tenant)
    db_session.flush()

    with pytest.raises(AppError, match="cannot be blank"):
        reserve(
            db_session,
            tenant_id=tenant.id,
            route="/v1/collections",
            key=key,
            request_hash="a" * 64,
        )


def test_expired_idempotency_key_can_be_reused(db_session, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "idempotency_ttl_hours", 3)
    tenant = Tenant(name="Idempotency Expiry", slug="idempotency-expiry")
    db_session.add(tenant)
    db_session.flush()
    db_session.add(
        IdempotencyKey(
            tenant_id=tenant.id,
            route="/v1/documents",
            key="expired",
            request_hash="a" * 64,
            response_status=201,
            response_body={"old": True},
            expires_at=datetime.now(UTC) - timedelta(seconds=1),
        )
    )
    db_session.commit()

    before = datetime.now(UTC)
    replacement = reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/documents",
        key="expired",
        request_hash="b" * 64,
    )
    assert replacement is not None
    assert replacement.replay is False
    assert (
        before + timedelta(hours=3)
        <= replacement.record.expires_at
        <= (datetime.now(UTC) + timedelta(hours=3))
    )


def test_idempotency_reservation_rolls_back_with_transaction(db_session) -> None:
    tenant = Tenant(name="Idempotency Rollback", slug="idempotency-rollback")
    db_session.add(tenant)
    db_session.flush()
    db_session.commit()
    reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/collections",
        key="rollback",
        request_hash="a" * 64,
    )
    db_session.rollback()

    reservation = reserve(
        db_session,
        tenant_id=tenant.id,
        route="/v1/collections",
        key="rollback",
        request_hash="b" * 64,
    )
    assert reservation is not None
    assert reservation.replay is False
