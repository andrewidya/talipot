import base64
import binascii
import json
from datetime import datetime
from uuid import UUID

from talipot.core.errors import AppError


def encode_cursor(created_at: datetime, identifier: UUID) -> str:
    payload = {"created_at": created_at.isoformat(), "id": str(identifier)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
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
        raise AppError("invalid_cursor", "The cursor is invalid.", 422) from error
