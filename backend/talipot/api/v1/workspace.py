from fastapi import APIRouter, Depends

from talipot.api.deps import get_current_session
from talipot.schemas.generated.models import WorkspaceSummary
from talipot.services.auth import AuthenticatedSession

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
