"""The Research section (context/RESEARCH_PLAN.md): stock lookups from Finnhub, apart from
the game. Display only: nothing here is a game fact, and the game never calls it.

Finnhub answers are cached in memory per (endpoint, params) for a time-to-live. If Finnhub
fails or our limiter says wait, the last cached answer is served marked `stale` rather than
an error. Percentages from Finnhub (5.2 = 5.2%) are turned into fractions (0.052), like the
rest of the API. Times are America/New_York.
"""

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any, TypeVar

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant
from app.domain.calendar import next_week, to_eastern, week_containing
from app.domain.tickers import InvalidTickerError, normalize_ticker
from app.providers.base import ProviderError, RateLimitedError
from app.providers.finnhub import FinnhubClient, FinnhubForbiddenError, WindowLimiter
from app.services.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    UnavailableError,
)

T = TypeVar("T")

log = logging.getLogger(__name__)

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)

TTL = {
    "quote": MINUTE,
    "profile": 24 * HOUR,
    "metrics": 6 * HOUR,
    "recommendations": 24 * HOUR,
    "earnings": 24 * HOUR,
    "next_earnings": 6 * HOUR,
    "news": 15 * MINUTE,
    "peers": 24 * HOUR,
    "insiders": 6 * HOUR,
    "insider_sentiment": 24 * HOUR,
    "financials": 24 * HOUR,
    "filings": 6 * HOUR,
    "market_status": MINUTE,
    "market_news": 10 * MINUTE,
    "earnings_calendar": 6 * HOUR,
    "ipo_calendar": 6 * HOUR,
    "symbol_search": 24 * HOUR,
}

SEARCH_LIMIT = 10
# Below this many local hits, Finnhub's name search fills in (securities.name is empty:
# Tiingo's ticker list has no names; option A, decided by Cole 2026-12-04).
FINNHUB_SEARCH_BELOW = 5

MAX_CALENDAR_DAYS = 21
CALENDAR_WEEKS = 3  # This week, Next week, Week after
WATCHLIST_MAX = 25  # per player; each row costs a quote call when the list is shown
MAX_NEWS_DAYS = 30

# The market strip at the top of every page (Cole 2026-12-04): ETFs stand in for the
# indices and crude oil, which the free key can't quote. (key, label, ETF.)
INDEX_ETFS = (
    ("sp500", "S&P 500", "SPY"),
    ("dow", "Dow", "DIA"),
    ("nasdaq", "Nasdaq", "QQQ"),
    ("oil", "Crude oil", "USO"),
)

SENTIMENT_MONTHS = 12
FINANCIAL_YEARS = 4
ANNUAL_FORMS = {"10-K", "20-F", "40-F"}  # amendments (10-K/A) are often partial: skipped

# XBRL concepts per line, best first, without the taxonomy prefix (us-gaap_, ifrs-full_).
# Companies name the same line differently; the first one a report has is used.
CONCEPTS = {
    "revenue": (
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "RevenuesNetOfInterestExpense",
        "SalesRevenueNet",
        "Revenue",
    ),
    "gross_profit": ("GrossProfit",),
    "operating_income": ("OperatingIncomeLoss", "ProfitLossFromOperatingActivities"),
    "net_income": (
        "NetIncomeLoss",
        "ProfitLossAttributableToOwnersOfParent",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
        "ProfitLoss",
    ),
    "eps_diluted": (
        "EarningsPerShareDiluted",
        "EarningsPerShareBasicAndDiluted",
        "DilutedEarningsLossPerShare",
    ),
    "operating_cash_flow": (
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        "CashFlowsFromUsedInOperatingActivities",
    ),
    "capex": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
    ),
}

INSIDER_CODES = {
    "P": "buy",
    "S": "sell",
    "A": "award",
    "M": "option exercise",
    "F": "tax withholding",
    "G": "gift",
}


# --- cache --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cached:
    value: Any
    fetched_at: datetime  # UTC
    stale: bool = False


