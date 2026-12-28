import pytest
from pydantic import ValidationError

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
    Settings,
)


def test_phase_three_settings_have_bounded_defaults() -> None:
    settings = Settings()

    assert settings.worker_concurrency == 2
    assert settings.ingestion_lease_seconds == 300
    assert settings.ingestion_stale_timeout_seconds == 900
    assert settings.ingestion_max_attempts == 3
    assert settings.parser_max_blocks == 10_000
    assert settings.chunker_max_chunks == 10_000
    assert settings.embedding_batch_size == 32
    assert settings.embedding_model == EMBEDDING_MODEL
    assert settings.embedding_revision == EMBEDDING_REVISION
    assert settings.embedding_dimension == EMBEDDING_DIMENSION
    assert settings.embedding_prefix == EMBEDDING_PREFIX
    assert settings.embedding_model_path.endswith("multilingual-e5-small")
    assert settings.embedding_manifest_path.endswith(
        "multilingual-e5-small/manifest.json"
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"worker_concurrency": 0},
        {"worker_concurrency": 17},
        {"ingestion_lease_seconds": 29},
        {"parser_timeout_seconds": 0},
        {"parser_timeout_seconds": 601},
        {"parser_max_blocks": 100_001},
        {"chunker_max_chunks": 0},
        {"embedding_batch_size": 129},
        {"embedding_max_tokens": 8193},
    ],
)
def test_phase_three_settings_reject_values_outside_safe_bounds(
    overrides: dict[str, int],
) -> None:
    with pytest.raises(ValidationError):
        Settings(**overrides)


def test_phase_three_settings_reject_incompatible_runtime_values() -> None:
    with pytest.raises(ValidationError):
        Settings(
            ingestion_lease_seconds=300,
            ingestion_stale_timeout_seconds=300,
        )

    with pytest.raises(ValidationError):
        Settings(
            ingestion_retry_base_seconds=100,
            ingestion_retry_max_seconds=99,
        )

    with pytest.raises(ValidationError):
        Settings(
            cleanup_retry_base_seconds=100,
            cleanup_retry_max_seconds=99,
        )

    with pytest.raises(ValidationError):
        Settings(parser_max_bytes=10, upload_max_bytes=9)


def test_production_configuration_rejects_unapproved_embedding_profile() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", embedding_model="unapproved-model")

    with pytest.raises(ValidationError):
        Settings(app_env="production", embedding_prefix="query: ")
