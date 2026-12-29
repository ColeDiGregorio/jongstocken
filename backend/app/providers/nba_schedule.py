"""The NBA's published schedule, read-only, for the Kalshi section's late check
(context/KALSHI_PLAN.md KX-D7, K2). Not a PriceProvider; the game never reads it.

Source: the season schedule behind nba.com/schedule,
https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json (no key). One request a
run, with a 10-second timeout. nba.com's CDN refuses some clients without a browser-like
User-Agent and Referer, so we send them. If it can't be read, bets stay "Unchecked" and out
of the record until a later run reads it.

A game is matched to a bet through the Kalshi ticker (KX-D15), never through the `game` the
trader sent: `gameCode` is "20261228/LALBOS", which gives the same event code as the
ticker's 26DEC28LALBOS. Field names are those nba.com's schedule uses (gameCode,
gameDateTimeUTC, gameStatus, gameStatusText, postponedStatus, homeTeam/awayTeam
teamTricode); tests use a trimmed file in that shape (tests/fixtures/nba).
"""

import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx

from app.domain.kalshi import event_code
from app.providers.base import ProviderError

SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json"
TIMEOUT = 10.0  # seconds
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Safari/537.36"
    ),
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
    "Accept": "application/json, text/plain, */*",
}

# gameStatus: 1 scheduled, 2 in progress, 3 final.
STARTED = (2, 3)

log = logging.getLogger(__name__)

_CODE = re.compile(r"(\d{4})(\d{2})(\d{2})/([A-Z]{3})([A-Z]{3})")


class ScheduleUnavailableError(ProviderError):
    """The schedule couldn't be reached, timed out, or wasn't the expected JSON."""


@dataclass(frozen=True)
class ScheduledGame:
    event: str  # the Kalshi event code, e.g. 26DEC28LALBOS
    starts_at: datetime  # the scheduled start, UTC
    status: int
    postponed: bool

    @property
    def started(self) -> bool:
        return self.status in STARTED


class NbaScheduleClient:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def games(self) -> dict[str, ScheduledGame]:
        """This season's games by event code."""
        try:
            resp = self._client.get(SCHEDULE_URL, headers=HEADERS)
        except httpx.HTTPError as exc:
            raise ScheduleUnavailableError(
                f"NBA schedule request failed: {exc.__class__.__name__}"
            ) from exc
        if resp.status_code >= 400:
            raise ScheduleUnavailableError(f"NBA schedule error {resp.status_code}")
        try:
            data = json.loads(resp.text)
            dates = data["leagueSchedule"]["gameDates"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ScheduleUnavailableError("NBA schedule isn't the expected JSON") from exc
        return parse_games(g for d in dates for g in (d.get("games") or []))


def parse_games(raw: Iterable[dict[str, Any]]) -> dict[str, ScheduledGame]:
    """Games by event code. A game whose fields don't read is skipped, and so is a code that
    appears twice (a postponed game played again the same day), so neither can be matched
    to the wrong start."""
    found: dict[str, ScheduledGame] = {}
    twice: set[str] = set()
    for g in raw:
        game = _game(g)
        if game is None:
            continue
        if game.event in found:
            twice.add(game.event)
        found[game.event] = game
    for event in twice:
        log.warning("NBA schedule lists %s twice; leaving its bets unchecked", event)
        del found[event]
    return found


def _game(g: dict[str, Any]) -> ScheduledGame | None:
    m = _CODE.fullmatch(str(g.get("gameCode") or ""))
    if m is None:
        return None
    y, mo, d, away, home = m.groups()
    if _tricode(g, "awayTeam") not in (None, away) or _tricode(g, "homeTeam") not in (None, home):
        return None
    try:
        day = date(int(y), int(mo), int(d))
        starts = datetime.fromisoformat(str(g.get("gameDateTimeUTC")).replace("Z", "+00:00"))
        status = int(g.get("gameStatus") or 0)
    except ValueError:
        return None
    if starts.tzinfo is None:
        return None
    text = str(g.get("gameStatusText") or "").upper()
    postponed = (
        str(g.get("postponedStatus") or "").upper() == "P" or "PPD" in text or "POSTPONED" in text
    )
    return ScheduledGame(event_code(day, away, home), starts, status, postponed)


def _tricode(g: dict[str, Any], side: str) -> str | None:
    team = g.get(side)
    return team.get("teamTricode") if isinstance(team, dict) else None
