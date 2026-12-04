from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import respx

from app.db import repositories as repo
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider
from app.providers.rate_limit import RateLimiter
from app.providers.tiingo import SUPPORTED_TICKERS_URL, TiingoProvider
from app.services.prices import ensure_daily_prices
from app.services.tickers import check_ticker, sync_supported_tickers

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "tiingo"
AS_OF = date(2026, 12, 3)  # the day the sample list was recorded


def _sync_recorded_list(db):
    tiingo = TiingoProvider("test-key", RateLimiter(40, 900))
    with respx.mock(assert_all_called=True) as router:
        router.get(SUPPORTED_TICKERS_URL).mock(
            return_value=httpx.Response(
                200, content=(FIXTURES / "supported_tickers_sample.zip").read_bytes()
            )
        )
        return sync_supported_tickers(db, tiingo, AS_OF)


def test_sync_loads_only_allowed_stocks(db):
    result = _sync_recorded_list(db)
    assert result.listed == 13
    allowed = {
        t
        for t in [
            "AAPL",
            "MSFT",
            "NVDA",
            "BRK-B",
            "TSM",
            "BABA",
            "SPY",
            "QQQ",
            "VTI",
            "VFIAX",
            "TWTR",
            "TCEHY",
            "NSRGY",
        ]
        if repo.get_active_security(db, t)
    }
    assert allowed == {"AAPL", "MSFT", "NVDA", "BRK-B", "TSM", "BABA"}
    assert result.allowed == 6


def test_sync_is_idempotent(db):
    _sync_recorded_list(db)
    first_id = repo.get_active_security(db, "AAPL").id
    _sync_recorded_list(db)
    assert repo.get_active_security(db, "AAPL").id == first_id


def test_check_ticker_rejects_an_etf_and_accepts_dotted_class_shares(db):
    _sync_recorded_list(db)
    spy = check_ticker(db, "spy")
    assert (spy.allowed, spy.ticker, spy.reason) == (False, "SPY", "ticker_not_allowed")
    brk = check_ticker(db, "brk.b")
    assert brk.allowed and brk.ticker == "BRK-B" and brk.security_id is not None
    assert check_ticker(db, "$$$").reason == "invalid_ticker"
    assert check_ticker(db, "NSRGY").allowed is False  # OTC


def test_sync_keeps_rows_cole_marked_delisted(db):
    old = repo.add_security(db, ticker="AAPL", exchange="NASDAQ", asset_type="Stock")
    old.status = "delisted"
    db.flush()
    _sync_recorded_list(db)
    db.refresh(old)
    assert old.status == "delisted"
    assert repo.get_active_security(db, "AAPL").id != old.id


# --- prices ------------------------------------------------------------------------------


def _bar(day: int, open_: str, close: str, split: str = "1") -> DailyBar:
    return DailyBar(date(2026, 12, day), Decimal(open_), Decimal(close), Decimal(split), 100)


def test_prices_fetched_once_then_served_from_the_database(db):
    stock = repo.add_security(db, ticker="ZZZ", exchange="NASDAQ", asset_type="Stock")
    fake = FakeProvider(
        bars={"ZZZ": [_bar(8, "100", "101"), _bar(9, "101", "50.25", "2"), _bar(10, "50", "51")]}
    )
    first = ensure_daily_prices(db, fake, stock, date(2026, 12, 8), date(2026, 12, 10))
    assert [(p.trade_date.day, p.close, p.split_factor) for p in first] == [
        (8, Decimal("101.0000"), Decimal("1.00000000")),
        (9, Decimal("50.2500"), Decimal("2.00000000")),
        (10, Decimal("51.0000"), Decimal("1.00000000")),
    ]
    assert all(p.source == "fake" for p in first)
    calls = len(fake.calls)

    again = ensure_daily_prices(db, fake, stock, date(2026, 12, 8), date(2026, 12, 10))
    assert len(fake.calls) == calls  # cache hit: no new request
    assert [p.trade_date for p in again] == [p.trade_date for p in first]


def test_only_missing_days_are_fetched(db):
    stock = repo.add_security(db, ticker="ZZZ", exchange="NASDAQ", asset_type="Stock")
    fake = FakeProvider(bars={"ZZZ": [_bar(d, "10", "10") for d in (7, 8, 9, 10, 11)]})
    ensure_daily_prices(db, fake, stock, date(2026, 12, 7), date(2026, 12, 8))
    ensure_daily_prices(db, fake, stock, date(2026, 12, 7), date(2026, 12, 11))
    assert fake.calls[-1] == ("daily_bars", "ZZZ", "2026-12-09", "2026-12-11")


def test_weekends_and_holidays_are_not_requested(db):
    stock = repo.add_security(db, ticker="ZZZ", exchange="NASDAQ", asset_type="Stock")
    fake = FakeProvider(bars={"ZZZ": [_bar(4, "10", "10")]})
    ensure_daily_prices(db, fake, stock, date(2026, 12, 4), date(2026, 12, 4))
    calls = len(fake.calls)
    # Sat 5th and Sun 6th: nothing to fetch.
    ensure_daily_prices(db, fake, stock, date(2026, 12, 4), date(2026, 12, 6))
    assert len(fake.calls) == calls


def test_no_fetch_after_last_trade_date(db):
    stock = repo.add_security(db, ticker="ZZZ", exchange="NASDAQ", asset_type="Stock")
    fake = FakeProvider(bars={"ZZZ": [_bar(8, "10", "10")]})
    ensure_daily_prices(db, fake, stock, date(2026, 12, 8), date(2026, 12, 8))
    stock.status, stock.last_trade_date = "delisted", date(2026, 12, 8)
    db.flush()
    calls = len(fake.calls)
    prices = ensure_daily_prices(db, fake, stock, date(2026, 12, 8), date(2026, 12, 11))
    assert len(fake.calls) == calls
    assert [p.trade_date.day for p in prices] == [8]
