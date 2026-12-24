from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_auth, require_csrf
from talipot.core.config import get_settings
from talipot.db.session import get_db
from talipot.schemas.generated.models import Collection as CollectionSchema
from talipot.schemas.generated.models import (
    CollectionList,
    CreateCollectionRequest,
    ErrorEnvelope,
    UpdateCollectionRequest,
)
from talipot.services.audit import record_event
from talipot.services.auth import AuthenticatedSession
from talipot.services.collections import (
    create_collection,
    delete_collection,
    get_collection,
    list_collections,
    update_collection,
)
from talipot.services.idempotency import complete, hash_payload, reserve

router = APIRouter(prefix="/collections", tags=["collections"])


def _schema(collection) -> CollectionSchema:
    return CollectionSchema(
        id=collection.id,
        name=collection.name,
        chunk_size=collection.chunk_size,
        chunk_overlap=collection.chunk_overlap,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


@router.get(
    "",
    response_model=CollectionList,
    operation_id="listCollections",
    responses={
        401: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def list_endpoint(
    limit: int = 20,
    cursor: str | None = None,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CollectionList:
    collections, next_cursor = list_collections(
        db,
        principal=authenticated.principal,
        limit=min(max(limit, 1), 100),
        cursor=cursor,
    )
    return CollectionList(
        items=[_schema(collection) for collection in collections],
        next_cursor=next_cursor,
    )


@router.post(
    "",
    response_model=CollectionSchema,
    status_code=201,
    operation_id="createCollection",
    responses={
        201: {
            "description": "Collection created.",
            "headers": {
                "Location": {"schema": {"type": "string", "format": "uri-reference"}}
            },
        },
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def create_endpoint(
    payload: CreateCollectionRequest,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CollectionSchema | JSONResponse:
    reservation = reserve(
        db,
        tenant_id=authenticated.principal.tenant_id,
        route="/v1/collections",
        key=idempotency_key,
        request_hash=hash_payload(payload.model_dump(mode="json")),
    )
    if reservation and reservation.replay:
        collection_id = reservation.record.response_body.get("id")
        return JSONResponse(
            status_code=reservation.record.response_status,
            content=reservation.record.response_body,
            headers={"Location": f"/v1/collections/{collection_id}"}
            if collection_id
            else None,
        )
    try:
        collection = create_collection(
            db,
            principal=authenticated.principal,
            name=payload.name,
            chunk_size=(
                payload.chunk_size
                if payload.chunk_size is not None
                else get_settings().collection_chunk_size_default
            ),
            chunk_overlap=(
                payload.chunk_overlap
                if payload.chunk_overlap is not None
                else get_settings().collection_chunk_overlap_default
            ),
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="collection.created",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="collection",
            resource_id=str(collection.id),
            metadata={"name": collection.name},
        )
        body = _schema(collection).model_dump(mode="json")
        complete(db, reservation, response_status=201, response_body=body)
        db.commit()
        response.headers["Location"] = f"/v1/collections/{collection.id}"
        return _schema(collection)
    except Exception:
        db.rollback()
        raise


@router.get(
    "/{collection_id}",
    response_model=CollectionSchema,
    operation_id="getCollection",
    responses={
        401: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def get_endpoint(
    collection_id: UUID,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CollectionSchema:
    return _schema(
        get_collection(
            db, principal=authenticated.principal, collection_id=collection_id
        )
    )


@router.patch(
    "/{collection_id}",
    response_model=CollectionSchema,
    operation_id="updateCollection",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def update_endpoint(
    collection_id: UUID,
    payload: UpdateCollectionRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CollectionSchema:
    try:
        collection = update_collection(
            db,
            principal=authenticated.principal,
            collection_id=collection_id,
            name=payload.name,
            chunk_size=payload.chunk_size,
            chunk_overlap=payload.chunk_overlap,
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="collection.updated",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="collection",
            resource_id=str(collection.id),
        )
        db.commit()
        return _schema(collection)
    except Exception:
        db.rollback()
        raise


@router.delete(
    "/{collection_id}",
    status_code=204,
    operation_id="deleteCollection",
    responses={
        204: {"description": "Collection deleted."},
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
    },
)
def delete_endpoint(
    collection_id: UUID,
    request: Request,
    authenticated: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    try:
        delete_collection(
            db, principal=authenticated.principal, collection_id=collection_id
        )
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type="user",
            actor_id=str(authenticated.user.id),
            action="collection.deleted",
            result="ok",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="collection",
            resource_id=str(collection_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
