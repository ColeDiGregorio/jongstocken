"""Kalshi's public market data, read-only, for the Kalshi section's results (context/
KALSHI_PLAN.md KX-D8, K2). Not a PriceProvider: the game never reads Kalshi.

No key and no account: the market endpoints are public. Each request has a 10-second
timeout, and one run asks for at most MAX_CALLS markets, so an outage or a slow answer can't
hold up the worker's other jobs. Markets Kalshi has archived are read from
/historical/markets/{ticker}, which has the same fields.

Money comes as decimal strings (`settlement_value_dollars`) and is read as Decimal, never as
a float. Tests use hand-made responses in Kalshi's documented shape (tests/fixtures/kalshi)
through respx; they never reach the network.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

import httpx

from app.providers.base import ProviderError

API_URL = "https://api.elections.kalshi.com/trade-api/v2"
TIMEOUT = 10.0  # seconds (Cole's K2 check)
MAX_CALLS = 300  # per run; a night has a few dozen markets

log = logging.getLogger(__name__)

_VALUE = re.compile(r"\d(\.\d{1,6})?")


class KalshiUnavailableError(ProviderError):
    """Kalshi couldn't be reached, timed out, or answered with an error."""


@dataclass(frozen=True)
class Settlement:
    """How a market settled: `value` is what one YES contract paid, 0 to 1."""

    result: Literal["yes", "no", "other"]
    value: Decimal
    settled_at: datetime | None


class KalshiClient:
    def __init__(self, client: httpx.Client | None = None, max_calls: int = MAX_CALLS):
        self._client = client or httpx.Client(timeout=TIMEOUT)
        self._left = max_calls
        self._headers = {"Accept": "application/json"}

    def _get(self, path: str) -> dict | None:
        """GET one endpoint: its JSON, or None for 404."""
        if self._left <= 0:
            raise KalshiUnavailableError("reached this run's cap on Kalshi requests")
        self._left -= 1
        try:
            resp = self._client.get(f"{API_URL}{path}", headers=self._headers)
        except httpx.HTTPError as exc:
            name = exc.__class__.__name__
            raise KalshiUnavailableError(f"Kalshi request failed: {name}") from exc
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise KalshiUnavailableError(f"Kalshi error {resp.status_code} on {path}")
        try:
            data = json.loads(resp.text, parse_float=Decimal)
        except ValueError as exc:
            raise KalshiUnavailableError(f"Kalshi returned non-JSON on {path}") from exc
        return data if isinstance(data, dict) else None

    def market(self, ticker: str) -> dict | None:
        """The market, live or archived, or None if Kalshi has neither. `ticker` has passed
        the upload's market check (letters, digits, dots and dashes), so it's safe in a
        path."""
        for path in (f"/markets/{ticker}", f"/historical/markets/{ticker}"):
            data = self._get(path)
            if data is not None and isinstance(data.get("market"), dict):
                return data["market"]
        return None


def settlement(market: dict[str, Any]) -> Settlement | None:
    """The market's settlement once Kalshi has finalized it, else None.

    Saved only when `status` is `finalized` and `result` is `yes`, `no` or `scalar` (stored
    as `other`). An empty result, or a settlement value that isn't a decimal from 0 to 1 with
    at most 6 places, waits for a later run."""
    if market.get("status") != "finalized":
        return None
    result = {"yes": "yes", "no": "no", "scalar": "other"}.get(str(market.get("result") or ""))
    if result is None:
        return None
    raw = market.get("settlement_value_dollars")
    if not isinstance(raw, str) or not _VALUE.fullmatch(raw) or Decimal(raw) > 1:
        log.warning("Kalshi market %s: unusable settlement value %r", market.get("ticker"), raw)
        return None
    value = Decimal(raw)
    if (result == "yes" and value != 1) or (result == "no" and value != 0):
        log.warning(
            "Kalshi market %s: result %s with settlement value %s; using the value",
            market.get("ticker"),
            result,
            value,
        )
    return Settlement(result, value, _time(market.get("settlement_ts")))  # type: ignore[arg-type]


def _time(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None
