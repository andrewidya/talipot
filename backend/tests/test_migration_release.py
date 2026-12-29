from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import inspect, text

from alembic import command
from talipot.core.release_checks import require_disposable_database_url


def _alembic_config() -> Config:
    return Config(str(Path(__file__).parents[1] / "alembic.ini"))


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        ("postgresql+psycopg://user:pass@localhost/talipot_test", True),
        ("postgresql://user:pass@localhost/test_talipot_test", True),
        ("postgresql+psycopg://user:pass@localhost/talipot", False),
        ("sqlite:///talipot_test.db", False),
    ],
)
def test_release_migration_database_guard(database_url: str, expected: bool) -> None:
    if expected:
        assert require_disposable_database_url(database_url) == database_url
    else:
        with pytest.raises(ValueError):
            require_disposable_database_url(database_url)


@pytest.mark.integration
def test_release_migration_round_trip_and_indexes(test_engine) -> None:
    config = _alembic_config()
    command.downgrade(config, "base")

    with test_engine.connect() as connection:
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name != 'alembic_version'
                """
                )
            )
            == 0
        )

    command.upgrade(config, "head")

    inspector = inspect(test_engine)
    assert "chunks" in inspector.get_table_names()
    assert "documents" in inspector.get_table_names()

    index_names = {index["name"] for index in inspector.get_indexes("chunks")}
    assert {
        "ix_chunks_tenant_document_index",
        "ix_chunks_allowed_roles_gin",
        "ix_chunks_content_tsv_gin",
        "ix_chunks_embedding_hnsw",
    } <= index_names

    with test_engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
            )
            == 1
        )
        hnsw_definition = connection.scalar(
            text(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE indexname = 'ix_chunks_embedding_hnsw'
                """
            )
        )
        assert "hnsw" in hnsw_definition.lower()
        assert "vector_cosine_ops" in hnsw_definition

    assert {
        "uq_collections_tenant_name_normalized",
        "ix_collections_tenant_created",
    } <= {index["name"] for index in inspector.get_indexes("collections")}
