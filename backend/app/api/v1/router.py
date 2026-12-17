from fastapi import APIRouter

from app.api.v1 import acl_labels, audit, auth, invitations, members, workspace
from app.core.config import get_settings

router = APIRouter(max_body_size=get_settings().request_body_max_bytes)
router.include_router(auth.router)
router.include_router(invitations.router)
router.include_router(workspace.router)
router.include_router(members.router)
router.include_router(acl_labels.router)
router.include_router(audit.router)
