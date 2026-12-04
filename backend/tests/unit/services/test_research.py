"""Research service: field picking, Decimal fractions, the TTL cache, stale-on-error and the
error codes. Finnhub is served from recorded responses (tests/fixtures/finnhub) through
respx; database lookups are replaced with small fakes (the real ones are covered in
tests/integration/test_research_api.py)."""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.providers.finnhub import API_URL, FinnhubClient, WindowLimiter
from app.services import research as svc
from app.services.errors import InvalidInputError, NotFoundError, UnavailableError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "finnhub"
TODAY = date(2026, 12, 4)
START = datetime(2026, 12, 4, 14, 0, tzinfo=UTC)  # 9:00 AM ET


def recorded(name: str) -> httpx.Response:
    body = json.loads((FIXTURES / name).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


def raw(name: str):
    return json.loads((FIXTURES / name).read_text())["json"]


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def api():
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def research(clock):
    return svc.Research(
        client=FinnhubClient("test-key", WindowLimiter()), cache=svc.TtlCache(clock=clock)
    )


@pytest.fixture
def allowed(monkeypatch):
    """Tickers that count as active securities rows, with their names."""
    known: dict[str, str] = {}

    def get_active(_session, ticker):
        t = ticker.upper()
        return SimpleNamespace(ticker=t, name=known[t]) if t in known else None

    def by_ticker(_session, tickers):
        return {
            t: SimpleNamespace(ticker=t, name=known[t], exchange="NYSE")
            for t in tickers
            if t in known
        }

    monkeypatch.setattr(svc.repo, "get_active_security", get_active)
    monkeypatch.setattr(svc.repo, "active_securities_by_ticker", by_ticker)
    return known


def mock_stock(api, ticker="AAPL"):
    lower = ticker.lower().replace("-", "_")
    return {
        "profile": api.get(f"{API_URL}/stock/profile2").mock(
            return_value=recorded(f"profile_{lower}.json")
        ),
        "quote": api.get(f"{API_URL}/quote").mock(return_value=recorded(f"quote_{lower}.json")),
    }


# --- overview -----------------------------------------------------------------------------


def test_overview_fields(api, research, allowed):
    allowed["AAPL"] = "Apple Inc"
    mock_stock(api)
    o = research.overview(None, "aapl")
    assert o.ticker == "AAPL"
    assert o.allowed is True
    assert o.name == "Apple Inc."
    assert o.industry == "Technology"
    assert o.website == "https://www.apple.com/"
    assert o.ipo == date(1980, 12, 12)
    assert o.market_cap == Decimal("5040487.377373012") * 1_000_000
    assert o.price == Decimal("346.85")
    assert o.change == Decimal("-4.1")
    assert o.change_pct == Decimal("-0.011683")  # Finnhub's -1.1683 %
    assert o.previous_close == Decimal("350.95")
    assert o.quote_time == datetime(2026, 12, 3, 21, 0, tzinfo=UTC)  # 4:00 PM ET close
    assert o.quote_time.utcoffset() == timedelta(hours=-5)  # shown in ET
    assert o.freshness.stale is False


def test_overview_not_allowed(api, research, allowed):
    mock_stock(api)
    assert research.overview(None, "AAPL").allowed is False


def test_unknown_ticker(api, research, allowed):
    api.get(f"{API_URL}/stock/profile2").mock(return_value=recorded("profile_unknown.json"))
    api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_unknown.json"))
    with pytest.raises(NotFoundError) as err:
        research.overview(None, "ZZQX")
    assert err.value.code == "unknown_ticker"


def test_invalid_ticker(research):
    with pytest.raises(InvalidInputError) as err:
        research.overview(None, "not a ticker!")
    assert err.value.code == "invalid_ticker"


def test_not_configured():
    with pytest.raises(UnavailableError) as err:
        svc.Research(client=None).stats("AAPL")
    assert err.value.code == "research_not_configured"


def test_research_for_key_without_key_is_not_configured():
    assert svc.research_for_key("  ").client is None


# --- cache and stale-on-error -------------------------------------------------------------


def test_second_call_within_ttl_is_cached(api, research, allowed, clock):
    routes = mock_stock(api)
    research.overview(None, "AAPL")
    clock.now += timedelta(seconds=30)
    research.overview(None, "AAPL")
    assert routes["quote"].call_count == 1
    assert routes["profile"].call_count == 1


def test_expired_entry_is_fetched_again(api, research, allowed, clock):
    routes = mock_stock(api)
    research.overview(None, "AAPL")
    clock.now += timedelta(minutes=2)  # the quote's 1 minute has passed, the profile's 24 h not
    o = research.overview(None, "AAPL")
    assert routes["quote"].call_count == 2
    assert routes["profile"].call_count == 1
    assert o.freshness.as_of == START  # the oldest part (the profile)


def test_stale_answer_when_finnhub_fails(api, research, clock):
    route = api.get(f"{API_URL}/stock/metric").mock(
        side_effect=[recorded("metric_aapl.json"), httpx.Response(500, text="oops")]
    )
    first = research.stats("AAPL")
    clock.now += timedelta(hours=7)
    second = research.stats("AAPL")
    assert route.call_count == 2
    assert second.freshness.stale is True
    assert second.freshness.as_of == START
    assert second.beta == first.beta


def test_stale_answer_when_our_cap_refuses(api, clock):
    limiter = WindowLimiter(per_minute=1, per_second=1)
    research = svc.Research(
        client=FinnhubClient("test-key", limiter), cache=svc.TtlCache(clock=clock)
    )
    api.get(f"{API_URL}/stock/metric").mock(return_value=recorded("metric_aapl.json"))
    research.stats("AAPL")
    clock.now += timedelta(hours=7)
    assert research.stats("AAPL").freshness.stale is True


def test_busy_when_capped_and_nothing_cached(api, research):
    research.client._limiter = WindowLimiter(per_minute=1, per_second=1)
    api.get(f"{API_URL}/stock/metric").mock(return_value=recorded("metric_aapl.json"))
    research.stats("AAPL")
    with pytest.raises(UnavailableError) as err:
        research.stats("MSFT")
    assert err.value.code == "research_busy"


def test_unavailable_when_forbidden_and_nothing_cached(api, research):
    api.get(f"{API_URL}/stock/metric").mock(return_value=recorded("candle_forbidden.json"))
    with pytest.raises(UnavailableError) as err:
        research.stats("AAPL")
    assert err.value.code == "research_unavailable"


def test_cache_drops_oldest_past_max_entries(clock):
    cache = svc.TtlCache(clock=clock, max_entries=2)
    for key in ("a", "b", "c"):
        cache.get_or_fetch((key,), timedelta(hours=1), lambda k=key: k)
    assert cache.peek(("a",)) is None
    assert cache.peek(("c",)).value == "c"


# --- sections -----------------------------------------------------------------------------


def test_stats(api, research):
    api.get(f"{API_URL}/stock/metric").mock(return_value=recorded("metric_aapl.json"))
    s = research.stats("AAPL")
    m = raw("metric_aapl.json")["metric"]
    assert s.week52_high == Decimal(str(m["52WeekHigh"]))
    assert s.week52_low_date == date.fromisoformat(m["52WeekLowDate"])
    assert s.return_52w == Decimal(str(m["52WeekPriceReturnDaily"])) / 100
    assert s.dividend_yield == Decimal(str(m["currentDividendYieldTTM"])) / 100
    assert s.pe_ttm == Decimal(str(m["peTTM"]))
    assert s.market_cap == Decimal(str(m["marketCapitalization"])) * 1_000_000
    assert len(s.eps_quarterly) == 8
    periods = [p.period for p in s.eps_quarterly]
    assert periods == sorted(periods)  # oldest first
    assert periods[-1] == date(2026, 9, 26)


def test_analysts(api, research):
    api.get(f"{API_URL}/stock/recommendation").mock(
        return_value=recorded("recommendation_aapl.json")
    )
    api.get(f"{API_URL}/stock/earnings").mock(return_value=recorded("earnings_aapl.json"))
    api.get(f"{API_URL}/calendar/earnings").mock(return_value=recorded("next_earnings_aapl.json"))
    a = research.analysts("AAPL", TODAY)
    assert len(a.recommendations) == 4
    assert a.recommendations[0].period == date(2026, 12, 1)
    assert (a.recommendations[0].strong_buy, a.recommendations[0].sell) == (12, 3)
    assert a.earnings[0].period == date(2026, 9, 30)
    assert a.earnings[0].surprise_pct == Decimal("0.036372")
    assert a.next_earnings.date == date(2027, 1, 27)
    assert a.next_earnings.hour is None  # Finnhub sends "" when it doesn't know


def test_news_sorted_and_capped(api, research):
    route = api.get(f"{API_URL}/company-news").mock(return_value=recorded("news_aapl.json"))
    n = research.news("AAPL", TODAY, days=7)
    params = route.calls.last.request.url.params
    assert (params["from"], params["to"]) == ("2026-11-27", "2026-12-04")
    assert len(n.items) == 20
    times = [i.published_at for i in n.items]
    assert times == sorted(times, reverse=True)
    assert len({i.headline for i in n.items}) == 20


def test_news_days_checked(research):
    with pytest.raises(InvalidInputError):
        research.news("AAPL", TODAY, days=31)


def test_news_repeated_headline_shown_once(api, research):
    story = {"headline": "Same", "url": "https://x.test/1", "datetime": 1796388902}
    api.get(f"{API_URL}/company-news").mock(
        return_value=httpx.Response(200, json=[story, {**story, "url": "https://x.test/2"}])
    )
    assert len(research.news("AAPL", TODAY).items) == 1


def test_peers(api, research, allowed):
    allowed.update({"DELL": "Dell Technologies", "HPQ": "HP Inc"})
    api.get(f"{API_URL}/stock/peers").mock(return_value=recorded("peers_aapl.json"))
    p = research.peers(None, "AAPL")
    tickers = [x.ticker for x in p.peers]
    assert "AAPL" not in tickers
    assert tickers[:2] == ["DELL", "WDC"]
    assert len(tickers) == 10
    by = {x.ticker: x for x in p.peers}
    assert by["DELL"].allowed and by["DELL"].name == "Dell Technologies"
    assert not by["WDC"].allowed and by["WDC"].name is None


def test_insiders(api, research):
    api.get(f"{API_URL}/stock/insider-transactions").mock(
        return_value=recorded("insiders_aapl.json")
    )
    i = research.insiders("AAPL")
    assert len(i.trades) == 20
    dates = [t.transaction_date for t in i.trades]
    assert dates == sorted(dates, reverse=True)
    kinds = {t.code: t.kind for t in i.trades}
    assert kinds.get("S") == "sell"
    assert all(t.kind != "other" for t in i.trades if t.code in svc.INSIDER_CODES)


def test_filings(api, research):
    api.get(f"{API_URL}/stock/filings").mock(return_value=recorded("filings_aapl.json"))
    f = research.filings("AAPL")
    assert len(f.filings) == 10
    assert f.filings[0].filed == date(2026, 12, 3)
    assert f.filings[0].url.startswith("https://www.sec.gov/")


def test_insider_sentiment_last_12_months_oldest_first(api, research):
    route = api.get(f"{API_URL}/stock/insider-sentiment").mock(
        return_value=recorded("insider_sentiment_aapl.json")
    )
    s = research.insider_sentiment("AAPL", TODAY)
    assert route.calls.last.request.url.params["from"] == "2025-12-01"
    assert route.calls.last.request.url.params["to"] == "2026-12-04"
    months = [m.month for m in s.months]
    assert months == sorted(months)
    assert months[0] == date(2026, 2, 1)  # the fixture's 2025 months are older than a year
    assert months[-1] == date(2026, 11, 1)
    nov = s.months[-1]
    assert nov.mspr == Decimal(-100) and nov.change == -259594


def test_insider_sentiment_skips_bad_rows(api, research):
    api.get(f"{API_URL}/stock/insider-sentiment").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"year": 2026, "month": 13, "change": 1, "mspr": 5},
                    {"year": 2026, "month": 6, "change": 1, "mspr": None},
                    {"year": 2026, "month": 7, "change": None, "mspr": 12.5},
                    "junk",
                ]
            },
        )
    )
    s = research.insider_sentiment("AAPL", TODAY)
    assert [(m.month, m.mspr, m.change) for m in s.months] == [
        (date(2026, 7, 1), Decimal("12.5"), 0)
    ]


