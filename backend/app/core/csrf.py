from fastapi import Request

from app.core.errors import AppError
from app.core.security import hash_secret, secrets_equal


def validate_csrf(request: Request, expected_hash: str) -> None:
    token = request.headers.get("X-CSRF-Token")
    if not token or not secrets_equal(hash_secret(token), expected_hash):
        raise AppError("forbidden", "A valid CSRF token is required.", 403)
