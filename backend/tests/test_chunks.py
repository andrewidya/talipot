from dataclasses import asdict
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.tenant import Tenant
from talipot.services.chunks import get_chunk, list_chunks


def _chunk(document: Document, index: int, content: str) -> Chunk:
    return Chunk(
        tenant_id=document.tenant_id,
        document_id=document.id,
        chunk_index=index,
        content=content,
        allowed_roles=list(document.allowed_roles),
        heading_path=["Policies"],
        source_start=index * 10,
        source_end=index * 10 + len(content),
        block_types=["paragraph"],
        content_token_count=3,
        embedding_token_count=4,
        parser_version="plain-text-v1",
        chunker_version="hybrid-v1",
        content_hash=(f"{index:064x}"),
        embedding=[0.0] * 384,
        embedding_model="intfloat/multilingual-e5-small",
        embedding_revision="revision",
        embedding_dimension=384,
        embedding_prefix="passage: ",
        embedding_input_hash=(f"{index + 1:064x}"),
    )


def _seed_chunks(db_session):
    tenant_a = Tenant(name="Chunks A", slug="chunks-a")
    tenant_b = Tenant(name="Chunks B", slug="chunks-b")
    db_session.add_all([tenant_a, tenant_b])
    db_session.flush()

    collection_a = Collection(tenant_id=tenant_a.id, name="Knowledge")
    collection_b = Collection(tenant_id=tenant_b.id, name="Knowledge")
    db_session.add_all([collection_a, collection_b])
    db_session.flush()

    public_document = Document(
        tenant_id=tenant_a.id,
        collection_id=collection_a.id,
        title="Public",
        original_filename="public.txt",
        mime_type="text/plain",
        size_bytes=10,
        content_hash="a" * 64,
        storage_key="tenant-a/public",
        status="ready",
        allowed_roles=["public"],
    )
    restricted_document = Document(
        tenant_id=tenant_a.id,
        collection_id=collection_a.id,
        title="Restricted",
        original_filename="restricted.txt",
        mime_type="text/plain",
        size_bytes=10,
        content_hash="b" * 64,
        storage_key="tenant-a/restricted",
        status="ready",
        allowed_roles=["hr"],
    )
    processing_document = Document(
        tenant_id=tenant_a.id,
        collection_id=collection_a.id,
        title="Processing",
        original_filename="processing.txt",
        mime_type="text/plain",
        size_bytes=10,
        content_hash="c" * 64,
        storage_key="tenant-a/processing",
        status="processing",
        allowed_roles=["public"],
    )
    other_tenant_document = Document(
        tenant_id=tenant_b.id,
        collection_id=collection_b.id,
        title="Other tenant",
        original_filename="other.txt",
        mime_type="text/plain",
        size_bytes=10,
        content_hash="d" * 64,
        storage_key="tenant-b/other",
        status="ready",
        allowed_roles=["public"],
    )
    db_session.add_all(
        [
            public_document,
            restricted_document,
            processing_document,
            other_tenant_document,
        ]
    )
    db_session.flush()
    db_session.add_all(
        [
            _chunk(public_document, 0, "public one"),
            _chunk(public_document, 1, "public two"),
            _chunk(restricted_document, 0, "private hr content"),
            _chunk(processing_document, 0, "not ready content"),
            _chunk(other_tenant_document, 0, "other tenant content"),
        ]
    )
    db_session.commit()
    return (
        tenant_a,
        tenant_b,
        public_document,
        restricted_document,
        processing_document,
        other_tenant_document,
    )


def _principal(tenant_id: UUID, role: str = "viewer", *acl_roles: str) -> Principal:
    return Principal(
        user_id=uuid4(),
        tenant_id=tenant_id,
        role=role,
        acl_roles=acl_roles or ("public",),
    )


def test_chunks_are_tenant_acl_and_ready_filtered_in_sql(db_session) -> None:
    tenant_a, tenant_b, public, restricted, processing, other = _seed_chunks(db_session)
    principal = _principal(tenant_a.id)

    visible, _ = list_chunks(
        db_session, principal=principal, document_id=public.id, limit=10
    )
    assert [chunk.content for chunk in visible] == ["public one", "public two"]
    assert (
        list_chunks(db_session, principal=principal, document_id=restricted.id)[0] == []
    )
    assert (
        list_chunks(db_session, principal=principal, document_id=processing.id)[0] == []
    )
    with pytest.raises(AppError) as cross_tenant:
        list_chunks(db_session, principal=principal, document_id=other.id)
    assert cross_tenant.value.status_code == 404

    other_principal = _principal(tenant_b.id)
    with pytest.raises(AppError) as reverse_cross_tenant:
        list_chunks(db_session, principal=other_principal, document_id=public.id)
    assert reverse_cross_tenant.value.status_code == 404


def test_owner_and_admin_do_not_bypass_chunk_acl(db_session) -> None:
    tenant_a, _, _, restricted, _, _ = _seed_chunks(db_session)

    for role in ("owner", "admin"):
        principal = _principal(tenant_a.id, role, "public")
        chunks, next_cursor = list_chunks(
            db_session, principal=principal, document_id=restricted.id
        )
        assert chunks == []
        assert next_cursor is None


def test_chunk_cursor_is_bounded_and_mapping_is_safe(db_session) -> None:
    tenant_a, _, public, _, _, _ = _seed_chunks(db_session)
    principal = _principal(tenant_a.id)

    first, cursor = list_chunks(
        db_session, principal=principal, document_id=public.id, limit=1
    )
    second, next_cursor = list_chunks(
        db_session,
        principal=principal,
        document_id=public.id,
        limit=1,
        cursor=cursor,
    )

    assert [chunk.chunk_index for chunk in first + second] == [0, 1]
    assert next_cursor is None
    mapped = asdict(first[0])
    assert "tenant_id" not in mapped
    assert "storage_key" not in mapped
    assert "vector" not in mapped
    assert "embedding" in mapped
    assert mapped["embedding"]["dimension"] == 384


def test_hidden_chunk_detail_and_invalid_cursor_are_safe_failures(db_session) -> None:
    tenant_a, _, _, restricted, _, other = _seed_chunks(db_session)
    principal = _principal(tenant_a.id)

    with pytest.raises(AppError, match="Chunk not found") as hidden:
        get_chunk(
            db_session,
            principal=principal,
            chunk_id=db_session.scalar(
                select(Chunk.id).where(Chunk.document_id == restricted.id)
            ),
        )
    assert hidden.value.status_code == 404

    with pytest.raises(AppError) as invalid:
        list_chunks(
            db_session,
            principal=principal,
            document_id=other.id,
            cursor="not-a-cursor",
        )
    assert invalid.value.code == "invalid_cursor"