def test_financials_annual(api, research):
    route = api.get(f"{API_URL}/stock/financials-reported").mock(
        return_value=recorded("financials_annual_aapl.json")
    )
    f = research.financials("AAPL")
    assert route.calls.last.request.url.params["freq"] == "annual"
    assert [y.year for y in f.years] == [2026, 2025, 2024, 2023]
    fy = f.years[0]
    assert fy.form == "10-K" and fy.end_date == date(2026, 9, 26) and fy.filed == date(2026, 11, 3)
    assert fy.revenue == Decimal("478834000000")  # "Net sales" (RevenueFromContract...)
    assert fy.net_income == Decimal("132175000000")
    assert fy.eps_diluted == Decimal("8.98")
    assert fy.capex == Decimal("9041000000")
    assert fy.free_cash_flow == Decimal("145097000000") - Decimal("9041000000")
    research.financials("AAPL")
    assert route.call_count == 1  # cached (as the picked-out lines, not the whole reports)


@pytest.mark.parametrize(
    ("path", "call"),
    [
        ("/stock/financials-reported", lambda r: r.financials("BRK-B")),
        ("/stock/insider-sentiment", lambda r: r.insider_sentiment("BRK-B", TODAY)),
        ("/stock/insider-transactions", lambda r: r.insiders("BRK-B")),
        ("/stock/filings", lambda r: r.filings("BRK-B")),
    ],
)
def test_sec_endpoints_use_the_dash_form(api, research, path, call):
    route = api.get(f"{API_URL}{path}").mock(return_value=httpx.Response(200, json={"data": []}))
    call(research)
    assert route.calls.last.request.url.params["symbol"] == "BRK-B"  # BRK.B answers empty


