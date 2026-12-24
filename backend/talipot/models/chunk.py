import uuid
from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from talipot.db.base import Base

if TYPE_CHECKING:
    from talipot.models.document import Document
    from talipot.models.tenant import Tenant


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="ck_chunks_index_nonnegative"),
        CheckConstraint(
            "cardinality(allowed_roles) > 0", name="ck_chunks_allowed_roles"
        ),
        CheckConstraint("content_token_count >= 0", name="ck_chunks_content_tokens"),
        CheckConstraint(
            "embedding_token_count >= 0", name="ck_chunks_embedding_tokens"
        ),
        CheckConstraint("source_start <= source_end", name="ck_chunks_source_offsets"),
        CheckConstraint(
            "(page_start IS NULL AND page_end IS NULL) OR ("
            "page_start IS NOT NULL AND page_end IS NOT NULL AND "
            "page_start <= page_end)",
            name="ck_chunks_page_range",
        ),
        CheckConstraint(
            "embedding_dimension = 384", name="ck_chunks_embedding_dimension"
        ),
        CheckConstraint(
            "embedding_prefix = 'passage: '", name="ck_chunks_embedding_prefix"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_chunks_document_tenant",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id",
            "document_id",
            "chunk_index",
            name="uq_chunks_tenant_document_index",
        ),
        Index(
            "ix_chunks_tenant_document_index",
            "tenant_id",
            "document_id",
            "chunk_index",
        ),
        Index(
            "ix_chunks_allowed_roles_gin",
            "allowed_roles",
            postgresql_using="gin",
        ),
        Index("ix_chunks_content_tsv_gin", "content_tsv", postgresql_using="gin"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_roles: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    heading_path: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, server_default=text("ARRAY[]::text[]")
    )
    source_start: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end: Mapped[int] = mapped_column(Integer, nullable=False)
    block_types: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    content_token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_version: Mapped[str] = mapped_column(String(64), nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_revision: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("384")
    )
    embedding_prefix: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'passage: '")
    )
    embedding_input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple'::regconfig, content)", persisted=True),
        nullable=False,
    )

    tenant: Mapped[Tenant] = relationship(back_populates="chunks")
    document: Mapped[Document] = relationship(
        back_populates="chunks", overlaps="tenant"
    )