class TtlCache:
    """In memory, one per process; oldest entries go first past max_entries."""

    def __init__(
        self,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_entries: int = 2000,
    ):
        self._clock = clock
        self._max = max_entries
        self._entries: OrderedDict[tuple, Cached] = OrderedDict()
        self._lock = threading.Lock()

    def peek(self, key: tuple) -> Cached | None:
        """The cached entry, fresh or not, without fetching."""
        with self._lock:
            return self._entries.get(key)

    def get_or_fetch(self, key: tuple, ttl: timedelta, fetch: Callable[[], Any]) -> Cached:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(key)
        if entry is not None and now - entry.fetched_at < ttl:
            return entry
        try:
            value = fetch()
        except RateLimitedError as exc:
            log.warning("research %s: %s", key[0], exc)
            if entry is not None:
                return Cached(entry.value, entry.fetched_at, stale=True)
            raise UnavailableError(
                "research_busy", "Research is busy right now. Try again in a minute."
            ) from None
        except (FinnhubForbiddenError, ProviderError) as exc:
            log.warning("research %s: %s", key[0], exc)
            if entry is not None:
                return Cached(entry.value, entry.fetched_at, stale=True)
            raise UnavailableError(
                "research_unavailable", "Finnhub didn't answer. Try again in a few minutes."
            ) from None
        fresh = Cached(value, now)
        with self._lock:
            self._entries[key] = fresh
            self._entries.move_to_end(key)
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)
        return fresh


# --- answers ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Freshness:
    as_of: datetime  # when Finnhub was asked (ET)
    stale: bool  # Finnhub failed; this is the last answer we had


@dataclass(frozen=True)
class CompanyFacts:
    """A company's industry and market cap from its Finnhub profile (the Wildcard's check,
    context/WILDCARD_PLAN.md WC-D9). Same cache as the stock page's profile."""

    ticker: str
    industry: str | None  # Finnhub's `finnhubIndustry`
    market_cap: Decimal | None  # dollars
    freshness: Freshness


@dataclass(frozen=True)
class SearchHit:
    ticker: str
    name: str | None
    exchange: str


@dataclass(frozen=True)
class Overview:
    ticker: str
    allowed: bool  # allowed as a game pick (an active securities row)
    name: str | None
    logo: str | None
    industry: str | None
    exchange: str | None
    country: str | None
    currency: str | None
    website: str | None
    ipo: date | None
    market_cap: Decimal | None  # dollars
    price: Decimal | None
    change: Decimal | None
    change_pct: Decimal | None  # fraction of the previous close
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    previous_close: Decimal | None
    quote_time: datetime | None  # ET
    freshness: Freshness


@dataclass(frozen=True)
class SeriesPoint:
    period: date
    value: Decimal


@dataclass(frozen=True)
class Stats:
    ticker: str
    week52_high: Decimal | None
    week52_high_date: date | None
    week52_low: Decimal | None
    week52_low_date: date | None
    return_5d: Decimal | None  # fractions
    return_13w: Decimal | None
    return_26w: Decimal | None
    return_52w: Decimal | None
    return_ytd: Decimal | None
    beta: Decimal | None
    pe_ttm: Decimal | None
    forward_pe: Decimal | None
    eps_ttm: Decimal | None
    dividend_yield: Decimal | None
    net_margin: Decimal | None
    revenue_growth: Decimal | None  # trailing twelve months, year on year
    market_cap: Decimal | None  # dollars
    avg_volume_10d: Decimal | None  # shares
    eps_quarterly: list[SeriesPoint]  # oldest first, up to 8
    freshness: Freshness


@dataclass(frozen=True)
class RecommendationMonth:
    period: date
    strong_buy: int
    buy: int
    hold: int
    sell: int
    strong_sell: int


@dataclass(frozen=True)
class EarningsQuarter:
    period: date
    year: int
    quarter: int
    estimate: Decimal | None
    actual: Decimal | None
    surprise_pct: Decimal | None  # fraction


@dataclass(frozen=True)
class NextEarnings:
    date: date
    hour: str | None  # bmo (before open), amc (after close), dmh (during), or unknown
    eps_estimate: Decimal | None


@dataclass(frozen=True)
class Analysts:
    ticker: str
    recommendations: list[RecommendationMonth]  # newest first, up to 4
    earnings: list[EarningsQuarter]  # newest first, up to 4
    next_earnings: NextEarnings | None
    freshness: Freshness


@dataclass(frozen=True)
class NewsItem:
    headline: str
    source: str | None
    summary: str | None
    url: str
    image: str | None
    published_at: datetime  # ET


@dataclass(frozen=True)
class News:
    items: list[NewsItem]  # newest first
    freshness: Freshness


@dataclass(frozen=True)
class Peer:
    ticker: str
    name: str | None
    allowed: bool


@dataclass(frozen=True)
class Peers:
    ticker: str
    peers: list[Peer]
    freshness: Freshness


@dataclass(frozen=True)
class InsiderTrade:
    name: str
    code: str
    kind: str  # buy, sell, award, option exercise, tax withholding, gift, other
    shares: int | None  # change in shares held (negative = sold)
    price: Decimal | None
    transaction_date: date | None
    filing_date: date | None


@dataclass(frozen=True)
class Insiders:
    ticker: str
    trades: list[InsiderTrade]  # newest first, up to 20
    freshness: Freshness