def _report(year, form="10-K", unit="usd", **lines):
    return {
        "year": year,
        "form": form,
        "endDate": f"{year}-12-31 00:00:00",
        "filedDate": f"{year + 1}-02-01 00:00:00",
        "report": {
            "ic": [{"concept": c, "unit": unit, "value": v} for c, v in lines.items()],
            "cf": [],
            "bs": [],
        },
    }


def test_financials_concept_order_units_and_forms(api, research):
    body = {
        "data": [
            _report(2026, form="10-K/A", us_gaap_Revenues=1),  # amendment: skipped
            _report(
                2026,
                **{
                    "us-gaap_SalesRevenueNet": 5,
                    "us-gaap_Revenues": 7,  # earlier in the list of names: wins
                    "us-gaap_PaymentsToAcquireProductiveAssets": -2,  # sign varies: positive
                    "us-gaap_NetCashProvidedByUsedInOperatingActivities": 10,
                },
            ),
            _report(2025, unit="twd", **{"ifrs-full_Revenue": 100}),  # not dollars: skipped
            _report(2024, **{"ifrs-full_Revenue": 3}),
        ]
    }
    api.get(f"{API_URL}/stock/financials-reported").mock(
        return_value=httpx.Response(200, json=body)
    )
    f = research.financials("TSM")
    assert [(y.year, y.revenue) for y in f.years] == [(2026, 7), (2024, 3)]
    assert f.years[0].capex == 2 and f.years[0].free_cash_flow == 8
    assert f.years[1].free_cash_flow is None and f.years[1].net_income is None


