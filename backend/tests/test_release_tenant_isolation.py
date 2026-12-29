from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import select

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
)
from talipot.core.errors import AppError
from talipot.core.ml_models import EmbeddingProfile, EmbeddingRuntime
from talipot.core.rbac import Principal
from talipot.models.document import Document
from talipot.services.api_keys import verify_api_key
from talipot.services.chunks import list_chunks
from talipot.services.collections import get_collection, list_collections
from talipot.services.documents import get_document, list_documents
from talipot.services.retrieval import search


class ReleaseEmbeddingModel:
    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSION - 1) for _ in documents]

    def token_count(self, text: str) -> int:
        return len(text.split())


def _runtime() -> EmbeddingRuntime:
    return EmbeddingRuntime(
        model=ReleaseEmbeddingModel(),
        profile=EmbeddingProfile(
            model=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            dimension=EMBEDDING_DIMENSION,
            prefix=EMBEDDING_PREFIX,
        ),
    )


def _principal(fixture, role: str = "owner", acl_roles: tuple[str, ...] = ("public",)):
    return Principal(
        user_id=fixture.users[role].id,
        tenant_id=fixture.tenant.id,
        role=role,
        acl_roles=acl_roles,
    )


def _assert_not_found(callback) -> None:
    with pytest.raises(AppError) as error:
        callback()
    assert error.value.status_code == 404


def test_tenant_owned_lists_and_identifiers_are_isolated(db_session, release_fixtures):
    tenant_a = release_fixtures["a"]
    tenant_b = release_fixtures["b"]
    principal_a = _principal(tenant_a)

    collections, _ = list_collections(db_session, principal=principal_a)
    assert {collection.tenant_id for collection in collections} == {tenant_a.tenant.id}
    _assert_not_found(
        lambda: get_collection(
            db_session,
            principal=principal_a,
            collection_id=tenant_b.collections[0].id,
        )
    )

    documents, _ = list_documents(db_session, principal=principal_a)
    assert {document.tenant_id for document in documents} == {tenant_a.tenant.id}
    _assert_not_found(
        lambda: get_document(
            db_session,
            principal=principal_a,
            document_id=tenant_b.documents[0].id,
        )
    )
    _assert_not_found(
        lambda: list_chunks(
            db_session,
            principal=principal_a,
            document_id=tenant_b.documents[0].id,
        )
    )


def test_acl_and_ready_state_do_not_leak_content(db_session, release_fixtures):
    tenant_a = release_fixtures["a"]
    principal = _principal(tenant_a, role="viewer")

    hidden_document = tenant_a.documents[1]
    assert (
        db_session.scalar(
            select(Document).where(Document.id == hidden_document.id)
        ).status
        == "queued"
    )
    _assert_not_found(
        lambda: get_document(
            db_session,
            principal=principal,
            document_id=hidden_document.id,
        )
    )

    chunks, _ = list_chunks(
        db_session,
        principal=principal,
        document_id=tenant_a.documents[0].id,
    )
    assert [chunk.content for chunk in chunks] == ["Release content for tenant a."]

    results, _ = search(
        db_session,
        principal=principal,
        query="release content",
        collection_ids=None,
        top_k=20,
        rerank=False,
        embedding_runtime=_runtime(),
        reranker_runtime=None,
    )
    assert all(result.document_id == tenant_a.documents[0].id for result in results)


def test_api_key_and_mcp_shared_read_path_remains_tenant_bound(
    db_session, release_fixtures
):
    tenant_a = release_fixtures["a"]
    tenant_b = release_fixtures["b"]
    credentials = verify_api_key(db_session, tenant_a.key_tokens["read"])
    principal = credentials.principal

    collections, _ = list_collections(db_session, principal=principal)
    assert {collection.tenant_id for collection in collections} == {tenant_a.tenant.id}
    _assert_not_found(
        lambda: get_document(
            db_session,
            principal=principal,
            document_id=tenant_b.documents[0].id,
        )
    )
    assert principal.tenant_id == UUID(str(tenant_a.tenant.id))
