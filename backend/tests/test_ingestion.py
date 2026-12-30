from uuid import uuid4

from sqlalchemy import select

from talipot.core.config import EMBEDDING_DIMENSION
from talipot.core.ml_models import EmbeddingProfile, EmbeddingRuntime
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.services.embeddings import EmbeddingGenerationError, EmbeddingService
from talipot.services.ingestion import (
    claim_next_job,
    process_claimed_job,
    request_reprocessing,
)
from tests.test_embeddings import FakeModel
from tests.test_worker_queue import _seed_job


class MemoryStorage:
    def __init__(self, content: bytes):
        self.content = content

    def read(self, _storage_key: str, *, max_bytes: int) -> bytes:
        assert len(self.content) <= max_bytes
        return self.content


def _embedding_service() -> EmbeddingService:
    profile = EmbeddingProfile(
        model="intfloat/multilingual-e5-small",
        revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
        dimension=EMBEDDING_DIMENSION,
        prefix="passage: ",
    )
    return EmbeddingService(EmbeddingRuntime(FakeModel(), profile))


def test_successful_ingestion_replaces_chunks_atomically(
    test_engine, db_session
) -> None:
    tenant_id, document_id, _ = _seed_job(test_engine)
    lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert lease is not None

    outcome = process_claimed_job(
        db_session,
        lease=lease,
        storage=MemoryStorage(b"First paragraph.\n\nSecond paragraph."),
        embedding_service=_embedding_service(),
    )

    assert outcome.status == "ready"
    document = db_session.get(Document, document_id)
    job = db_session.scalar(
        select(IngestionJob).where(IngestionJob.document_id == document_id)
    )
    chunks = db_session.scalars(
        select(Chunk).where(Chunk.document_id == document_id)
    ).all()
    assert document.status == "ready"
    assert job.status == "ready"
    assert len(chunks) == 1
    assert all(chunk.allowed_roles == ["public"] for chunk in chunks)
    assert all(len(chunk.embedding) == EMBEDDING_DIMENSION for chunk in chunks)


def test_embedding_failure_does_not_commit_partial_chunks(
    test_engine, db_session
) -> None:
    tenant_id, document_id, _ = _seed_job(test_engine)
    lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert lease is not None

    class BrokenStorage(MemoryStorage):
        def read(self, _storage_key: str, *, max_bytes: int) -> bytes:
            raise OSError("private path must not escape")

    outcome = process_claimed_job(
        db_session,
        lease=lease,
        storage=BrokenStorage(b"ignored"),
        embedding_service=_embedding_service(),
    )

    assert outcome.status == "queued"
    assert (
        db_session.scalars(select(Chunk).where(Chunk.document_id == document_id)).all()
        == []
    )
    assert db_session.get(Document, document_id).status == "queued"


def test_lost_lease_stops_processing_without_failure_transition(
    test_engine, db_session
) -> None:
    tenant_id, document_id, job_id = _seed_job(test_engine)
    lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert lease is not None

    outcome = process_claimed_job(
        db_session,
        lease=lease,
        storage=MemoryStorage(b"Content."),
        embedding_service=_embedding_service(),
        lease_lost=lambda: True,
    )

    assert outcome.status == "stale"
    assert db_session.get(Document, document_id).status == "processing"
    job = db_session.get(IngestionJob, job_id)
    assert job.status == "processing"
    assert (
        db_session.scalars(select(Chunk).where(Chunk.document_id == document_id)).all()
        == []
    )


def test_reindex_replaces_the_previous_chunk_set_atomically(
    test_engine, db_session
) -> None:
    tenant_id, document_id, _ = _seed_job(test_engine)
    lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert lease is not None
    assert (
        process_claimed_job(
            db_session,
            lease=lease,
            storage=MemoryStorage(b"Original content."),
            embedding_service=_embedding_service(),
        ).status
        == "ready"
    )

    request_reprocessing(
        db_session,
        principal=Principal(uuid4(), tenant_id, "owner", ("public",)),
        document_id=document_id,
        action="reindex",
    )
    db_session.commit()
    new_lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert new_lease is not None
    outcome = process_claimed_job(
        db_session,
        lease=new_lease,
        storage=MemoryStorage(b"Replacement content."),
        embedding_service=_embedding_service(),
    )

    assert outcome.status == "ready"
    contents = db_session.scalars(
        select(Chunk.content).where(Chunk.document_id == document_id)
    ).all()
    assert contents == ["Replacement content."]


def test_failed_reindex_keeps_previous_chunks(db_session, test_engine) -> None:
    tenant_id, document_id, _ = _seed_job(test_engine)
    lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert lease is not None
    assert (
        process_claimed_job(
            db_session,
            lease=lease,
            storage=MemoryStorage(b"Original content."),
            embedding_service=_embedding_service(),
        ).status
        == "ready"
    )
    request_reprocessing(
        db_session,
        principal=Principal(uuid4(), tenant_id, "owner", ("public",)),
        document_id=document_id,
        action="reindex",
    )
    db_session.commit()
    new_lease = claim_next_job(db_session, tenant_id=tenant_id)
    assert new_lease is not None

    class BrokenEmbedding:
        def embed(self, _inputs):
            raise EmbeddingGenerationError("model unavailable")

    outcome = process_claimed_job(
        db_session,
        lease=new_lease,
        storage=MemoryStorage(b"Replacement content."),
        embedding_service=BrokenEmbedding(),
    )

    assert outcome.status == "queued"
    contents = db_session.scalars(
        select(Chunk.content).where(Chunk.document_id == document_id)
    ).all()
    assert contents == ["Original content."]
