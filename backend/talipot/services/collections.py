from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.pagination import decode_cursor, encode_cursor
from talipot.core.rbac import Principal, require_role
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.services.api_keys import require_effective_read


def _validate_chunking(chunk_size: int, chunk_overlap: int) -> None:
    if chunk_overlap >= chunk_size:
        raise AppError(
            "validation_error",
            "Chunk overlap must be smaller than chunk size.",
            422,
        )


def list_collections(
    db: Session,
    *,
    principal: Principal,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[Collection], str | None]:
    require_effective_read(principal)
    page_size = min(max(limit, 1), 100)
    query = select(Collection).where(Collection.tenant_id == principal.tenant_id)
    if cursor:
        created_at, collection_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Collection.created_at > created_at,
                and_(
                    Collection.created_at == created_at,
                    Collection.id > collection_id,
                ),
            )
        )
    collections = list(
        db.scalars(
            query.order_by(Collection.created_at, Collection.id).limit(page_size + 1)
        ).all()
    )
    next_cursor = None
    if len(collections) > page_size:
        collections = collections[:page_size]
        next_cursor = encode_cursor(collections[-1].created_at, collections[-1].id)
    return collections, next_cursor


def get_collection(
    db: Session, *, principal: Principal, collection_id: UUID
) -> Collection:
    require_effective_read(principal)
    collection = db.scalar(
        select(Collection).where(
            Collection.id == collection_id,
            Collection.tenant_id == principal.tenant_id,
        )
    )
    if collection is None:
        raise AppError("not_found", "Collection not found.", 404)
    return collection


def create_collection(
    db: Session,
    *,
    principal: Principal,
    name: str,
    chunk_size: int,
    chunk_overlap: int,
) -> Collection:
    require_role(principal, "owner", "admin", "editor")
    normalized_name = name.strip()
    if (
        not normalized_name
        or len(normalized_name) > get_settings().collection_name_max_length
    ):
        raise AppError("validation_error", "Collection name is invalid.", 422)
    _validate_chunking(chunk_size, chunk_overlap)
    existing = db.scalar(
        select(Collection).where(
            Collection.tenant_id == principal.tenant_id,
            func.lower(Collection.name) == normalized_name.lower(),
        )
    )
    if existing is not None:
        raise AppError("conflict", "That collection already exists.", 409)
    collection = Collection(
        tenant_id=principal.tenant_id,
        name=normalized_name,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    db.add(collection)
    try:
        db.flush()
    except IntegrityError as error:
        raise AppError("conflict", "That collection already exists.", 409) from error
    return collection


def update_collection(
    db: Session,
    *,
    principal: Principal,
    collection_id: UUID,
    name: str | None,
    chunk_size: int | None,
    chunk_overlap: int | None,
) -> Collection:
    require_role(principal, "owner", "admin", "editor")
    collection = get_collection(db, principal=principal, collection_id=collection_id)
    if name is None and chunk_size is None and chunk_overlap is None:
        raise AppError("validation_error", "At least one field is required.", 422)
    next_name = name.strip() if name is not None else collection.name
    if not next_name or len(next_name) > get_settings().collection_name_max_length:
        raise AppError("validation_error", "Collection name is invalid.", 422)
    next_chunk_size = chunk_size if chunk_size is not None else collection.chunk_size
    next_chunk_overlap = (
        chunk_overlap if chunk_overlap is not None else collection.chunk_overlap
    )
    _validate_chunking(next_chunk_size, next_chunk_overlap)
    existing = db.scalar(
        select(Collection).where(
            Collection.tenant_id == principal.tenant_id,
            Collection.id != collection.id,
            func.lower(Collection.name) == next_name.lower(),
        )
    )
    if existing is not None:
        raise AppError("conflict", "That collection already exists.", 409)
    collection.name = next_name
    collection.chunk_size = next_chunk_size
    collection.chunk_overlap = next_chunk_overlap
    db.flush()
    return collection


def delete_collection(
    db: Session, *, principal: Principal, collection_id: UUID
) -> None:
    require_role(principal, "owner", "admin")
    collection = get_collection(db, principal=principal, collection_id=collection_id)
    document_count = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(
            Document.tenant_id == principal.tenant_id,
            Document.collection_id == collection.id,
        )
    )
    if document_count:
        raise AppError(
            "conflict",
            "Collections with documents cannot be deleted.",
            409,
        )
    db.delete(collection)
    db.flush()
