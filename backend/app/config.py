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

    # Cloudflare Access application (Zero Trust dashboard). When both are set, every player
    # request must carry a valid Access JWT (Cf-Access-Jwt-Assertion); required in prod
    # (decided by Cole 2026-12-03, phase 9).
    cf_access_team_domain: str = ""  # e.g. yourteam.cloudflareaccess.com
    cf_access_aud: str = ""  # the application's Audience (AUD) tag

    # Finnhub, for the Research section only (context/RESEARCH_PLAN.md). Optional: without
    # it Research answers 503 research_not_configured and the game is unaffected.
    finnhub_api_key: SecretStr = SecretStr("")

    @property
    def access_jwt_configured(self) -> bool:
        return bool(self.cf_access_team_domain.strip() and self.cf_access_aud.strip())


def prod_problems(settings: Settings) -> list[str]:
    """Settings that make a prod start unsafe or useless; empty in dev."""
    if settings.env != "prod":
        return []
    problems = []
    if not settings.access_jwt_configured:
        problems.append("CF_ACCESS_TEAM_DOMAIN and CF_ACCESS_AUD must be set in prod")
    if settings.price_provider != "tiingo":
        problems.append("PRICE_PROVIDER must be tiingo in prod")
    if not settings.tiingo_api_key.get_secret_value().strip():
        problems.append("TIINGO_API_KEY must be set in prod")
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
