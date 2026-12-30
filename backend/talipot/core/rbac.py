from dataclasses import dataclass
from uuid import UUID

from talipot.core.errors import AppError

ROLE_RANK: dict[str, int] = {
    "viewer": 1,
    "editor": 2,
    "admin": 3,
    "owner": 4,
}


@dataclass(frozen=True)
class Principal:
    user_id: UUID | None
    tenant_id: UUID
    role: str | None
    acl_roles: tuple[str, ...]
    auth_type: str = "session"
    api_key_id: UUID | None = None
    scopes: tuple[str, ...] = ()

    @property
    def is_api_key(self) -> bool:
        return self.auth_type == "api_key"

    @property
    def effective_scopes(self) -> frozenset[str]:
        scopes = set(self.scopes)
        if "ingest" in scopes:
            scopes.add("read")
        return frozenset(scopes)

    def has_scope(self, scope: str) -> bool:
        return scope in self.effective_scopes


def require_role(principal: Principal, *roles: str) -> None:
    if principal.role not in roles:
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )


def can_grant_role(actor_role: str, target_role: str) -> bool:
    if target_role == "owner":
        return False
    return ROLE_RANK.get(target_role, 0) < ROLE_RANK.get(actor_role, 0)


def can_manage_target(actor_role: str, target_role: str) -> bool:
    return actor_role == "owner" or target_role != "owner"
