from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_name: str = "Secondhand Marketplace API"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/secondhand_marketplace"
    jwt_secret_key: str = "change-me-in-dev-please-use-at-least-32-bytes"
    access_token_expire_minutes: int = 120
    backend_cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    ai_service_url: str = "http://localhost:8002"
    ai_confidence_threshold: float = 0.5

    environment: str = "development"
    enable_mock_emails: bool | None = None

    # SMTP Configuration for Real Emails
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None

    @property
    def mock_emails_enabled(self) -> bool:
        return (
            self.enable_mock_emails
            if self.enable_mock_emails is not None
            else (self.environment.lower() != "production")
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