def test_market(api, research):
    api.get(f"{API_URL}/stock/market-status").mock(return_value=recorded("market_status.json"))
    api.get(f"{API_URL}/news").mock(return_value=recorded("market_news.json"))
    m = research.market()
    assert m.status.is_open is False
    assert m.status.session == "pre-market"
    assert m.status.holiday is None
    assert len(m.news) == 20


def test_earnings_calendar_only_allowed(api, research, allowed):
    allowed.update({"AVGO": "Broadcom", "COST": "Costco", "ADBE": "Adobe"})
    route = api.get(f"{API_URL}/calendar/earnings").mock(
        return_value=recorded("earnings_calendar.json")
    )
    cal = research.earnings_calendar(None, date(2026, 12, 8), date(2026, 12, 14))
    assert route.calls.last.request.url.params["from"] == "2026-12-08"
    assert {e.ticker for e in cal.events} <= {"AVGO", "COST", "ADBE"}
    assert {e.ticker for e in cal.events} == {
        r["symbol"] for r in raw("earnings_calendar.json")["earningsCalendar"]
    } & {"AVGO", "COST", "ADBE"}
    keys = [(e.date, svc._HOUR_ORDER.get(e.hour or "", 3)) for e in cal.events]
    assert keys == sorted(keys)
    assert all(e.name for e in cal.events)