@dataclass(frozen=True)
class SentimentMonth:
    month: date  # the first of the month
    mspr: Decimal  # monthly share purchase ratio: -100 (only selling) to 100 (only buying)
    change: int  # net shares insiders bought (+) or sold (-) that month


@dataclass(frozen=True)
class InsiderSentiment:
    ticker: str
    months: list[SentimentMonth]  # oldest first, months with trades in the last 12
    freshness: Freshness


@dataclass(frozen=True)
class FiscalYear:
    """One annual report as filed, in US dollars. Lines the report doesn't have are null."""

    year: int  # the fiscal year, as Finnhub labels it
    end_date: date  # when the fiscal year ended
    filed: date | None
    form: str  # 10-K, 20-F or 40-F
    revenue: Decimal | None
    gross_profit: Decimal | None
    operating_income: Decimal | None
    net_income: Decimal | None
    eps_diluted: Decimal | None  # dollars per share
    operating_cash_flow: Decimal | None
    capex: Decimal | None  # spent on property and equipment, as a positive number
    free_cash_flow: Decimal | None  # operating cash flow minus capex


@dataclass(frozen=True)
class Financials:
    ticker: str
    years: list[FiscalYear]  # newest first, up to 4
    freshness: Freshness


@dataclass(frozen=True)
class Filing:
    form: str
    filed: date | None
    url: str | None


@dataclass(frozen=True)
class Filings:
    ticker: str
    filings: list[Filing]  # newest first, up to 10
    freshness: Freshness


@dataclass(frozen=True)
class MarketStatus:
    is_open: bool
    session: str | None  # pre-market, regular, post-market, or null when closed
    holiday: str | None


@dataclass(frozen=True)
class Market:
    status: MarketStatus
    news: list[NewsItem]
    freshness: Freshness


@dataclass(frozen=True)
class IndexQuote:
    """A market index, through the ETF that tracks it: the free Finnhub key can't quote the
    indices themselves (^GSPC: "subscription required") or crude oil futures. The change is
    the ETF's, which follows the index closely; the price is the ETF's, not the index level."""

    key: str  # sp500, dow, nasdaq, oil
    label: str
    ticker: str  # the ETF
    price: Decimal | None
    change: Decimal | None
    change_pct: Decimal | None  # fraction of the previous close
    previous_close: Decimal | None
    quote_time: datetime | None  # ET


@dataclass(frozen=True)
class Indexes:
    items: list[IndexQuote]
    freshness: Freshness


@dataclass(frozen=True)
class EarningsEvent:
    ticker: str
    name: str | None
    date: date
    hour: str | None
    eps_estimate: Decimal | None
    revenue_estimate: Decimal | None


@dataclass(frozen=True)
class EarningsCalendar:
    first: date
    last: date
    events: list[EarningsEvent]  # allowed stocks only, by date then hour
    freshness: Freshness


@dataclass(frozen=True)
class Ipo:
    date: date
    name: str
    ticker: str | None
    exchange: str | None
    price: str | None  # a price or a range, as Finnhub gives it ("10.00", "15.00-17.00")
    shares: int | None
    status: str | None


@dataclass(frozen=True)
class IpoCalendar:
    first: date
    last: date
    ipos: list[Ipo]
    freshness: Freshness


@dataclass(frozen=True)
class GameWeek:
    """A game week's Tue..Mon calendar span (domain/calendar), for the Research calendar."""

    first: date  # the anchor Tuesday
    last: date  # the Monday after
    start_date: date  # first trading day
    end_date: date  # last trading day


@dataclass(frozen=True)
class WatchItem:
    ticker: str
    name: str | None
    added_at: datetime  # ET


@dataclass(frozen=True)
class RecentView:
    ticker: str
    name: str | None
    viewed_by: int  # participant id
    viewed_at: datetime  # ET


# --- parsing helpers ----------------------------------------------------------------------


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    """Only the object rows of a list."""
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _num(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str) and value.strip():
        try:
            return Decimal(value.strip())
        except ArithmeticError:
            return None
    return None


def _pct(value: Any) -> Decimal | None:
    """Finnhub percent (5.2) → fraction (0.052)."""
    n = _num(value)
    return None if n is None else n / 100


def _millions(value: Any) -> Decimal | None:
    n = _num(value)
    return None if n is None else n * 1_000_000


def _int(value: Any) -> int | None:
    n = _num(value)
    return None if n is None else int(n)


def _date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _epoch(value: Any) -> datetime | None:
    n = _int(value)
    return to_eastern(datetime.fromtimestamp(n, UTC)) if n else None


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _freshness(*parts: Cached) -> Freshness:
    return Freshness(
        as_of=to_eastern(min(p.fetched_at for p in parts)), stale=any(p.stale for p in parts)
    )


