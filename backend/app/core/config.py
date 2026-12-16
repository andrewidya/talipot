from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    database_url: str = (
        "postgresql+psycopg://rag_brain:rag_brain_dev@localhost:5433/rag_brain"
    )
    session_secret: SecretStr = SecretStr("development-only-change-me")
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    session_cookie_name: str = "rag_session"
    session_idle_hours: int = 12
    session_absolute_days: int = 7
    invitation_expiry_days: int = 7
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 900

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