@pytest.mark.parametrize(
    "first,last", [(date(2026, 12, 14), date(2026, 12, 8)), (date(2026, 12, 1), date(2026, 12, 31))]
)
def test_calendar_range_checked(research, first, last):
    with pytest.raises(InvalidInputError) as err:
        research.earnings_calendar(None, first, last)
    assert err.value.code == "invalid_range"
    with pytest.raises(InvalidInputError):
        research.ipo_calendar(first, last)


def test_game_weeks_tue_to_mon():
    weeks = svc.game_weeks(date(2026, 12, 7))  # a Monday: still the week anchored Dec 1
    assert [(w.first, w.last) for w in weeks] == [
        (date(2026, 12, 1), date(2026, 12, 7)),
        (date(2026, 12, 8), date(2026, 12, 14)),
        (date(2026, 12, 15), date(2026, 12, 21)),
    ]
    assert svc.game_weeks(date(2026, 12, 8))[0].first == date(2026, 12, 8)  # Tuesday starts one


def test_game_weeks_trading_days_skip_holidays():
    weeks = svc.game_weeks(date(2027, 1, 10))  # MLK Day is Monday 2027-01-18
    assert weeks[1].first == date(2027, 1, 12)
    assert weeks[1].last == date(2027, 1, 18)  # the span stays Tue..Mon
    assert weeks[1].end_date == date(2027, 1, 15)  # the last trading day doesn't
    assert all((w.last - w.first).days < svc.MAX_CALENDAR_DAYS for w in weeks)


def test_ipo_calendar(api, research):
    api.get(f"{API_URL}/calendar/ipo").mock(return_value=recorded("ipo_calendar.json"))
    cal = research.ipo_calendar(date(2026, 12, 1), date(2026, 12, 21))
    rows = raw("ipo_calendar.json")["ipoCalendar"]
    assert len(cal.ipos) == len(rows)
    first = next(i for i in cal.ipos if i.ticker == "FBLLU")
    assert first.price == "10.00"
    assert first.shares == 10_000_000
    assert [i.date for i in cal.ipos] == sorted(i.date for i in cal.ipos)


# --- search -------------------------------------------------------------------------------


