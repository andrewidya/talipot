from fastapi import APIRouter, Depends

from app.api.deps import get_current_session
from app.core.config import get_settings
from app.schemas.generated.models import ErrorEnvelope, McpInfo
from app.services.auth import AuthenticatedSession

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
        stdio_command="python -m app.mcp.stdio",
        url_env="RAG_BRAIN_URL",
        api_key_env="RAG_BRAIN_API_KEY",
    )
