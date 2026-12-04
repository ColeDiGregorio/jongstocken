"""Settings loaded from environment variables and the repo-root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://jongstocken:jongstocken@localhost:5432/jongstocken"
    tiingo_api_key: SecretStr = SecretStr("")
    price_provider: Literal["tiingo", "fake"] = "fake"
    dev_user_email: str | None = None
    env: Literal["dev", "prod"] = "dev"
    tiingo_hourly_cap: int = 40
    tiingo_daily_cap: int = 900

    # Cloudflare Access emails of the three players, synced into participants on api start.
    player_email_cole: str = "cole@example.com"
    player_email_jon: str = "jon@example.com"
    player_email_aditya: str = "aditya@example.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
