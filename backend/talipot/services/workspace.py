from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from talipot.core.config import Settings, get_settings
from talipot.core.errors import AppError
from talipot.core.rbac import Principal, require_role
from talipot.models.tenant import Tenant
from talipot.services.audit import record_event


def get_settings_view(
    tenant: Tenant, settings: Settings | None = None
) -> dict[str, Any]:
    runtime = settings or get_settings()
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "deployment": {
            "embedding_model": runtime.embedding_model,
            "embedding_revision": runtime.embedding_revision,
            "embedding_dimension": runtime.embedding_dimension,
            "worker_concurrency": runtime.worker_concurrency,
            "upload_max_bytes": runtime.upload_max_bytes,
            "parser_max_bytes": runtime.parser_max_bytes,
            "ingestion_max_attempts": runtime.ingestion_max_attempts,
            "retrieval_rate_limit_attempts": runtime.retrieval_rate_limit_attempts,
            "retrieval_rate_limit_window_seconds": (
                runtime.retrieval_rate_limit_window_seconds
            ),
        },
    }


def update_settings(
    db: Session,
    *,
    tenant: Tenant,
    principal: Principal,
    name: str,
    request_id: str,
    ip: str | None,
    user_agent: str | None,
) -> dict[str, Any]:
    try:
        if principal.role not in {"owner", "admin"}:
            try:
                record_event(
                    db,
                    tenant_id=tenant.id,
                    actor_type="user",
                    actor_id=str(principal.user_id),
                    action="workspace.settings.denied",
                    result="denied",
                    request_id=request_id,
                    resource_type="workspace",
                    resource_id=str(tenant.id),
                    ip=ip,
                    user_agent=user_agent,
                    metadata={"code": "forbidden"},
                )
                db.commit()
            except Exception:
                db.rollback()
            raise AppError(
                "forbidden", "You do not have permission to perform this action.", 403
            )
        require_role(principal, "owner", "admin")
        normalized_name = name.strip()
        if not normalized_name:
            raise AppError("validation_error", "Workspace name is required.", 422)
        if len(normalized_name) > 200:
            raise AppError("validation_error", "Workspace name is too long.", 422)
        tenant.name = normalized_name
        db.flush()
        record_event(
            db,
            tenant_id=tenant.id,
            actor_type="user",
            actor_id=str(principal.user_id),
            action="workspace.settings.updated",
            result="ok",
            request_id=request_id,
            resource_type="workspace",
            resource_id=str(tenant.id),
            ip=ip,
            user_agent=user_agent,
            metadata={"changed_fields": ["name"]},
        )
        db.commit()
    except AppError:
        db.rollback()
        raise
    except Exception as error:
        db.rollback()
        raise AppError(
            "internal_error", "Workspace settings could not be updated.", 500
        ) from error
    return get_settings_view(tenant)
