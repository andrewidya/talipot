from sqlalchemy import select

from talipot.models.api_key import ApiKey
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob


def test_release_fixtures_are_complete_and_tenant_scoped(
    db_session, release_fixtures
) -> None:
    assert set(release_fixtures) == {"a", "b"}
    assert len({fixture.tenant.id for fixture in release_fixtures.values()}) == 2

    for fixture in release_fixtures.values():
        assert set(fixture.users) == {"owner", "admin", "editor", "viewer"}
        assert len(fixture.collections) == 2
        assert {document.status for document in fixture.documents} == {
            "ready",
            "queued",
        }
        assert set(fixture.keys) == {
            "read",
            "ingest",
            "revoked",
            "expired",
        }
        assert len(fixture.chunks) == 1
        assert fixture.chunks[0].tenant_id == fixture.tenant.id

    tenant_ids = [fixture.tenant.id for fixture in release_fixtures.values()]
    assert len(set(tenant_ids)) == 2
    assert db_session.scalar(
        select(Collection).where(Collection.tenant_id == tenant_ids[0])
    )
    assert db_session.scalar(
        select(Document).where(Document.tenant_id == tenant_ids[1])
    )
    assert db_session.scalar(select(Chunk).where(Chunk.tenant_id == tenant_ids[0]))
    assert db_session.scalar(
        select(IngestionJob).where(IngestionJob.tenant_id == tenant_ids[1])
    )
    assert db_session.scalar(select(ApiKey).where(ApiKey.tenant_id == tenant_ids[0]))