def _ticker(raw: str) -> str:
    try:
        return normalize_ticker(raw)
    except InvalidTickerError:
        raise InvalidInputError("invalid_ticker", f"{raw!r} isn't a ticker symbol.") from None


def _news_items(rows: Any, limit: int = 20) -> list[NewsItem]:
    items = []
    for row in _list(rows):
        headline, url = _text(row.get("headline")), _text(row.get("url"))
        published = _epoch(row.get("datetime"))
        if not headline or not url or published is None:
            continue
        items.append(
            NewsItem(
                headline=headline,
                source=_text(row.get("source")),
                summary=_text(row.get("summary")),
                url=url,
                image=_text(row.get("image")),
                published_at=published,
            )
        )
    items.sort(key=lambda n: n.published_at, reverse=True)
    seen, unique = set(), []
    for item in items:  # Finnhub repeats a story under several ids
        if item.headline not in seen:
            seen.add(item.headline)
            unique.append(item)
    return unique[:limit]


def _check_range(first: date, last: date, max_days: int) -> None:
    if last < first:
        raise InvalidInputError("invalid_range", "`to` is before `from`.")
    if (last - first).days > max_days:
        raise InvalidInputError("invalid_range", f"Ask for at most {max_days} days at a time.")


_HOUR_ORDER = {"bmo": 0, "dmh": 1, "amc": 2}


def _line(report: dict, names: tuple[str, ...], per_share: bool = False) -> Decimal | None:
    """The first of `names` found in the income statement or cash flow, in US dollars."""
    unit = "usd/share" if per_share else "usd"
    found: dict[str, Decimal] = {}
    for section in ("ic", "cf"):
        for item in _list(report.get(section)):
            concept = str(item.get("concept") or "").split("_", 1)[-1]
            value = _num(item.get("value"))
            if (
                concept in names
                and concept not in found
                and value is not None
                and str(item.get("unit") or "").lower() == unit
            ):
                found[concept] = value
    return next((found[n] for n in names if n in found), None)


def _fiscal_years(body: Any) -> list[FiscalYear]:
    """The newest FINANCIAL_YEARS annual reports, picked down to the lines we show (so the
    cache keeps a few numbers, not hundreds of line items per report)."""
    years: dict[int, FiscalYear] = {}
    for row in _list(_dict(body).get("data")):
        form = _text(row.get("form")) or ""
        year, end = _int(row.get("year")), _date(row.get("endDate"))
        if form not in ANNUAL_FORMS or year is None or end is None or year in years:
            continue
        report = _dict(row.get("report"))
        lines = {k: _line(report, names, k == "eps_diluted") for k, names in CONCEPTS.items()}
        capex = lines.pop("capex")
        capex = abs(capex) if capex is not None else None
        ocf = lines["operating_cash_flow"]
        if all(v is None for v in lines.values()):
            continue  # not in US dollars, or nothing we know how to read
        years[year] = FiscalYear(
            year=year,
            end_date=end,
            filed=_date(row.get("filedDate")),
            form=form,
            capex=capex,
            free_cash_flow=ocf - capex if ocf is not None and capex is not None else None,
            **lines,
        )
    return sorted(years.values(), key=lambda y: y.end_date, reverse=True)[:FINANCIAL_YEARS]


# --- the service --------------------------------------------------------------------------


