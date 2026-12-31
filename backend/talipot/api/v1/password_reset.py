from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.security import hash_secret
from talipot.db.session import SessionLocal, get_db
from talipot.schemas.generated.models import PasswordResetConfirmationRequest
from talipot.services.password_recovery import confirm_password_reset

router = APIRouter(prefix="/password-reset", tags=["auth"])
settings = get_settings()
confirmation_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.password_reset_confirmation_rate_limit_attempts,
    window_seconds=settings.password_reset_confirmation_rate_limit_window_seconds,
)


@router.post("/confirm", status_code=204)
def confirm_endpoint(
    payload: PasswordResetConfirmationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    retry_after = confirmation_limiter.consume(
        [
            f"password-reset-ip:{client_ip}",
            f"password-reset-token:{hash_secret(payload.token)}",
        ]
    )
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many reset attempts. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )
    confirm_password_reset(
        db,
        token=payload.token,
        new_password=payload.new_password,
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
