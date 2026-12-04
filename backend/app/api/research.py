"""/research/...: the Research section (context/RESEARCH_PLAN.md), stock lookups from
Finnhub apart from the game. Each section of a stock page is its own endpoint, so one slow
or failing section doesn't blank the page.

Errors: 503 `research_not_configured` (no FINNHUB_API_KEY), `research_busy` (our call cap,
nothing cached), `research_unavailable` (Finnhub failed, nothing cached); 404
`unknown_ticker`; 422 `invalid_ticker`, `invalid_range`, `too_many_tickers`. An answer
with `stale: true` is the last one we had because Finnhub failed.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import NowDep, PlayerDep, SessionDep, SettingsDep
from app.domain.calendar import to_eastern
from app.services import research as svc
from app.services import research_live as live_svc
from app.services.errors import InvalidInputError, UnavailableError

router = APIRouter(prefix="/research", tags=["research"])


def get_research(settings: SettingsDep) -> svc.Research:
    """One Research (cache + limiter) per process. Tests override this."""
    return svc.research_for_key(settings.finnhub_api_key.get_secret_value())


ResearchDep = Annotated[svc.Research, Depends(get_research)]


def get_live(settings: SettingsDep) -> live_svc.LivePrices | None:
    """One live-price socket per process, or None without a key. Tests override this."""
    return live_svc.live_for_key(settings.finnhub_api_key.get_secret_value())


@dataclass(frozen=True)
class LiveTiming:
    tick: float = 1.0  # how often a stream looks for new trades (seconds)
    heartbeat: float = 15.0  # a comment line this often keeps proxies from closing it
    max_seconds: float = 600.0  # then the stream ends and the browser reconnects


def get_live_timing() -> LiveTiming:
    return LiveTiming()


LIVE_MAX_TICKERS = 30


def _today(now) -> date:
    return to_eastern(now).date()


@router.get("/search", response_model=list[svc.SearchHit])
def search(
    session: SessionDep, research: ResearchDep, q: Annotated[str, Query(max_length=50)] = ""
) -> list:
    """Allowed stocks by ticker prefix, plus Finnhub name matches when there are few hits
    (filtered to allowed stocks). Never fails because of Finnhub."""
    return research.search(session, q)


@router.get("/recent", response_model=list[svc.RecentView])
def recent(session: SessionDep) -> list:
    """Stocks the three of you opened lately, newest first (shared)."""
    return svc.recent_views(session)


class ViewIn(BaseModel):
    ticker: str


@router.post("/recent", response_model=svc.RecentView)
def record_view(
    body: ViewIn, session: SessionDep, player: PlayerDep, now: NowDep, research: ResearchDep
) -> svc.RecentView:
    """Save that you opened a stock's page. Never calls Finnhub."""
    view = research.record_view(session, player, body.ticker, now)
    session.commit()
    return view


@router.get("/watchlist", response_model=list[svc.WatchItem])
def watchlist(session: SessionDep, player: PlayerDep) -> list:
    """Your own watchlist, newest first. Other players' lists aren't shown."""
    return svc.watchlist(session, player)


@router.put("/watchlist/{ticker:path}", response_model=svc.WatchItem)
def watch(
    ticker: str, session: SessionDep, player: PlayerDep, now: NowDep, research: ResearchDep
) -> svc.WatchItem:
    """Add a stock to your watchlist (at most 25; 409 `watchlist_full`). Never calls Finnhub."""
    item = research.watch(session, player, ticker, now)
    session.commit()
    return item


@router.delete("/watchlist/{ticker:path}", status_code=204)
def unwatch(ticker: str, session: SessionDep, player: PlayerDep) -> None:
    """Remove a stock from your watchlist; removing one that isn't there is fine."""
    svc.unwatch(session, player, ticker)
    session.commit()


@router.get("/stocks/{ticker:path}/stats", response_model=svc.Stats)
def stats(ticker: str, research: ResearchDep) -> svc.Stats:
    return research.stats(ticker)


@router.get("/stocks/{ticker:path}/analysts", response_model=svc.Analysts)
def analysts(ticker: str, research: ResearchDep, now: NowDep) -> svc.Analysts:
    return research.analysts(ticker, _today(now))


@router.get("/stocks/{ticker:path}/news", response_model=svc.News)
def news(
    ticker: str,
    research: ResearchDep,
    now: NowDep,
    days: Annotated[int, Query(ge=1, le=svc.MAX_NEWS_DAYS)] = 7,
) -> svc.News:
    return research.news(ticker, _today(now), days)


@router.get("/stocks/{ticker:path}/peers", response_model=svc.Peers)
def peers(ticker: str, session: SessionDep, research: ResearchDep) -> svc.Peers:
    return research.peers(session, ticker)


@router.get("/stocks/{ticker:path}/insiders", response_model=svc.Insiders)
def insiders(ticker: str, research: ResearchDep) -> svc.Insiders:
    return research.insiders(ticker)