@dataclass
class Research:
    client: FinnhubClient | None
    cache: TtlCache = field(default_factory=TtlCache)

    def _fetch(self, kind: str, *key: Any, call: Callable[[FinnhubClient], T]) -> Cached:
        if self.client is None:
            raise UnavailableError(
                "research_not_configured", "Research isn't set up: FINNHUB_API_KEY is missing."
            )
        client = self.client
        return self.cache.get_or_fetch((kind, *key), TTL[kind], lambda: call(client))

    # --- stocks ---------------------------------------------------------------------------

    def company(self, raw: str) -> CompanyFacts | None:
        """Industry and market cap from the cached profile (one Finnhub call when it isn't
        cached). None when Finnhub has no profile for the stock."""
        ticker = _ticker(raw)
        cached = self._fetch("profile", ticker, call=lambda c: c.profile(ticker))
        p = _dict(cached.value)
        if not p:
            return None
        return CompanyFacts(
            ticker=ticker,
            industry=_text(p.get("finnhubIndustry")),
            market_cap=_millions(p.get("marketCapitalization")),
            freshness=_freshness(cached),
        )

    def overview(self, session: Session, raw: str) -> Overview:
        ticker = _ticker(raw)
        profile_c = self._fetch("profile", ticker, call=lambda c: c.profile(ticker))
        quote_c = self._fetch("quote", ticker, call=lambda c: c.quote(ticker))
        p, q = _dict(profile_c.value), _dict(quote_c.value)
        price = _num(q.get("c"))
        if not p and not price:  # Finnhub answers {} and a zero quote for unknown symbols
            raise NotFoundError("unknown_ticker", f"Finnhub doesn't know {ticker}.")
        return Overview(
            ticker=ticker,
            allowed=repo.get_active_security(session, ticker) is not None,
            name=_text(p.get("name")),
            logo=_text(p.get("logo")),
            industry=_text(p.get("finnhubIndustry")),
            exchange=_text(p.get("exchange")),
            country=_text(p.get("country")),
            currency=_text(p.get("currency")),
            website=_text(p.get("weburl")),
            ipo=_date(p.get("ipo")),
            market_cap=_millions(p.get("marketCapitalization")),
            price=price or None,
            change=_num(q.get("d")),
            change_pct=_pct(q.get("dp")),
            open=_num(q.get("o")) or None,
            high=_num(q.get("h")) or None,
            low=_num(q.get("l")) or None,
            previous_close=_num(q.get("pc")) or None,
            quote_time=_epoch(q.get("t")),
            freshness=_freshness(profile_c, quote_c),
        )

    def stats(self, raw: str) -> Stats:
        ticker = _ticker(raw)
        cached = self._fetch("metrics", ticker, call=lambda c: c.metrics(ticker))
        body = _dict(cached.value)
        m = _dict(body.get("metric"))
        series = _list(_dict(_dict(body.get("series")).get("quarterly")).get("eps"))
        points = [
            SeriesPoint(period=d, value=v)
            for row in series
            if (d := _date(row.get("period"))) and (v := _num(row.get("v"))) is not None
        ]
        points.sort(key=lambda s: s.period)
        return Stats(
            ticker=ticker,
            week52_high=_num(m.get("52WeekHigh")),
            week52_high_date=_date(m.get("52WeekHighDate")),
            week52_low=_num(m.get("52WeekLow")),
            week52_low_date=_date(m.get("52WeekLowDate")),
            return_5d=_pct(m.get("5DayPriceReturnDaily")),
            return_13w=_pct(m.get("13WeekPriceReturnDaily")),
            return_26w=_pct(m.get("26WeekPriceReturnDaily")),
            return_52w=_pct(m.get("52WeekPriceReturnDaily")),
            return_ytd=_pct(m.get("yearToDatePriceReturnDaily")),
            beta=_num(m.get("beta")),
            pe_ttm=_num(m.get("peTTM")),
            forward_pe=_num(m.get("forwardPE")),
            eps_ttm=_num(m.get("epsTTM")),
            dividend_yield=_pct(m.get("currentDividendYieldTTM")),
            net_margin=_pct(m.get("netProfitMarginTTM")),
            revenue_growth=_pct(m.get("revenueGrowthTTMYoy")),
            market_cap=_millions(m.get("marketCapitalization")),
            avg_volume_10d=_millions(m.get("10DayAverageTradingVolume")),
            eps_quarterly=points[-8:],
            freshness=_freshness(cached),
        )

    def analysts(self, raw: str, today: date) -> Analysts:
        ticker = _ticker(raw)
        recs_c = self._fetch("recommendations", ticker, call=lambda c: c.recommendations(ticker))
        earn_c = self._fetch("earnings", ticker, call=lambda c: c.earnings(ticker))
        last = today + timedelta(days=120)
        next_c = self._fetch(
            "next_earnings",
            ticker,
            today,
            call=lambda c: c.earnings_calendar(today, last, ticker),
        )
        recs = [
            RecommendationMonth(
                period=d,
                strong_buy=_int(r.get("strongBuy")) or 0,
                buy=_int(r.get("buy")) or 0,
                hold=_int(r.get("hold")) or 0,
                sell=_int(r.get("sell")) or 0,
                strong_sell=_int(r.get("strongSell")) or 0,
            )
            for r in _list(recs_c.value)
            if (d := _date(r.get("period")))
        ]
        recs.sort(key=lambda r: r.period, reverse=True)
        quarters = [
            EarningsQuarter(
                period=d,
                year=_int(e.get("year")) or d.year,
                quarter=_int(e.get("quarter")) or 0,
                estimate=_num(e.get("estimate")),
                actual=_num(e.get("actual")),
                surprise_pct=_pct(e.get("surprisePercent")),
            )
            for e in _list(earn_c.value)
            if (d := _date(e.get("period")))
        ]
        quarters.sort(key=lambda e: e.period, reverse=True)
        upcoming = sorted(
            (
                NextEarnings(
                    date=d, hour=_text(e.get("hour")), eps_estimate=_num(e.get("epsEstimate"))
                )
                for e in _list(_dict(next_c.value).get("earningsCalendar"))
                if (d := _date(e.get("date"))) and d >= today
            ),
            key=lambda e: e.date,
        )
        return Analysts(
            ticker=ticker,
            recommendations=recs[:4],
            earnings=quarters[:4],
            next_earnings=upcoming[0] if upcoming else None,
            freshness=_freshness(recs_c, earn_c, next_c),
        )

    def news(self, raw: str, today: date, days: int = 7) -> News:
        ticker = _ticker(raw)
        if not 1 <= days <= MAX_NEWS_DAYS:
            raise InvalidInputError("invalid_range", f"days must be 1 to {MAX_NEWS_DAYS}.")
        first = today - timedelta(days=days)
        cached = self._fetch(
            "news", ticker, first, today, call=lambda c: c.company_news(ticker, first, today)
        )
        return News(items=_news_items(cached.value), freshness=_freshness(cached))

    def peers(self, session: Session, raw: str) -> Peers:
        ticker = _ticker(raw)
        cached = self._fetch("peers", ticker, call=lambda c: c.peers(ticker))
        tickers = []
        symbols = cached.value if isinstance(cached.value, list) else []
        for symbol in (s for s in symbols if isinstance(s, str)):
            try:
                t = normalize_ticker(str(symbol))
            except InvalidTickerError:
                continue
            if t != ticker and t not in tickers:
                tickers.append(t)
        known = repo.active_securities_by_ticker(session, tickers)
        return Peers(
            ticker=ticker,
            peers=[
                Peer(ticker=t, name=known[t].name if t in known else None, allowed=t in known)
                for t in tickers[:10]
            ],
            freshness=_freshness(cached),
        )

    def insiders(self, raw: str) -> Insiders:
        ticker = _ticker(raw)
        cached = self._fetch("insiders", ticker, call=lambda c: c.insider_transactions(ticker))
        trades = []
        for r in _list(_dict(cached.value).get("data")):
            code = _text(r.get("transactionCode")) or ""
            trades.append(
                InsiderTrade(
                    name=_text(r.get("name")) or "Unknown",
                    code=code,
                    kind=INSIDER_CODES.get(code, "other"),
                    shares=_int(r.get("change")),
                    price=_num(r.get("transactionPrice")) or None,
                    transaction_date=_date(r.get("transactionDate")),
                    filing_date=_date(r.get("filingDate")),
                )
            )
        trades.sort(key=lambda t: t.transaction_date or date.min, reverse=True)
        return Insiders(ticker=ticker, trades=trades[:20], freshness=_freshness(cached))

    def insider_sentiment(self, raw: str, today: date) -> InsiderSentiment:
        ticker = _ticker(raw)
        first = date(today.year - 1, today.month, 1)  # 12 full months back, plus this one
        cached = self._fetch(
            "insider_sentiment",
            ticker,
            first,
            call=lambda c: c.insider_sentiment(ticker, first, today),
        )
        by_month: dict[date, SentimentMonth] = {}
        for r in _list(_dict(cached.value).get("data")):
            year, month, mspr = _int(r.get("year")), _int(r.get("month")), _num(r.get("mspr"))
            if year is None or month is None or not 1 <= month <= 12 or mspr is None:
                continue
            m = date(year, month, 1)
            if m >= first:
                by_month[m] = SentimentMonth(month=m, mspr=mspr, change=_int(r.get("change")) or 0)
        months = sorted(by_month.values(), key=lambda m: m.month)[-SENTIMENT_MONTHS:]
        return InsiderSentiment(ticker=ticker, months=months, freshness=_freshness(cached))

    def financials(self, raw: str) -> Financials:
        ticker = _ticker(raw)
        cached = self._fetch(
            "financials", ticker, call=lambda c: _fiscal_years(c.financials_reported(ticker))
        )
        return Financials(ticker=ticker, years=cached.value, freshness=_freshness(cached))

    def filings(self, raw: str) -> Filings:
        ticker = _ticker(raw)
        cached = self._fetch("filings", ticker, call=lambda c: c.filings(ticker))
        rows = _list(cached.value)
        items = [
            Filing(
                form=_text(r.get("form")) or "?",
                filed=_date(r.get("filedDate")),
                url=_text(r.get("filingUrl")) or _text(r.get("reportUrl")),
            )
            for r in rows
        ]
        items.sort(key=lambda f: f.filed or date.min, reverse=True)
        return Filings(ticker=ticker, filings=items[:10], freshness=_freshness(cached))

    # --- market and calendars -------------------------------------------------------------

    def market(self) -> Market:
        status_c = self._fetch("market_status", call=lambda c: c.market_status())
        news_c = self._fetch("market_news", call=lambda c: c.market_news())
        s = _dict(status_c.value)
        return Market(
            status=MarketStatus(
                is_open=bool(s.get("isOpen")),
                session=_text(s.get("session")),
                holiday=_text(s.get("holiday")),
            ),
            news=_news_items(news_c.value),
            freshness=_freshness(status_c, news_c),
        )

    def indexes(self) -> Indexes:
        """The market strip: one quote per ETF, from the same 1-minute quote cache as stock
        pages, so the whole site asks Finnhub at most 4 times a minute for it. One ETF
        failing with nothing cached shows as empty; all of them failing is an error."""
        items: list[IndexQuote] = []
        parts: list[Cached] = []
        error: UnavailableError | None = None
        for key, label, ticker in INDEX_ETFS:
            try:
                c = self._fetch("quote", ticker, call=lambda cl, t=ticker: cl.quote(t))
            except UnavailableError as exc:
                if exc.code == "research_not_configured":
                    raise
                error = exc
                items.append(IndexQuote(key, label, ticker, None, None, None, None, None))
                continue
            parts.append(c)
            q = _dict(c.value)
            items.append(
                IndexQuote(
                    key=key,
                    label=label,
                    ticker=ticker,
                    price=_num(q.get("c")) or None,
                    change=_num(q.get("d")),
                    change_pct=_pct(q.get("dp")),
                    previous_close=_num(q.get("pc")) or None,
                    quote_time=_epoch(q.get("t")),
                )
            )
        if not parts:
            assert error is not None
            raise error
        return Indexes(items=items, freshness=_freshness(*parts))

    def earnings_calendar(self, session: Session, first: date, last: date) -> EarningsCalendar:
        _check_range(first, last, MAX_CALENDAR_DAYS)
        cached = self._fetch(
            "earnings_calendar", first, last, call=lambda c: c.earnings_calendar(first, last)
        )
        parsed = []
        for r in _list(_dict(cached.value).get("earningsCalendar")):
            d = _date(r.get("date"))
            try:
                t = normalize_ticker(str(r.get("symbol") or ""))
            except InvalidTickerError:
                continue
            if d is not None:
                parsed.append((t, d, r))
        known = repo.active_securities_by_ticker(session, (t for t, _, _ in parsed))
        events = [
            EarningsEvent(
                ticker=t,
                name=known[t].name,
                date=d,
                hour=_text(r.get("hour")),
                eps_estimate=_num(r.get("epsEstimate")),
                revenue_estimate=_num(r.get("revenueEstimate")),
            )
            for t, d, r in parsed
            if t in known  # allowed stocks only (Cole, 2026-12-04)
        ]
        events.sort(key=lambda e: (e.date, _HOUR_ORDER.get(e.hour or "", 3), e.ticker))
        return EarningsCalendar(first=first, last=last, events=events, freshness=_freshness(cached))

    def ipo_calendar(self, first: date, last: date) -> IpoCalendar:
        _check_range(first, last, MAX_CALENDAR_DAYS)
        cached = self._fetch(
            "ipo_calendar", first, last, call=lambda c: c.ipo_calendar(first, last)
        )
        rows = _list(_dict(cached.value).get("ipoCalendar"))
        ipos = [
            Ipo(
                date=d,
                name=_text(r.get("name")) or "Unknown",
                ticker=_text(r.get("symbol")),
                exchange=_text(r.get("exchange")),
                price=_text(r.get("price")),
                shares=_int(r.get("numberOfShares")),
                status=_text(r.get("status")),
            )
            for r in rows
            if (d := _date(r.get("date")))
        ]
        ipos.sort(key=lambda i: (i.date, i.name))
        return IpoCalendar(first=first, last=last, ipos=ipos, freshness=_freshness(cached))

    # --- search ---------------------------------------------------------------------------

    def search(self, session: Session, query: str) -> list[SearchHit]:
        """Allowed stocks only. Our own list first (ticker prefix, or name where we have one);
        with few hits and a query of 2+ characters, Finnhub's symbol search adds name
        matches, kept only when the stock is allowed. If Finnhub can't answer, the local
        hits alone are returned: search never fails because of Finnhub."""
        query = query.strip()[:50]
        hits = [
            SearchHit(ticker=s.ticker, name=s.name, exchange=s.exchange)
            for s in repo.search_active_securities(session, query, limit=SEARCH_LIMIT)
        ]
        if len(hits) >= FINNHUB_SEARCH_BELOW or len(query) < 2 or self.client is None:
            return hits
        q = query.lower()
        try:
            cached = self._fetch("symbol_search", q, call=lambda c: c.symbol_search(q))
        except UnavailableError:
            return hits
        found: dict[str, str | None] = {}
        for row in _list(_dict(cached.value).get("result")):
            if _text(row.get("type")) != "Common Stock":
                continue
            try:
                t = normalize_ticker(str(row.get("symbol") or ""))
            except InvalidTickerError:
                continue
            found.setdefault(t, _text(row.get("description")))
        known = repo.active_securities_by_ticker(session, found)
        names = {h.ticker: h for h in hits}
        merged = [
            SearchHit(ticker=h.ticker, name=h.name or found.get(h.ticker), exchange=h.exchange)
            for h in hits
        ]
        for t, name in found.items():
            if t in known and t not in names and len(merged) < SEARCH_LIMIT:
                merged.append(SearchHit(ticker=t, name=name, exchange=known[t].exchange))
        return merged

    # --- shared recently viewed (research_views) ------------------------------------------

    def _known_name(self, session: Session, ticker: str) -> str | None:
        """The company name from the cached profile, else from securities. No Finnhub call."""
        entry = self.cache.peek(("profile", ticker))
        name = _text(_dict(entry.value).get("name")) if entry is not None else None
        if name is None and (security := repo.get_active_security(session, ticker)):
            name = security.name
        return name

    def watch(self, session: Session, player: Participant, raw: str, now: datetime) -> WatchItem:
        """Adds a stock to `player`'s watchlist; adding one already there changes nothing.
        At most WATCHLIST_MAX stocks. Never calls Finnhub."""
        ticker = _ticker(raw)
        item = repo.get_watchlist_item(session, player.id, ticker)
        if item is None:
            if repo.count_watchlist(session, player.id) >= WATCHLIST_MAX:
                raise ConflictError(
                    "watchlist_full",
                    f"Your watchlist holds {WATCHLIST_MAX} stocks. Remove one to add another.",
                )
            item = repo.add_watchlist_item(
                session,
                participant_id=player.id,
                ticker=ticker,
                name=self._known_name(session, ticker),
                added_at=now,
            )
        return _watch_item(item)

    def record_view(
        self, session: Session, player: Participant, raw: str, now: datetime
    ) -> RecentView:
        """Saves that `player` opened this stock's page. The name comes from the cached
        profile when there is one; recording a view never calls Finnhub."""
        ticker = _ticker(raw)
        name = self._known_name(session, ticker)
        repo.upsert_research_view(
            session, ticker=ticker, name=name, participant_id=player.id, viewed_at=now
        )
        return RecentView(ticker=ticker, name=name, viewed_by=player.id, viewed_at=to_eastern(now))


