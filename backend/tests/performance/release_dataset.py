from __future__ import annotations

import hashlib
from dataclasses import dataclass
from uuid import UUID, uuid4

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
)
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.tenant import Tenant

TENANT_COUNT = 5
DOCUMENT_COUNT = 1_000
CHUNK_COUNT = 10_000
DOCUMENTS_PER_TENANT = DOCUMENT_COUNT // TENANT_COUNT
CHUNKS_PER_DOCUMENT = CHUNK_COUNT // DOCUMENT_COUNT


@dataclass(frozen=True)
class ReleaseDataset:
    tenant_ids: tuple[UUID, ...]
    collection_ids: tuple[UUID, ...]
    document_ids: tuple[UUID, ...]
    chunk_ids: tuple[UUID, ...]


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def generate_release_dataset(db_session) -> ReleaseDataset:
    """Insert the bounded release fixture without customer content or secrets."""
    tenant_ids = tuple(uuid4() for _ in range(TENANT_COUNT))
    collection_ids = tuple(uuid4() for _ in range(TENANT_COUNT))
    document_ids = tuple(uuid4() for _ in range(DOCUMENT_COUNT))
    chunk_ids = tuple(uuid4() for _ in range(CHUNK_COUNT))
    tenants = [
        Tenant(
            id=tenant_id,
            name=f"Performance Tenant {index}",
            slug=f"performance-{index}",
        )
        for index, tenant_id in enumerate(tenant_ids)
    ]
    collections = [
        Collection(
            id=collection_id,
            tenant_id=tenant_id,
            name=f"Performance Collection {index}",
            chunk_size=512,
            chunk_overlap=64,
        )
        for index, (tenant_id, collection_id) in enumerate(
            zip(tenant_ids, collection_ids, strict=True)
        )
    ]
    documents: list[Document] = []
    for document_index, document_id in enumerate(document_ids):
        tenant_index = document_index // DOCUMENTS_PER_TENANT
        documents.append(
            Document(
                id=document_id,
                tenant_id=tenant_ids[tenant_index],
                collection_id=collection_ids[tenant_index],
                title=f"Release document {document_index}",
                original_filename=f"release-{document_index}.txt",
                mime_type="text/plain",
                size_bytes=128,
                content_hash=f"{document_index:064x}",
                storage_key=(f"performance/{tenant_ids[tenant_index]}/{document_id}"),
                status="ready",
                allowed_roles=["eng"] if document_index % 10 == 0 else ["public"],
                document_metadata={"fixture": "performance"},
                parser_version="performance-parser-v1",
                chunker_version="performance-chunker-v1",
                embedding_model=EMBEDDING_MODEL,
                embedding_revision=EMBEDDING_REVISION,
                embedding_dimension=EMBEDDING_DIMENSION,
                embedding_prefix=EMBEDDING_PREFIX,
            )
        )
    db_session.add_all([*tenants, *collections, *documents])
    db_session.flush()

    embedding = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
    chunks: list[Chunk] = []
    for chunk_index, chunk_id in enumerate(chunk_ids):
        document_index = chunk_index // CHUNKS_PER_DOCUMENT
        content = f"release retrieval document {document_index} chunk {chunk_index}"
        chunks.append(
            Chunk(
                id=chunk_id,
                tenant_id=documents[document_index].tenant_id,
                document_id=document_ids[document_index],
                chunk_index=chunk_index % CHUNKS_PER_DOCUMENT,
                content=content,
                allowed_roles=documents[document_index].allowed_roles,
                heading_path=[],
                source_start=0,
                source_end=len(content),
                block_types=["paragraph"],
                content_token_count=6,
                embedding_token_count=6,
                parser_version="performance-parser-v1",
                chunker_version="performance-chunker-v1",
                content_hash=_content_hash(content),
                embedding=embedding,
                embedding_model=EMBEDDING_MODEL,
                embedding_revision=EMBEDDING_REVISION,
                embedding_dimension=EMBEDDING_DIMENSION,
                embedding_prefix=EMBEDDING_PREFIX,
                embedding_input_hash=_content_hash(f"passage: {content}"),
            )
        )
    db_session.add_all(chunks)
    db_session.commit()
    return ReleaseDataset(
        tenant_ids=tenant_ids,
        collection_ids=collection_ids,
        document_ids=document_ids,
        chunk_ids=chunk_ids,
    )
