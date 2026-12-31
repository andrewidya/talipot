from functools import lru_cache
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql+psycopg://talipot:talipot_dev@localhost:5433/talipot"
DEVELOPMENT_SECRETS = {"development-only-change-me", "change-me"}
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
EMBEDDING_DIMENSION = 384
EMBEDDING_PREFIX = "passage: "
QUERY_EMBEDDING_PREFIX = "query: "
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3-int8"
RERANKER_REVISION = "6f5ff65298512715a1e669753bc754d2bc8f367b"
RERANKER_ARTIFACT_PATH = ".data/models/bge-reranker-v2-m3-int8"
RERANKER_MANIFEST_PATH = ".data/models/bge-reranker-v2-m3-int8/manifest.json"


class Settings(BaseSettings):
    app_env: str = "development"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    database_url: str = DEFAULT_DATABASE_URL
    session_secret: SecretStr = SecretStr("development-only-change-me")
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    session_cookie_name: str = "talipot_session"
    session_idle_hours: int = 12
    session_absolute_days: int = 7
    session_heartbeat_minutes: int = 5
    request_body_max_bytes: int = Field(default=64 * 1024, gt=0, le=10 * 1024 * 1024)
    storage_backend: str = "local"
    storage_path: str = ".data/documents"
    upload_max_bytes: int = Field(default=25 * 1024 * 1024, gt=0, le=25 * 1024 * 1024)
    metadata_max_bytes: int = Field(default=8192, gt=0, le=8192)
    idempotency_ttl_hours: int = Field(default=24, gt=0, le=168)
    idempotency_key_max_length: int = Field(default=128, gt=0, le=128)
    collection_name_max_length: int = Field(default=120, gt=0, le=120)
    collection_chunk_size_default: int = Field(default=512, ge=128, le=2048)
    collection_chunk_overlap_default: int = Field(default=64, ge=0, le=512)
    worker_concurrency: int = Field(default=2, ge=1, le=16)
    worker_poll_interval_seconds: float = Field(default=1.0, gt=0, le=60)
    worker_heartbeat_interval_seconds: int = Field(default=15, ge=1, le=300)
    worker_liveness_timeout_seconds: int = Field(default=60, ge=5, le=3600)
    worker_supervisor_restart_backoff_seconds: int = Field(default=5, ge=1, le=300)
    cleanup_worker_concurrency: int = Field(default=1, ge=1, le=16)
    cleanup_poll_interval_seconds: float = Field(default=1.0, gt=0, le=60)
    cleanup_lease_seconds: int = Field(default=300, ge=30, le=3600)
    cleanup_retry_base_seconds: int = Field(default=30, ge=1, le=3600)
    cleanup_retry_max_seconds: int = Field(default=3600, ge=1, le=86400)
    ingestion_lease_seconds: int = Field(default=300, ge=30, le=3600)
    ingestion_stale_timeout_seconds: int = Field(default=900, gt=300, le=86400)
    ingestion_max_attempts: int = Field(default=3, ge=1, le=10)
    ingestion_retry_base_seconds: int = Field(default=30, ge=1, le=3600)
    ingestion_retry_max_seconds: int = Field(default=3600, ge=1, le=86400)
    parser_max_bytes: int = Field(default=25 * 1024 * 1024, gt=0, le=25 * 1024 * 1024)
    parser_timeout_seconds: int = Field(default=120, ge=1, le=600)
    parser_max_blocks: int = Field(default=10_000, ge=1, le=100_000)
    chunker_max_chunks: int = Field(default=10_000, ge=1, le=100_000)
    chunker_version: str = Field(default="chunker-v1", min_length=1, max_length=64)
    embedding_batch_size: int = Field(default=32, ge=1, le=128)
    embedding_max_tokens: int = Field(default=8192, ge=1, le=8192)
    embedding_model: str = Field(default=EMBEDDING_MODEL, min_length=1, max_length=128)
    embedding_revision: str = Field(
        default=EMBEDDING_REVISION, min_length=1, max_length=128
    )
    embedding_dimension: int = Field(
        default=EMBEDDING_DIMENSION,
        ge=EMBEDDING_DIMENSION,
        le=EMBEDDING_DIMENSION,
    )
    embedding_prefix: str = Field(default=EMBEDDING_PREFIX, min_length=1, max_length=32)
    embedding_model_path: str = Field(
        default=".data/models/multilingual-e5-small", min_length=1, max_length=512
    )
    embedding_manifest_path: str = Field(
        default=".data/models/multilingual-e5-small/manifest.json",
        min_length=1,
        max_length=512,
    )
    reranker_model: str = Field(default=RERANKER_MODEL, min_length=1, max_length=128)
    reranker_revision: str = Field(
        default=RERANKER_REVISION, min_length=1, max_length=128
    )
    reranker_artifact_path: str = Field(
        default=RERANKER_ARTIFACT_PATH, min_length=1, max_length=512
    )
    reranker_manifest_path: str = Field(
        default=RERANKER_MANIFEST_PATH, min_length=1, max_length=512
    )
    reranker_batch_size: int = Field(default=16, ge=1, le=64)
    retrieval_rate_limit_attempts: int = Field(default=30, ge=1, le=1000)
    retrieval_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    invitation_expiry_days: int = 7
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 900
    invitation_rate_limit_attempts: int = 10
    invitation_rate_limit_window_seconds: int = 900
    password_console_rate_limit_attempts: int = 10
    password_console_rate_limit_window_seconds: int = 900
    password_reset_confirmation_rate_limit_attempts: int = 10
    password_reset_confirmation_rate_limit_window_seconds: int = 900
    upload_rate_limit_attempts: int = 30
    upload_rate_limit_window_seconds: int = 900
    api_key_rate_limit_attempts: int = Field(default=120, ge=1, le=10_000)
    api_key_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_ingestion_configuration(self) -> Self:
        errors: list[str] = []
        if self.parser_max_bytes > self.upload_max_bytes:
            errors.append("PARSER_MAX_BYTES cannot exceed UPLOAD_MAX_BYTES")
        if self.ingestion_stale_timeout_seconds <= self.ingestion_lease_seconds:
            errors.append(
                "INGESTION_STALE_TIMEOUT_SECONDS must exceed INGESTION_LEASE_SECONDS"
            )
        if self.ingestion_retry_max_seconds < self.ingestion_retry_base_seconds:
            errors.append(
                "INGESTION_RETRY_MAX_SECONDS must be at least "
                "INGESTION_RETRY_BASE_SECONDS"
            )
        if self.cleanup_retry_max_seconds < self.cleanup_retry_base_seconds:
            errors.append(
                "CLEANUP_RETRY_MAX_SECONDS must be at least CLEANUP_RETRY_BASE_SECONDS"
            )
        errors.extend(_validate_model_profiles(self))
        if errors:
            raise ValueError("Invalid ingestion configuration: " + "; ".join(errors))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.app_env.lower() == "production"

    def validate_production(self) -> None:
        if self.app_env.lower() != "production":
            return

        errors: list[str] = []
        secret = self.session_secret.get_secret_value()
        if secret in DEVELOPMENT_SECRETS or len(secret) < 32:
            errors.append(
                "SESSION_SECRET must be a non-placeholder value of at least "
                "32 characters"
            )
        if self.database_url == DEFAULT_DATABASE_URL:
            errors.append("DATABASE_URL must be explicitly configured for production")
        for name, value in (
            ("APP_BASE_URL", self.app_base_url),
            ("API_BASE_URL", self.api_base_url),
        ):
            parsed = urlsplit(value)
            if parsed.scheme != "https" or not parsed.netloc:
                errors.append(f"{name} must be an HTTPS origin in production")
        origins = self.cors_origin_list
        if not origins or "*" in origins:
            errors.append("CORS_ORIGINS must be a non-empty explicit allowlist")
        elif any(urlsplit(origin).scheme != "https" for origin in origins):
            errors.append("CORS_ORIGINS must contain only HTTPS origins in production")
        if not self.effective_cookie_secure:
            errors.append("secure session cookies are required in production")
        if errors:
            raise ValueError("Invalid production configuration: " + "; ".join(errors))


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _validate_model_profiles(settings: Settings) -> list[str]:
    errors: list[str] = []
    if settings.embedding_model != EMBEDDING_MODEL:
        errors.append("EMBEDDING_MODEL is not an approved profile")
    if settings.embedding_revision != EMBEDDING_REVISION:
        errors.append("EMBEDDING_REVISION is not the approved profile revision")
    if settings.embedding_dimension != EMBEDDING_DIMENSION:
        errors.append(f"EMBEDDING_DIMENSION must be {EMBEDDING_DIMENSION}")
    if settings.embedding_prefix != EMBEDDING_PREFIX:
        errors.append("EMBEDDING_PREFIX must be 'passage: '")
    if settings.reranker_model != RERANKER_MODEL:
        errors.append("RERANKER_MODEL is not an approved profile")
    if settings.reranker_revision != RERANKER_REVISION:
        errors.append("RERANKER_REVISION is not the approved profile revision")
    return errors
