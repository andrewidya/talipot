import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from talipot.db.base import Base
from talipot.models import (
    AclLabel,
    AuditEvent,
    Chunk,
    Collection,
    Document,
    DocumentCleanupOutbox,
    IdempotencyKey,
    IngestionJob,
    Invitation,
    Membership,
    RateLimitBucket,
    SessionRecord,
    Tenant,
    User,
)


def test_phase_one_tables_and_constraints_are_declared() -> None:
    assert set(Base.metadata.tables) == {
        "tenants",
        "users",
        "memberships",
        "sessions",
        "invitations",
        "acl_labels",
        "audit_events",
        "collections",
        "documents",
        "ingestion_jobs",
        "chunks",
        "idempotency_keys",
        "rate_limit_buckets",
        "api_keys",
        "worker_heartbeats",
        "document_cleanup_outbox",
        "password_resets",
        "member_removals",
    }

    membership_constraints = {
        constraint.name for constraint in Membership.__table__.constraints
    }
    assert "uq_memberships_tenant_user" in membership_constraints
    assert "ck_memberships_role" in membership_constraints
    assert "ck_memberships_acl_roles" in membership_constraints

    invitation_constraints = {
        constraint.name for constraint in Invitation.__table__.constraints
    }
    assert "ck_invitations_email_lower" in invitation_constraints
    assert "ck_invitations_role" in invitation_constraints

    label_constraints = {
        constraint.name for constraint in AclLabel.__table__.constraints
    }
    assert "ck_acl_labels_name_format" in label_constraints

    collection_constraints = {
        constraint.name for constraint in Collection.__table__.constraints
    }
    assert "ck_collections_chunk_size" in collection_constraints
    assert "ck_collections_chunk_overlap" in collection_constraints
    assert "ck_collections_overlap_less_than_size" in collection_constraints

    document_constraints = {
        constraint.name for constraint in Document.__table__.constraints
    }
    assert "ck_documents_status" in document_constraints
    assert "ck_documents_allowed_roles" in document_constraints
    assert "uq_documents_tenant_collection_hash" in document_constraints
    document_foreign_keys = {
        tuple(foreign_key.column_keys)
        for foreign_key in Document.__table__.foreign_key_constraints
    }
    assert ("tenant_id", "collection_id") in document_foreign_keys

    ingestion_constraints = {
        constraint.name for constraint in IngestionJob.__table__.constraints
    }
    assert "ck_ingestion_jobs_status" in ingestion_constraints
    assert "uq_ingestion_jobs_document" in ingestion_constraints

    idempotency_constraints = {
        constraint.name for constraint in IdempotencyKey.__table__.constraints
    }
    assert "uq_idempotency_tenant_route_key" in idempotency_constraints
    assert RateLimitBucket.__table__.c.bucket_key.unique

    assert "ix_documents_allowed_roles_gin" in {
        index.name for index in Document.__table__.indexes
    }
    assert "ix_ingestion_jobs_queued_run_after" in {
        index.name for index in IngestionJob.__table__.indexes
    }
    assert "uq_document_cleanup_outbox_tenant_document" in {
        constraint.name for constraint in DocumentCleanupOutbox.__table__.constraints
    }

    for table in (Tenant, User, SessionRecord, AuditEvent):
        assert all(column.name != "embedding" for column in table.__table__.columns)
    assert AuditEvent.__table__.c.tenant_id.nullable


