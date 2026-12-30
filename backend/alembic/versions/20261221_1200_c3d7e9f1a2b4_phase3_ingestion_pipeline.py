"""add phase 3 ingestion pipeline schema

Revision ID: c3d7e9f1a2b4
Revises: 6d4e8a1c7b2f
Create Date: 2026-12-21 12:00:00

"""

from collections.abc import Sequence

import pgvector.sqlalchemy  # noqa: F401
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3d7e9f1a2b4"
down_revision: str | Sequence[str] | None = "6d4e8a1c7b2f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column(
        "documents",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "documents", sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "documents", sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("documents", sa.Column("parser_version", sa.String(64)))
    op.add_column("documents", sa.Column("chunker_version", sa.String(64)))
    op.add_column("documents", sa.Column("embedding_model", sa.String(128)))
    op.add_column("documents", sa.Column("embedding_revision", sa.String(128)))
    op.add_column("documents", sa.Column("embedding_dimension", sa.Integer()))
    op.add_column("documents", sa.Column("embedding_prefix", sa.String(32)))
    op.create_check_constraint(
        "ck_documents_embedding_dimension",
        "documents",
        "embedding_dimension IS NULL OR embedding_dimension = 384",
    )
    op.create_check_constraint(
        "ck_documents_embedding_prefix",
        "documents",
        "embedding_prefix IS NULL OR embedding_prefix = 'passage: '",
    )

    op.add_column("ingestion_jobs", sa.Column("lease_token", sa.UUID(), nullable=True))
    op.add_column(
        "ingestion_jobs",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("ingestion_jobs", sa.Column("failure_code", sa.String(64)))
    op.add_column("ingestion_jobs", sa.Column("failure_message", sa.String(256)))
    op.add_column("ingestion_jobs", sa.Column("failed_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_ingestion_jobs_processing_lease",
        "ingestion_jobs",
        ["status", "lease_expires_at"],
        postgresql_where=sa.text("status = 'processing'"),
    )

    op.create_table(
        "chunks",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("allowed_roles", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column(
            "heading_path",
            postgresql.ARRAY(sa.String()),
            server_default=sa.text("ARRAY[]::text[]"),
            nullable=False,
        ),
        sa.Column("source_start", sa.Integer(), nullable=False),
        sa.Column("source_end", sa.Integer(), nullable=False),
        sa.Column("block_types", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("content_token_count", sa.Integer(), nullable=False),
        sa.Column("embedding_token_count", sa.Integer(), nullable=False),
        sa.Column("parser_version", sa.String(64), nullable=False),
        sa.Column("chunker_version", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(384), nullable=False),
        sa.Column("embedding_model", sa.String(128), nullable=False),
        sa.Column("embedding_revision", sa.String(128), nullable=False),
        sa.Column(
            "embedding_dimension",
            sa.Integer(),
            server_default=sa.text("384"),
            nullable=False,
        ),
        sa.Column(
            "embedding_prefix",
            sa.String(32),
            server_default=sa.text("'passage: '"),
            nullable=False,
        ),
        sa.Column("embedding_input_hash", sa.String(64), nullable=False),
        sa.Column(
            "content_tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple'::regconfig, content)", persisted=True),
            nullable=False,
        ),
        sa.CheckConstraint("chunk_index >= 0", name="ck_chunks_index_nonnegative"),
        sa.CheckConstraint(
            "cardinality(allowed_roles) > 0", name="ck_chunks_allowed_roles"
        ),
        sa.CheckConstraint("content_token_count >= 0", name="ck_chunks_content_tokens"),
        sa.CheckConstraint(
            "embedding_token_count >= 0", name="ck_chunks_embedding_tokens"
        ),
        sa.CheckConstraint(
            "source_start <= source_end", name="ck_chunks_source_offsets"
        ),
        sa.CheckConstraint(
            "(page_start IS NULL AND page_end IS NULL) OR "
            "(page_start IS NOT NULL AND page_end IS NOT NULL AND page_start <= page_end)",
            name="ck_chunks_page_range",
        ),
        sa.CheckConstraint(
            "embedding_dimension = 384", name="ck_chunks_embedding_dimension"
        ),
        sa.CheckConstraint(
            "embedding_prefix = 'passage: '", name="ck_chunks_embedding_prefix"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_chunks_document_tenant",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "document_id",
            "chunk_index",
            name="uq_chunks_tenant_document_index",
        ),
    )
    op.create_index(
        "ix_chunks_tenant_document_index",
        "chunks",
        ["tenant_id", "document_id", "chunk_index"],
    )
    op.create_index(
        "ix_chunks_allowed_roles_gin",
        "chunks",
        ["allowed_roles"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_chunks_content_tsv_gin",
        "chunks",
        ["content_tsv"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_chunks_embedding_hnsw",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_with={"m": 16, "ef_construction": 64},
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_embedding_hnsw", table_name="chunks")
    op.drop_index("ix_chunks_content_tsv_gin", table_name="chunks")
    op.drop_index("ix_chunks_allowed_roles_gin", table_name="chunks")
    op.drop_index("ix_chunks_tenant_document_index", table_name="chunks")
    op.drop_table("chunks")

    op.drop_index("ix_ingestion_jobs_processing_lease", table_name="ingestion_jobs")
    for column in (
        "failed_at",
        "failure_message",
        "failure_code",
        "last_heartbeat_at",
        "lease_expires_at",
        "lease_token",
    ):
        op.drop_column("ingestion_jobs", column)

    op.drop_constraint("ck_documents_embedding_prefix", "documents", type_="check")
    op.drop_constraint("ck_documents_embedding_dimension", "documents", type_="check")
    for column in (
        "embedding_prefix",
        "embedding_dimension",
        "embedding_revision",
        "embedding_model",
        "chunker_version",
        "parser_version",
        "failed_at",
        "ready_at",
        "processing_started_at",
    ):
        op.drop_column("documents", column)
