"""/research/...: the Research section (context/RESEARCH_PLAN.md), stock lookups from
Finnhub apart from the game. Each section of a stock page is its own endpoint, so one slow
or failing section doesn't blank the page.

Errors: 503 `research_not_configured` (no FINNHUB_API_KEY), `research_busy` (our call cap,
nothing cached), `research_unavailable` (Finnhub failed, nothing cached); 404
`unknown_ticker`; 422 `invalid_ticker`, `invalid_range`. An answer with `stale: true` is
the last one we had because Finnhub failed.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import NowDep, PlayerDep, SessionDep, SettingsDep
from app.domain.calendar import to_eastern
from app.services import research as svc

router = APIRouter(prefix="/research", tags=["research"])


def get_research(settings: SettingsDep) -> svc.Research:
    """One Research (cache + limiter) per process. Tests override this."""
    return svc.research_for_key(settings.finnhub_api_key.get_secret_value())


ResearchDep = Annotated[svc.Research, Depends(get_research)]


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
