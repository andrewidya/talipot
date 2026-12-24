from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.db.session import get_db
from talipot.schemas.generated.models import AclLabel as AclLabelSchema
from talipot.schemas.generated.models import AclLabelList, CreateAclLabelRequest
from talipot.services.acl_labels import create_label, list_labels
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession

router = APIRouter(prefix="/acl-labels", tags=["acl-labels"])


@router.get("", response_model=AclLabelList)
def list_endpoint(
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AclLabelList:
    labels = list_labels(db, principal=authenticated.principal)
    return AclLabelList(
        items=[
            AclLabelSchema(id=label.id, name=label.name, created_at=label.created_at)
            for label in labels
        ],
        next_cursor=None,
    )


@router.post("", response_model=AclLabelSchema, status_code=201)
def create_endpoint(
    payload: CreateAclLabelRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AclLabelSchema:
    label = create_label(db, principal=authenticated.principal, name=payload.name)
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="acl_label.created",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="acl_label",
        resource_id=str(label.id),
        metadata={"name": label.name},
    )
    db.commit()
    return AclLabelSchema(id=label.id, name=label.name, created_at=label.created_at)