def _watch_item(item) -> WatchItem:
    return WatchItem(ticker=item.ticker, name=item.name, added_at=to_eastern(item.added_at))


def watchlist(session: Session, player: Participant) -> list[WatchItem]:
    """`player`'s own watchlist, newest first."""
    return [_watch_item(i) for i in repo.list_watchlist(session, player.id)]


def unwatch(session: Session, player: Participant, raw: str) -> None:
    """Removes a stock from `player`'s watchlist; removing one not there is fine."""
    repo.remove_watchlist_item(session, player.id, _ticker(raw))


def game_weeks(today: date, count: int = CALENDAR_WEEKS) -> list[GameWeek]:
    """The game week containing `today` (ET) and the ones after it. Pure date math: works
    before any week is set up in the database, so "this week" means the same as in the game."""
    week = week_containing(today)
    out = []
    for _ in range(count):
        out.append(
            GameWeek(
                first=week.anchor,
                last=week.anchor + timedelta(days=6),
                start_date=week.start_date,
                end_date=week.end_date,
            )
        )
        week = next_week(week)
    return out


def recent_views(session: Session) -> list[RecentView]:
    return [
        RecentView(
            ticker=v.ticker,
            name=v.name,
            viewed_by=v.participant_id,
            viewed_at=to_eastern(v.viewed_at),
        )
        for v in repo.list_research_views(session)
    ]


@lru_cache(maxsize=1)
def _research_for(api_key: str) -> Research:
    client = FinnhubClient(api_key, WindowLimiter()) if api_key else None
    return Research(client=client)


def research_for_key(api_key: str) -> Research:
    """One Research (one cache, one limiter) per process for the configured key."""
    return _research_for(api_key.strip())