def local_hits(monkeypatch, rows):
    monkeypatch.setattr(
        svc.repo,
        "search_active_securities",
        lambda _session, _q, limit=10: [
            SimpleNamespace(ticker=t, name=n, exchange="NYSE") for t, n in rows
        ],
    )


def test_search_enough_local_hits_skips_finnhub(api, research, monkeypatch):
    route = api.get(f"{API_URL}/search")
    local_hits(monkeypatch, [(f"A{i}", None) for i in range(5)])
    assert len(research.search(None, "a1")) == 5
    assert route.call_count == 0


def test_search_fills_missing_names_and_keeps_allowed_only(api, research, allowed, monkeypatch):
    api.get(f"{API_URL}/search").mock(return_value=recorded("search_apple.json"))
    local_hits(monkeypatch, [("AAPL", None)])
    allowed.update({"AAPL": None, "SUNE": None})
    hits = research.search(None, "apple")
    assert [(h.ticker, h.name) for h in hits] == [
        ("AAPL", "Apple Inc."),  # name from Finnhub
        ("SUNE", "Pineapple Energy Inc"),
    ]


# --- market strip (indexes through ETFs) --------------------------------------------------


def mock_etf_quotes(api, failing: set[str] = frozenset()):
    """/quote answered per symbol from the recorded SPY, DIA, QQQ and USO quotes."""

    def answer(request: httpx.Request) -> httpx.Response:
        symbol = request.url.params["symbol"]
        if symbol in failing:
            return httpx.Response(500, text="oops")
        return recorded(f"quote_{symbol.lower()}.json")

    return api.get(f"{API_URL}/quote").mock(side_effect=answer)


def test_indexes_fields(api, research):
    mock_etf_quotes(api)
    out = research.indexes()
    assert [(i.key, i.label, i.ticker) for i in out.items] == [
        ("sp500", "S&P 500", "SPY"),
        ("dow", "Dow", "DIA"),
        ("nasdaq", "Nasdaq", "QQQ"),
        ("oil", "Crude oil", "USO"),
    ]
    spy = out.items[0]
    assert spy.price == Decimal("729.81")
    assert spy.change == Decimal("-9.37")
    assert spy.change_pct == Decimal("-0.012676")  # Finnhub's -1.2676 %
    assert spy.previous_close == Decimal("739.18")
    assert spy.quote_time.utcoffset() == timedelta(hours=-5)  # shown in ET
    assert out.freshness.stale is False


def test_indexes_cached_a_minute(api, research, clock):
    route = mock_etf_quotes(api)
    research.indexes()
    research.indexes()
    assert route.call_count == 4  # one per ETF, however often it's asked
    clock.now += timedelta(seconds=61)
    research.indexes()
    assert route.call_count == 8


def test_indexes_share_the_stock_page_quote_cache(api, research, allowed):
    route = mock_etf_quotes(api)
    research.indexes()
    api.get(f"{API_URL}/stock/profile2").mock(return_value=httpx.Response(200, json={}))
    assert research.overview(None, "SPY").price == Decimal("729.81")
    assert route.call_count == 4  # SPY's page reused the strip's quote


def test_indexes_one_failing_shows_empty(api, research):
    mock_etf_quotes(api, failing={"USO"})
    out = research.indexes()
    oil = out.items[3]
    assert oil.ticker == "USO"
    assert oil.price is None and oil.change_pct is None
    assert out.items[0].price == Decimal("729.81")


def test_indexes_all_failing_is_unavailable(api, research):
    mock_etf_quotes(api, failing={"SPY", "DIA", "QQQ", "USO"})
    with pytest.raises(UnavailableError) as err:
        research.indexes()
    assert err.value.code == "research_unavailable"


def test_indexes_not_configured():
    with pytest.raises(UnavailableError) as err:
        svc.Research(client=None).indexes()
    assert err.value.code == "research_not_configured"