@router.get("/stocks/{ticker:path}/insider-sentiment", response_model=svc.InsiderSentiment)
def insider_sentiment(ticker: str, research: ResearchDep, now: NowDep) -> svc.InsiderSentiment:
    """Insiders' monthly net buying or selling over the last 12 months."""
    return research.insider_sentiment(ticker, _today(now))


@router.get("/stocks/{ticker:path}/financials", response_model=svc.Financials)
def financials(ticker: str, research: ResearchDep) -> svc.Financials:
    """The last 4 annual reports as filed: revenue, profit, EPS, cash flow."""
    return research.financials(ticker)


@router.get("/stocks/{ticker:path}/filings", response_model=svc.Filings)
def filings(ticker: str, research: ResearchDep) -> svc.Filings:
    return research.filings(ticker)


# Declared after the /stocks/{ticker}/... routes so ":path" doesn't swallow their suffix.
@router.get("/stocks/{ticker:path}", response_model=svc.Overview)
def overview(ticker: str, session: SessionDep, research: ResearchDep) -> svc.Overview:
    """Company facts and today's quote, plus whether it's allowed as a game pick."""
    return research.overview(session, ticker)


@router.get("/market", response_model=svc.Market)
def market(research: ResearchDep) -> svc.Market:
    """Is the US market open, and the top headlines."""
    return research.market()


@router.get("/indexes", response_model=svc.Indexes)
def indexes(research: ResearchDep) -> svc.Indexes:
    """The market strip: S&P 500, Dow, Nasdaq and crude oil through the ETFs that track them
    (SPY, DIA, QQQ, USO). Quotes are cached a minute and shared with stock pages."""
    return research.indexes()


@router.get("/calendar/weeks", response_model=list[svc.GameWeek])
def calendar_weeks(now: NowDep) -> list:
    """This game week (Tue..Mon, containing today ET) and the two after it. Needs no key."""
    return svc.game_weeks(_today(now))


@router.get("/calendar/earnings", response_model=svc.EarningsCalendar)
def earnings_calendar(
    session: SessionDep,
    research: ResearchDep,
    first: Annotated[date, Query(alias="from")],
    last: Annotated[date, Query(alias="to")],
) -> svc.EarningsCalendar:
    """Earnings reports in from..to (at most 21 days), allowed stocks only."""
    return research.earnings_calendar(session, first, last)


@router.get("/calendar/ipo", response_model=svc.IpoCalendar)
def ipo_calendar(
    research: ResearchDep,
    first: Annotated[date, Query(alias="from")],
    last: Annotated[date, Query(alias="to")],
) -> svc.IpoCalendar:
    """IPOs in from..to (at most 21 days)."""
    return research.ipo_calendar(first, last)


def _live_tickers(raw: str) -> list[str]:
    tickers = []
    for part in raw.split(","):
        if part.strip():
            t = svc._ticker(part)
            if t not in tickers:
                tickers.append(t)
    if not tickers:
        raise InvalidInputError("invalid_ticker", "Name at least one ticker.")
    if len(tickers) > LIVE_MAX_TICKERS:
        raise InvalidInputError(
            "too_many_tickers", f"Ask for at most {LIVE_MAX_TICKERS} tickers at a time."
        )
    return tickers


def _event(trades: list[live_svc.LiveTrade]) -> str:
    body = [
        {"ticker": t.ticker, "price": str(t.price), "at": to_eastern(t.at).isoformat()}
        for t in trades
    ]
    return f"data: {json.dumps(body)}\n\n"


@router.get("/live")
async def live_prices(
    session: SessionDep,
    live: Annotated[live_svc.LivePrices | None, Depends(get_live)],
    timing: Annotated[LiveTiming, Depends(get_live_timing)],
    tickers: Annotated[str, Query(max_length=400)] = "",
) -> StreamingResponse:
    """Live trade prices as Server-Sent Events: each `data:` line is a JSON list of
    `{ticker, price, at}`, the newest trade per ticker, sent when it changes (at most once a
    second). Tickers past the 50-symbol cap just get no events. The stream ends after 10
    minutes and the browser's EventSource reconnects. Display only: from Finnhub's
    websocket, never used by the game."""
    if live is None:
        raise UnavailableError(
            "research_not_configured", "Research isn't set up: FINNHUB_API_KEY is missing."
        )
    wanted = _live_tickers(tickers)
    # The player check is done; don't hold a database connection for the whole stream.
    session.close()

    async def events() -> AsyncIterator[str]:
        accepted = live.join(wanted)
        sent: dict[str, object] = {}
        started = beat = time.monotonic()
        try:
            yield "retry: 5000\n\n"
            while time.monotonic() - started < timing.max_seconds:
                fresh = [
                    trade
                    for t in accepted
                    if (trade := live.latest(t)) is not None and sent.get(t) != trade.at
                ]
                if fresh:
                    sent.update((trade.ticker, trade.at) for trade in fresh)
                    yield _event(fresh)
                elif time.monotonic() - beat >= timing.heartbeat:
                    yield ": ping\n\n"
                else:
                    await asyncio.sleep(timing.tick)
                    continue
                beat = time.monotonic()
                await asyncio.sleep(timing.tick)
        finally:
            live.leave(accepted)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
