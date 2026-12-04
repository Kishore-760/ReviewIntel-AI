from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ReviewIntel AI API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./reviewintel.db"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    log_level: str = "INFO"
    supabase_url: str | None = None
    google_play_package_name: str | None = None
    google_play_service_account_json: SecretStr | None = None
    apple_app_id: str | None = None
    apple_issuer_id: str | None = None
    apple_key_id: str | None = None
    apple_private_key: SecretStr | None = None
    reddit_client_id: SecretStr | None = None
    reddit_client_secret: SecretStr | None = None
    reddit_refresh_token: SecretStr | None = None
    reddit_user_agent: str = "ReviewIntelAI/1.0 (authorized review analysis)"
    youtube_api_key: SecretStr | None = None
    trustpilot_api_key: SecretStr | None = None
    trustpilot_api_base_url: str = "https://api.trustpilot.com/v1"
    review_provider_base_url: str | None = None
    review_provider_api_key: SecretStr | None = None
    sentiment_backend: Literal["lexicon", "transformers"] = "lexicon"
    sentiment_model_name: str = "distilbert-base-uncased-finetuned-sst-2-english"
    sentiment_confidence_threshold: float = Field(default=0.70, gt=0.5, le=1.0)
    report_storage_dir: str = "./generated_reports"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
