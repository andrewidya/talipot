from fastapi import APIRouter, Depends

from app.api.deps import get_current_auth
from app.schemas.generated.models import WorkspaceSummary
from app.services.auth import AuthenticatedSession

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("", response_model=WorkspaceSummary)
def get_workspace(
    authenticated: AuthenticatedSession = Depends(get_current_auth),
) -> WorkspaceSummary:
    return WorkspaceSummary(
        id=authenticated.tenant.id,
        name=authenticated.tenant.name,
        slug=authenticated.tenant.slug,
    )
