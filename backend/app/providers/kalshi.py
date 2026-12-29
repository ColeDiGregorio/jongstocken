"""Kalshi's public data, read-only, for the Kalshi section (context/KALSHI_PLAN.md K2): market
results (KX-D8) and each game's start time for the on-time check (KX-D7). Not a
PriceProvider: the game never reads Kalshi.

No key and no account: these endpoints are public. Each request has a 10-second timeout,
and one run makes at most MAX_CALLS requests, so an outage or a slow answer can't hold up
the worker's other jobs.

- Results: /markets/{ticker}, else /historical/markets/{ticker} for markets Kalshi has
  archived (same fields).
- Game starts: /milestones?related_event_ticker=KXNBAGAME-26DEC28LALBOS, the game's
  `basketball_game` milestone and its `start_date` (approved by Cole 2026-12-28, after
  nba.com refused his server).

Two kinds of failure: KalshiUnavailableError when Kalshi itself looks down (no answer, a
timeout, 429), which ends the run; KalshiRequestError when one request fails (another error
status, a body that isn't the expected JSON), which skips that market or game.

Money comes as decimal strings (`settlement_value_dollars`) and is read as Decimal, never as
a float. Tests use Kalshi's responses (tests/fixtures/kalshi) through respx; they never
reach the network.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

import httpx

from app.domain.calendar import EASTERN
from app.providers.base import ProviderError

API_URL = "https://api.elections.kalshi.com/trade-api/v2"
TIMEOUT = 10.0  # seconds (Cole's K2 check)
MAX_CALLS = 300  # per run; a night has a few dozen markets and a handful of games
GAME_SERIES = "KXNBAGAME"  # the event every NBA game's milestone is related to

log = logging.getLogger(__name__)

_VALUE = re.compile(r"\d(\.\d{1,6})?")
_EVENT = re.compile(r"KXNBAGAME-\d{2}[A-Z]{3}\d{2}[A-Z]{6}")


class KalshiUnavailableError(ProviderError):
    """Kalshi itself looks down: no answer, a timeout, or 429 (too many requests)."""


class KalshiRequestError(ProviderError):
    """One request failed (an error status, or not the JSON expected); the rest may work."""


@dataclass(frozen=True)
class Settlement:
    """How a market settled: `value` is what one YES contract paid, 0 to 1."""

    result: Literal["yes", "no", "other"]
    value: Decimal
    settled_at: datetime | None


@dataclass(frozen=True)
class GameStart:
    starts_at: datetime  # the milestone's start_date, UTC
    postponed: bool  # its status says postponed or cancelled


class KalshiClient:
    def __init__(self, client: httpx.Client | None = None, max_calls: int = MAX_CALLS):
        self._client = client or httpx.Client(timeout=TIMEOUT)
        self._left = max_calls
        self._headers = {"Accept": "application/json"}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict | None:
        """GET one endpoint: its JSON object, or None for 404."""
        if self._left <= 0:
            raise KalshiUnavailableError("reached this run's cap on Kalshi requests")
        self._left -= 1
        try:
            resp = self._client.get(f"{API_URL}{path}", params=params, headers=self._headers)
        except httpx.HTTPError as exc:
            name = exc.__class__.__name__
            raise KalshiUnavailableError(f"Kalshi request failed: {name}") from exc
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise KalshiUnavailableError("Kalshi rate limit hit (429)")
        if resp.status_code >= 400:
            raise KalshiRequestError(f"Kalshi error {resp.status_code} on {path}")
        try:
            data = json.loads(resp.text, parse_float=Decimal)
        except ValueError as exc:
            raise KalshiRequestError(f"Kalshi returned non-JSON on {path}") from exc
        if not isinstance(data, dict):
            raise KalshiRequestError(f"Kalshi returned an unexpected shape on {path}")
        return data

    def market(self, ticker: str) -> dict | None:
        """The market, live or archived, or None if Kalshi has neither. `ticker` has passed
        the upload's market check (letters, digits, dots and dashes), so it's safe in a
        path."""
        for path in (f"/markets/{ticker}", f"/historical/markets/{ticker}"):
            data = self._get(path)
            if data is not None:
                if not isinstance(data.get("market"), dict):
                    raise KalshiRequestError(f"Kalshi returned an unexpected shape on {path}")
                return data["market"]
        return None

    def game_start(self, event: str, day: date) -> GameStart | None:
        """When the game `event` (e.g. KXNBAGAME-26DEC28LALBOS) starts, from its milestone,
        or None unless exactly one basketball game milestone matches and its start is on
        `day`, the ticker's Eastern date."""
        if not _EVENT.fullmatch(event):
            return None
        data = self._get("/milestones", {"limit": 5, "related_event_ticker": event})
        if data is None:
            return None
        found = data.get("milestones")
        if not isinstance(found, list):
            raise KalshiRequestError("Kalshi milestones: unexpected shape")
        return game_start(found, event, day)


def settlement(market: Any) -> Settlement | None:
    """The market's settlement once Kalshi has finalized it, else None.

    Saved only when `status` is `finalized` and `result` is `yes`, `no` or `scalar` (stored
    as `other`). An empty result, or a settlement value that isn't a decimal from 0 to 1 with
    at most 6 places, waits for a later run."""
    if not isinstance(market, dict) or market.get("status") != "finalized":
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


def game_start(milestones: list[Any], event: str, day: date) -> GameStart | None:
    """The game's start from Kalshi's milestones: exactly one `basketball_game` milestone tied
    to `event`, with a `start_date` on `day` in New York. Anything else is None, and the
    bets stay unchecked."""
    games = [
        m
        for m in milestones
        if isinstance(m, dict) and m.get("type") == "basketball_game" and _tied_to(m, event)
    ]
    if len(games) != 1:
        if games:
            log.warning("Kalshi lists %d games for %s; its bets stay unchecked", len(games), event)
        return None
    starts = _time(games[0].get("start_date"))
    if starts is None or starts.astimezone(EASTERN).date() != day:
        return None
    details = games[0].get("details")
    status = str(details.get("status") or "") if isinstance(details, dict) else ""
    postponed = any(word in status.lower() for word in ("postpone", "cancel", "suspend"))
    return GameStart(starts, postponed)


def _tied_to(m: dict, event: str) -> bool:
    details = m.get("details")
    main = details.get("main_game_event_ticker") if isinstance(details, dict) else None
    listed = [
        t
        for key in ("primary_event_tickers", "related_event_tickers")
        for t in (m.get(key) if isinstance(m.get(key), list) else [])
    ]
    return main == event or event in listed


def _time(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None