def test_phase_three_models_declare_chunks_provenance_and_lease_fencing() -> None:
    assert "chunks" in Base.metadata.tables

    chunk_constraints = {constraint.name for constraint in Chunk.__table__.constraints}
    assert "ck_chunks_allowed_roles" in chunk_constraints
    assert "ck_chunks_embedding_dimension" in chunk_constraints
    assert "uq_chunks_tenant_document_index" in chunk_constraints

    chunk_foreign_keys = {
        tuple(foreign_key.column_keys)
        for foreign_key in Chunk.__table__.foreign_key_constraints
    }
    assert ("tenant_id", "document_id") in chunk_foreign_keys

    assert Chunk.__table__.c.embedding.type.dim == 384
    assert {
        "ix_chunks_tenant_document_index",
        "ix_chunks_allowed_roles_gin",
        "ix_chunks_content_tsv_gin",
        "ix_chunks_embedding_hnsw",
    } <= {index.name for index in Chunk.__table__.indexes}

    assert {
        "processing_started_at",
        "ready_at",
        "failed_at",
        "parser_version",
        "chunker_version",
        "embedding_revision",
    } <= {column.name for column in Document.__table__.columns}
    assert {
        "lease_token",
        "lease_expires_at",
        "last_heartbeat_at",
        "failure_code",
        "failure_message",
        "failed_at",
    } <= {column.name for column in IngestionJob.__table__.columns}


