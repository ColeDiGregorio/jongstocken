"""Price sources. Pick one with PRICE_PROVIDER (tiingo or fake)."""

from functools import lru_cache

from app.config import Settings, get_settings
from app.providers.base import PriceProvider
from app.providers.fake import FakeProvider
from app.providers.rate_limit import RateLimiter
from app.providers.tiingo import TiingoProvider


def build_provider(settings: Settings) -> PriceProvider:
    if settings.price_provider == "tiingo":
        limiter = RateLimiter(settings.tiingo_hourly_cap, settings.tiingo_daily_cap)
        return TiingoProvider(settings.tiingo_api_key.get_secret_value(), limiter)
    return FakeProvider()


@lru_cache(maxsize=1)
def get_provider() -> PriceProvider:
    """One provider (and so one rate limiter) per process."""
    return build_provider(get_settings())
