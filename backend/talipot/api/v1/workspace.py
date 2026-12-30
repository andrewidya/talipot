from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from talipot.api.deps import (
    AuthenticatedContext,
    get_current_session,
    require_csrf_context,
)
from talipot.core.errors import AppError
from talipot.db.session import get_db
from talipot.schemas.generated.models import (
    UpdateWorkspaceSettingsRequest,
    WorkspaceSettings,
    WorkspaceSummary,
)
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedApiKey, AuthenticatedSession
from talipot.services.workspace import get_settings_view, update_settings

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("", response_model=WorkspaceSummary)
def get_workspace(
    authenticated: AuthenticatedSession = Depends(get_current_session),
) -> WorkspaceSummary:
    return WorkspaceSummary(
        id=authenticated.tenant.id,
        name=authenticated.tenant.name,
        slug=authenticated.tenant.slug,
    )


@router.get("/settings", response_model=WorkspaceSettings)
def get_workspace_settings(
    authenticated: AuthenticatedSession = Depends(get_current_session),
) -> WorkspaceSettings:
    return WorkspaceSettings.model_validate(get_settings_view(authenticated.tenant))


@router.patch("/settings", response_model=WorkspaceSettings)
def patch_workspace_settings(
    payload: UpdateWorkspaceSettingsRequest,
    request: Request,
    authenticated: AuthenticatedContext = Depends(require_csrf_context),
    db: Session = Depends(get_db),
) -> WorkspaceSettings:
    if isinstance(authenticated, AuthenticatedApiKey):
        try:
            record_event(
                db,
                tenant_id=authenticated.tenant.id,
                actor_type=authenticated.actor_type,
                actor_id=authenticated.actor_id,
                action="workspace.settings.denied",
                result="denied",
                request_id=getattr(request.state, "request_id", "req_unknown"),
                resource_type="workspace",
                resource_id=str(authenticated.tenant.id),
                metadata={"code": "forbidden"},
            )
            db.commit()
        except Exception:
            db.rollback()
        raise AppError("forbidden", "A console session is required.", 403)
    updated = update_settings(
        db,
        tenant=authenticated.tenant,
        principal=authenticated.principal,
        name=payload.name,
        request_id=getattr(request.state, "request_id", "req_unknown"),
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return WorkspaceSettings.model_validate(updated)
