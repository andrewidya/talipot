from fastapi import APIRouter

from talipot.api.v1 import (
    acl_labels,
    api_keys,
    audit,
    auth,
    collections,
    documents,
    invitations,
    mcp_info,
    members,
    observability,
    password_reset,
    search,
    workspace,
)
from talipot.core.config import get_settings

settings = get_settings()
router = APIRouter(max_body_size=settings.request_body_max_bytes)
# Multipart framing adds a small amount of overhead beyond the raw file limit.
content_router = APIRouter()
router.include_router(auth.router)
router.include_router(password_reset.router)
router.include_router(invitations.router)
router.include_router(workspace.router)
router.include_router(observability.router)
router.include_router(members.router)
router.include_router(acl_labels.router)
router.include_router(audit.router)
router.include_router(collections.router)
router.include_router(documents.router)
router.include_router(search.router)
router.include_router(api_keys.router)
router.include_router(mcp_info.router)
content_router.include_router(documents.upload_router)
