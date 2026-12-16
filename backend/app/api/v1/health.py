from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.schemas.generated.models import HealthResponse, Status

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse)
def healthz() -> HealthResponse:
    return HealthResponse(status=Status.ok)


@router.get("/readyz", response_model=HealthResponse)
def readyz(db: Session = Depends(get_db)) -> HealthResponse:
    try:
        db.execute(text("select 1"))
    except SQLAlchemyError as error:
        raise AppError("service_unavailable", "Database is not ready.", 503) from error
    return HealthResponse(status=Status.ready)
