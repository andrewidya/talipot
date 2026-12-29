from uuid import uuid4

import pytest
from sqlalchemy import select

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.acl_label import AclLabel
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.idempotency_key import IdempotencyKey
from talipot.models.ingestion_job import IngestionJob
from talipot.models.tenant import Tenant
from talipot.services.documents import delete_document
from talipot.services.mcp import ingest_text
from talipot.services.storage import LocalFileStorage


def test_ingest_text_denies_read_only_keys_before_persistence(db_session) -> None:
    principal = Principal(
        user_id=None,
        tenant_id=uuid4(),
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("read",),
    )
    with pytest.raises(AppError) as error:
        ingest_text(
            db_session,
            principal=principal,
            text="hello",
            collection_id=uuid4(),
            title=None,
            metadata=None,
            acl_roles=["public"],
            idempotency_key=None,
        )
    assert error.value.status_code == 403


def test_ingest_text_rejects_oversized_payload_before_hashing(db_session) -> None:
    principal = Principal(
        user_id=None,
        tenant_id=uuid4(),
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("ingest",),
    )
    with pytest.raises(AppError) as error:
        ingest_text(
            db_session,
            principal=principal,
            text="x" * (25 * 1024 * 1024 + 1),
            collection_id=uuid4(),
            title=None,
            metadata=None,
            acl_roles=["public"],
            idempotency_key=None,
        )
    assert error.value.status_code == 422


@pytest.mark.parametrize("deduplicated", [False, True])
def test_ingest_text_replay_returns_not_found_after_document_deletion(
    db_session, tmp_path, monkeypatch, deduplicated
) -> None:
    tenant = Tenant(name="MCP deletion", slug="mcp-deletion")
    collection = Collection(tenant=tenant, name="MCP documents")
    db_session.add_all([tenant, collection, AclLabel(tenant=tenant, name="public")])
    db_session.commit()
    storage = LocalFileStorage(tmp_path)
    principal = Principal(
        user_id=None,
        tenant_id=tenant.id,
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("ingest",),
    )
    owner_principal = Principal(
        user_id=uuid4(),
        tenant_id=tenant.id,
        role="owner",
        acl_roles=("public",),
    )
    monkeypatch.setattr("talipot.services.mcp._storage", lambda: storage)
    key = "mcp-deletion-replay"

    def ingest(*, idempotency_key=key, text="MCP replay content"):
        return ingest_text(
            db_session,
            principal=principal,
            text=text,
            collection_id=collection.id,
            title="MCP replay",
            metadata=None,
            acl_roles=["public"],
            idempotency_key=idempotency_key,
        )

    if deduplicated:
        initial = ingest(idempotency_key=None)
        assert initial["deduplicated"] is False
    first = ingest()
    assert first["deduplicated"] is deduplicated
    assert ingest() == first

    document = db_session.get(Document, first["id"])
    assert document is not None
    expires_at_query = select(IdempotencyKey.expires_at).where(
        IdempotencyKey.key == key
    )
    expires_at = db_session.scalar(expires_at_query)
    deleted = delete_document(
        db_session, principal=owner_principal, document_id=document.id
    )
    db_session.commit()
    storage.delete(deleted.storage_key)

    with pytest.raises(AppError) as error:
        ingest()
    assert (error.value.code, error.value.message) == (
        "not_found",
        "Document not found.",
    )
    db_session.rollback()

    with pytest.raises(AppError) as conflict:
        ingest(text="Changed MCP payload")
    assert conflict.value.code == "conflict"
    db_session.rollback()

    assert db_session.scalar(select(Document.id)) is None
    assert db_session.scalar(select(IngestionJob.id)) is None
    assert not any(path.is_file() for path in tmp_path.rglob("*"))
    assert expires_at is not None
    assert db_session.scalar(expires_at_query) == expires_at
