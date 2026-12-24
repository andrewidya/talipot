from fastapi import APIRouter, Depends

from talipot.api.deps import get_current_session
from talipot.core.config import get_settings
from talipot.schemas.generated.models import ErrorEnvelope, McpInfo
from talipot.services.auth import AuthenticatedSession

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.get(
    "/info",
    response_model=McpInfo,
    operation_id="getMcpInfo",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def info_endpoint(
    _authenticated: AuthenticatedSession = Depends(get_current_session),
) -> McpInfo:
    settings = get_settings()
    return McpInfo(
        endpoint=f"{settings.api_base_url.rstrip('/')}/mcp",
        stdio_command="python -m talipot.mcp.stdio",
        url_env="TALIPOT_URL",
        api_key_env="TALIPOT_API_KEY",
    )
