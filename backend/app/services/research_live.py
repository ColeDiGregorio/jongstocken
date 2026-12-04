"""Live prices for Research (context/RESEARCH_PLAN.md, R7): trades from Finnhub's websocket,
passed on to the browser. Display only: the game never reads them (Tiingo stays its price
source), and nothing is stored.

One websocket per api process, opened when the first viewer asks and closed a minute after
the last one leaves. Each viewer joins with its tickers; the socket is subscribed to the
union (at most 50, the free tier's cap). The newest trade per ticker is kept in memory and
the /research/live stream reads it.

Finnhub's websocket only takes the key in its URL (it refuses the X-Finnhub-Token header with
a 401; checked 2026-12-04). That URL is never logged: the websockets library's own logger is
held at WARNING, and errors are logged by class name only.
"""

import asyncio
import json
import logging
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any, Protocol

from app.providers.finnhub import finnhub_symbol

WS_URL = "wss://ws.finnhub.io"
MAX_SYMBOLS = 50  # Finnhub free tier
IDLE_CLOSE_SECONDS = 60.0  # keep the socket this long after the last viewer leaves
MAX_BACKOFF_SECONDS = 60.0

log = logging.getLogger(__name__)
logging.getLogger("websockets").setLevel(logging.WARNING)  # its debug lines hold the URL


class Socket(Protocol):
    async def send(self, message: str) -> None: ...
    async def recv(self) -> str | bytes: ...


Connect = Callable[[str], Any]  # url → async context manager yielding a Socket


def _connect(url: str) -> Any:
    from websockets.asyncio.client import connect

    return connect(url, open_timeout=10, ping_interval=20, ping_timeout=20, max_size=2**20)


@dataclass(frozen=True)
class LiveTrade:
    ticker: str  # ours (BRK-B), not Finnhub's (BRK.B)
    price: Decimal
    at: datetime  # UTC, the trade's time


class LivePrices:
    def __init__(
        self,
        api_key: str,
        connect: Connect = _connect,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        idle_close: float = IDLE_CLOSE_SECONDS,
        poll: float = 1.0,
    ):
        self._key = api_key
        self._connect = connect
        self._sleep = sleep
        self._clock = clock
        self._idle_close = idle_close
        self._poll = poll
        self._refs: Counter[str] = Counter()
        self._latest: dict[str, LiveTrade] = {}
        self._task: asyncio.Task | None = None

    # --- viewers (called from the event loop) ---------------------------------------------

    def join(self, tickers: Iterable[str]) -> list[str]:
        """Adds a viewer of `tickers`; returns the ones it will get trades for (tickers past
        the 50-symbol cap are left out, and the page keeps showing their quote)."""
        accepted = []
        for t in dict.fromkeys(tickers):
            if t in self._refs or len(self._refs) < MAX_SYMBOLS:
                self._refs[t] += 1
                accepted.append(t)
        if accepted and (self._task is None or self._task.done()):
            self._task = asyncio.get_running_loop().create_task(self._run())
        return accepted

    def leave(self, tickers: Iterable[str]) -> None:
        for t in tickers:
            self._refs[t] -= 1
            if self._refs[t] <= 0:
                del self._refs[t]

    def latest(self, ticker: str) -> LiveTrade | None:
        return self._latest.get(ticker)

    @property
    def watched(self) -> set[str]:
        return set(self._refs)

    # --- the socket -----------------------------------------------------------------------

    async def _run(self) -> None:
        backoff = 1.0
        while self._refs:
            try:
                async with self._connect(f"{WS_URL}?token={self._key}") as ws:
                    backoff = 1.0
                    await self._serve(ws)
                continue  # closed for lack of viewers; reopens at once if one came back
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("live prices: socket failed (%s); retrying", type(exc).__name__)
            await self._sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)

    async def _serve(self, ws: Socket) -> None:
        subscribed: dict[str, str] = {}  # Finnhub symbol → our ticker
        idle_since: float | None = None
        while True:
            wanted = {finnhub_symbol(t): t for t in self._refs}
            for symbol in subscribed.keys() - wanted.keys():
                await ws.send(json.dumps({"type": "unsubscribe", "symbol": symbol}))
                del subscribed[symbol]
            for symbol in wanted.keys() - subscribed.keys():
                await ws.send(json.dumps({"type": "subscribe", "symbol": symbol}))
                subscribed[symbol] = wanted[symbol]
            if wanted:
                idle_since = None
            elif idle_since is None:
                idle_since = self._clock()
            elif self._clock() - idle_since >= self._idle_close:
                return
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=self._poll)
            except TimeoutError:
                continue
            self._handle(message, subscribed)

    def _handle(self, message: str | bytes, subscribed: dict[str, str]) -> None:
        try:
            body = json.loads(message, parse_float=Decimal)
        except ValueError:
            return
        if not isinstance(body, dict):
            return
        if body.get("type") == "error":
            log.warning("live prices: Finnhub said %s", str(body.get("msg"))[:200])
            return
        if body.get("type") != "trade" or not isinstance(body.get("data"), list):
            return  # "ping" and anything else
        for trade in body["data"]:
            if not isinstance(trade, dict):
                continue
            ticker = subscribed.get(str(trade.get("s") or ""))
            price, ms = trade.get("p"), trade.get("t")
            if ticker is None or isinstance(price, bool) or isinstance(ms, bool):
                continue
            if not isinstance(price, (int, Decimal)) or not isinstance(ms, int) or price <= 0:
                continue
            at = datetime.fromtimestamp(ms / 1000, UTC)
            current = self._latest.get(ticker)
            if current is None or at >= current.at:
                self._latest[ticker] = LiveTrade(ticker=ticker, price=Decimal(price), at=at)


@lru_cache(maxsize=1)
def _live_for(api_key: str) -> LivePrices:
    return LivePrices(api_key)


def live_for_key(api_key: str) -> LivePrices | None:
    """One LivePrices per process for the configured key; None without a key."""
    key = api_key.strip()
    return _live_for(key) if key else None
