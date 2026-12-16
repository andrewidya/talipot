from fastapi import APIRouter

from app.api.v1 import acl_labels, audit, auth, invitations, members, workspace

router = APIRouter()
router.include_router(auth.router)
router.include_router(invitations.router)
router.include_router(workspace.router)
router.include_router(members.router)
router.include_router(acl_labels.router)
router.include_router(audit.router)
