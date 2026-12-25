from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session
from talipot.core.errors import AppError
from talipot.db.session import get_db
from talipot.schemas.generated.models import OperationalSummary
from talipot.services.auth import AuthenticatedSession
from talipot.services.observability import build_summary, resolve_window

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get(
    "/summary", response_model=OperationalSummary, response_model_exclude_none=True
)
def get_summary(
    window: str | None = Query(None, pattern="^(1h|24h|7d|30d)$"),
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> OperationalSummary:
    try:
        selected, _ = resolve_window(window)
    except ValueError as error:
        raise AppError(
            "validation_error", "The observability window is invalid.", 422
        ) from error
    try:
        return OperationalSummary.model_validate(
            build_summary(
                db,
                principal=authenticated.principal,
                window=selected,
            )
        )
    except AppError:
        raise
    except Exception as error:
        db.rollback()
        raise AppError(
            "service_unavailable",
            "Operational metrics are temporarily unavailable.",
            503,
        ) from error