def test_phase_three_database_schema_has_vector_and_acl_indexes(test_engine) -> None:
    with test_engine.connect() as connection:
        chunk_columns = {
            row[0]
            for row in connection.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'chunks'
                    """
                )
            )
        }
        assert {
            "tenant_id",
            "document_id",
            "chunk_index",
            "content",
            "allowed_roles",
            "content_tsv",
            "embedding",
            "embedding_dimension",
            "embedding_input_hash",
        } <= chunk_columns

        vector_type = connection.scalar(
            text(
                """
                SELECT format_type(a.atttypid, a.atttypmod)
                FROM pg_attribute AS a
                JOIN pg_class AS c ON c.oid = a.attrelid
                WHERE c.relname = 'chunks' AND a.attname = 'embedding'
                """
            )
        )
        assert vector_type == "vector(384)"

        index_definitions = {
            row[0]: row[1]
            for row in connection.execute(
                text(
                    """
                    SELECT indexname, indexdef
                    FROM pg_indexes
                    WHERE schemaname = 'public' AND tablename = 'chunks'
                    """
                )
            )
        }
        assert (
            "USING gin (allowed_roles)"
            in index_definitions["ix_chunks_allowed_roles_gin"]
        )
        assert (
            "USING gin (content_tsv)" in index_definitions["ix_chunks_content_tsv_gin"]
        )
        assert (
            "USING hnsw (embedding vector_cosine_ops)"
            in index_definitions["ix_chunks_embedding_hnsw"]
        )
        assert "m='16'" in index_definitions["ix_chunks_embedding_hnsw"]
        assert "ef_construction='64'" in index_definitions["ix_chunks_embedding_hnsw"]

        foreign_keys = {
            row[0]: row[1]
            for row in connection.execute(
                text(
                    """
                    SELECT conname, pg_get_constraintdef(oid)
                    FROM pg_constraint
                    WHERE conrelid = 'chunks'::regclass AND contype = 'f'
                    """
                )
            )
        }
        assert (
            foreign_keys["fk_chunks_document_tenant"]
            == "FOREIGN KEY (tenant_id, document_id) REFERENCES "
            "documents(tenant_id, id) ON DELETE CASCADE"
        )


def test_database_extension_and_vector_scope(test_engine) -> None:
    with test_engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
            == "vector"
        )
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND udt_name = 'vector'
                """
                )
            )
            == 1
        )
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND indexdef ILIKE '%USING hnsw%'
                """
                )
            )
            == 1
        )


def test_audit_events_are_append_only_in_database(test_engine) -> None:
    with test_engine.begin() as connection:
        tenant_id = connection.scalar(
            text(
                """
                INSERT INTO tenants (name, slug)
                VALUES ('Schema Test', 'schema-test')
                RETURNING id
                """
            )
        )
        event_id = connection.scalar(
            text(
                """
                INSERT INTO audit_events
                    (tenant_id, actor_type, actor_id, action, result, request_id)
                VALUES (
                    :tenant_id, 'system', 'schema-test', 'schema.test', 'ok',
                    'schema-test'
                )
                RETURNING id
                """
            ),
            {"tenant_id": tenant_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("UPDATE audit_events SET result = 'changed' WHERE id = :event_id"),
            {"event_id": event_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM audit_events WHERE id = :event_id"),
            {"event_id": event_id},
        )

    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE tenants CASCADE"))


def test_content_foundation_constraints_and_atomic_relationships(test_engine) -> None:
    with test_engine.begin() as connection:
        tenant_id = connection.scalar(
            text(
                """
                INSERT INTO tenants (name, slug)
                VALUES ('Content Schema', 'content-schema')
                RETURNING id
                """
            )
        )
        other_tenant_id = connection.scalar(
            text(
                """
                INSERT INTO tenants (name, slug)
                VALUES ('Other Content Schema', 'other-content-schema')
                RETURNING id
                """
            )
        )
        collection_id = connection.scalar(
            text(
                """
                INSERT INTO collections (tenant_id, name)
                VALUES (:tenant_id, 'Policies')
                RETURNING id
                """
            ),
            {"tenant_id": tenant_id},
        )
        document_id = connection.scalar(
            text(
                """
                INSERT INTO documents (
                    tenant_id, collection_id, title, original_filename, mime_type,
                    size_bytes, content_hash, storage_key, allowed_roles
                )
                VALUES (
                    :tenant_id, :collection_id, 'Policy', 'policy.txt', 'text/plain',
                    12, :content_hash, :storage_key, ARRAY['public']::text[]
                )
                RETURNING id
                """
            ),
            {
                "tenant_id": tenant_id,
                "collection_id": collection_id,
                "content_hash": "a" * 64,
                "storage_key": f"{tenant_id}/{'a' * 64}",
            },
        )
        connection.execute(
            text(
                """
                INSERT INTO ingestion_jobs (tenant_id, document_id)
                VALUES (:tenant_id, :document_id)
                """
            ),
            {"tenant_id": tenant_id, "document_id": document_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO documents (
                    tenant_id, collection_id, title, original_filename, mime_type,
                    size_bytes, content_hash, storage_key, allowed_roles
                )
                VALUES (
                    :tenant_id, :collection_id, 'Wrong tenant', 'wrong.txt',
                    'text/plain', 12, :content_hash, :storage_key,
                    ARRAY['public']::text[]
                )
                """
            ),
            {
                "tenant_id": other_tenant_id,
                "collection_id": collection_id,
                "content_hash": "b" * 64,
                "storage_key": f"{other_tenant_id}/{'b' * 64}",
            },
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO documents (
                    tenant_id, collection_id, title, original_filename, mime_type,
                    size_bytes, content_hash, storage_key, allowed_roles
                )
                VALUES (
                    :tenant_id, :collection_id, 'Duplicate', 'duplicate.txt',
                    'text/plain', 12, :content_hash, :storage_key,
                    ARRAY['public']::text[]
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "collection_id": collection_id,
                "content_hash": "a" * 64,
                "storage_key": f"{tenant_id}/duplicate",
            },
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM collections WHERE id = :collection_id"),
            {"collection_id": collection_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO documents (
                    tenant_id, collection_id, title, original_filename, mime_type,
                    size_bytes, content_hash, storage_key, allowed_roles
                )
                VALUES (
                    :tenant_id, :collection_id, 'Empty ACL', 'empty.txt', 'text/plain',
                    12, :content_hash, :storage_key, ARRAY[]::text[]
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "collection_id": collection_id,
                "content_hash": "b" * 64,
                "storage_key": f"{tenant_id}/{'b' * 64}",
            },
        )

    with test_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO idempotency_keys (
                    tenant_id, route, key, request_hash, response_status,
                    response_body, expires_at
                )
                VALUES (
                    :tenant_id, '/v1/collections', 'schema-key', :request_hash,
                    201, '{}'::jsonb, now() + interval '1 day'
                )
                """
            ),
            {"tenant_id": tenant_id, "request_hash": "c" * 64},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO idempotency_keys (
                    tenant_id, route, key, request_hash, response_status,
                    response_body, expires_at
                )
                VALUES (
                    :tenant_id, '/v1/collections', 'schema-key', :request_hash,
                    201, '{}'::jsonb, now() + interval '1 day'
                )
                """
            ),
            {"tenant_id": tenant_id, "request_hash": "d" * 64},
        )

    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE tenants CASCADE"))
