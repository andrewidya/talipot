import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from talipot.core.errors import AppError
from talipot.core.rbac import Principal, require_role
from talipot.models.acl_label import AclLabel

LABEL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def list_labels(
    db: Session, *, principal: Principal, limit: int = 100
) -> list[AclLabel]:
    return list(
        db.scalars(
            select(AclLabel)
            .where(AclLabel.tenant_id == principal.tenant_id)
            .order_by(AclLabel.name)
            .limit(min(max(limit, 1), 100))
        ).all()
    )


def create_label(db: Session, *, principal: Principal, name: str) -> AclLabel:
    require_role(principal, "owner", "admin")
    normalized = name.strip().lower()
    if not LABEL_PATTERN.fullmatch(normalized):
        raise AppError("validation_error", "ACL label format is invalid.", 422)
    existing = db.scalar(
        select(AclLabel).where(
            AclLabel.tenant_id == principal.tenant_id,
            AclLabel.name == normalized,
        )
    )
    if existing is not None:
        raise AppError("conflict", "That ACL label already exists.", 409)
    label = AclLabel(tenant_id=principal.tenant_id, name=normalized)
    db.add(label)
    db.flush()
    return label
