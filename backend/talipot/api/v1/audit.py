from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session
from talipot.db.session import get_db
from talipot.schemas.generated.models import AuditEvent as AuditEventSchema
from talipot.schemas.generated.models import AuditEventList
from talipot.services.audit import list_events
from talipot.services.auth import AuthenticatedSession

router = APIRouter(prefix="/audit-events", tags=["audit"])


@router.get("", response_model=AuditEventList)
def list_endpoint(
    request: Request,
    actor: str | None = Query(None, max_length=255),
    action: str | None = Query(None, max_length=120),
    result: str | None = Query(None, max_length=32),
    resource_type: str | None = Query(None, max_length=80),
    start: datetime | None = Query(None, alias="from"),
    end: datetime | None = Query(None, alias="to"),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuditEventList:
    events, next_cursor = list_events(
        db,
        principal=authenticated.principal,
        limit=limit,
        cursor=cursor,
        actor=actor,
        action=action,
        result=result,
        resource_type=resource_type,
        start=start,
        end=end,
    )
    return AuditEventList(
        items=[
            AuditEventSchema(
                id=event.id,
                created_at=event.created_at,
                actor_type=event.actor_type,
                actor_id=event.actor_id,
                action=event.action,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                result=event.result,
                request_id=event.request_id,
                ip=str(event.ip) if event.ip else None,
                user_agent=event.user_agent,
                metadata=event.event_metadata,
            )
            for event in events
        ],
        next_cursor=next_cursor,
    )
