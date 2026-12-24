from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_session, require_csrf
from talipot.core.errors import AppError
from talipot.db.session import get_db
from talipot.schemas.generated.models import ApiKey as ApiKeySchema
from talipot.schemas.generated.models import (
    ApiKeyList,
    ApiKeyScope,
    CreateApiKeyRequest,
    CreatedApiKey,
    ErrorEnvelope,
)
from talipot.services.api_keys import create_key, list_keys, revoke_key
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.idempotency import complete, hash_payload, reserve

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


def _schema(key) -> ApiKeySchema:
    return ApiKeySchema(
        id=key.id,
        name=key.name,
        prefix=key.prefix,
        scopes=[ApiKeyScope(scope) for scope in key.scopes],
        acl_roles=key.acl_roles,
        expires_at=key.expires_at,
        revoked_at=key.revoked_at,
        last_used_at=key.last_used_at,
        created_at=key.created_at,
    )


def _record_denial(
    db: Session,
    *,
    authenticated: AuthenticatedSession,
    request: Request,
    action: str,
    resource_id: str | None = None,
) -> None:
    try:
        db.rollback()
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action=action,
            result="denied",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="api_key",
            resource_id=resource_id,
        )
        db.commit()
    except Exception:
        db.rollback()


@router.post(
    "",
    response_model=CreatedApiKey,
    status_code=201,
    operation_id="createApiKey",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def create_endpoint(
    payload: CreateApiKeyRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CreatedApiKey | JSONResponse:
    request_payload = payload.model_dump(mode="json")
    reservation = reserve(
        db,
        tenant_id=authenticated.principal.tenant_id,
        route="/v1/api-keys",
        key=idempotency_key,
        request_hash=hash_payload(request_payload),
    )
    if reservation and reservation.replay:
        return JSONResponse(
            status_code=reservation.record.response_status,
            content=reservation.record.response_body,
        )
    try:
        key, secret = create_key(
            db,
            principal=authenticated.principal,
            name=payload.name,
            scopes=[scope.value for scope in payload.scopes],
            acl_roles=[role.root for role in payload.acl_roles],
            expires_at=payload.expires_at,
        )
        safe_response = _schema(key).model_dump(mode="json")
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="api_key.created",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="api_key",
            resource_id=str(key.id),
            metadata={"prefix": key.prefix, "scopes": key.scopes},
        )
        complete(
            db,
            reservation,
            response_status=201,
            response_body=safe_response,
        )
        db.commit()
        return CreatedApiKey(**safe_response, secret=secret)
    except AppError:
        _record_denial(
            db,
            authenticated=authenticated,
            request=request,
            action="api_key.create_denied",
        )
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "",
    response_model=ApiKeyList,
    operation_id="listApiKeys",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def list_endpoint(
    request: Request,
    limit: int = 20,
    cursor: str | None = None,
    authenticated: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> ApiKeyList:
    if authenticated.principal.role not in {"owner", "admin"}:
        _record_denial(
            db,
            authenticated=authenticated,
            request=request,
            action="api_key.list_denied",
        )
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )
    keys, next_cursor = list_keys(
        db,
        tenant_id=authenticated.principal.tenant_id,
        limit=limit,
        cursor=cursor,
    )
    record_event(
        db,
        tenant_id=authenticated.tenant.id,
        actor_type="user",
        actor_id=str(authenticated.user.id),
        action="api_key.listed",
        result="ok",
        request_id=getattr(request.state, "request_id", "req_unknown"),
        resource_type="api_keys",
        metadata={"count": len(keys)},
    )
    db.commit()
    return ApiKeyList(items=[_schema(key) for key in keys], next_cursor=next_cursor)


@router.delete(
    "/{key_id}",
    status_code=204,
    operation_id="revokeApiKey",
    responses={
        204: {"description": "API key revoked."},
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def revoke_endpoint(
    key_id: UUID,
    request: Request,
    response: Response,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    if authenticated.principal.role not in {"owner", "admin"}:
        _record_denial(
            db,
            authenticated=authenticated,
            request=request,
            action="api_key.revoke_denied",
            resource_id=str(key_id),
        )
        raise AppError(
            "forbidden", "You do not have permission to perform this action.", 403
        )
    try:
        key = revoke_key(db, tenant_id=authenticated.principal.tenant_id, key_id=key_id)
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="api_key.revoked",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="api_key",
            resource_id=str(key.id),
            metadata={"prefix": key.prefix},
        )
        db.commit()
        response.status_code = 204
    except AppError:
        _record_denial(
            db,
            authenticated=authenticated,
            request=request,
            action="api_key.revoke_denied",
            resource_id=str(key_id),
        )
        raise
    except Exception:
        db.rollback()
        raise
