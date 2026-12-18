from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://rag_brain:rag_brain_dev@localhost:5433/rag_brain"
)
DEVELOPMENT_SECRETS = {"development-only-change-me", "change-me"}


class Settings(BaseSettings):
    app_env: str = "development"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    database_url: str = DEFAULT_DATABASE_URL
    session_secret: SecretStr = SecretStr("development-only-change-me")
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    session_cookie_name: str = "rag_session"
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
    invitation_expiry_days: int = 7
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 900
    invitation_rate_limit_attempts: int = 10
    invitation_rate_limit_window_seconds: int = 900
    upload_rate_limit_attempts: int = 30
    upload_rate_limit_window_seconds: int = 900

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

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
