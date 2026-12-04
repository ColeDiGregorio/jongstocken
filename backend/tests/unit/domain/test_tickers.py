from datetime import date

import pytest

from app.domain.tickers import InvalidTickerError, normalize_ticker, rejection_reason

AS_OF = date(2026, 12, 3)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("aapl", "AAPL"),
        ("  Msft ", "MSFT"),
        ("BRK.B", "BRK-B"),
        ("brk/b", "BRK-B"),
        ("BRK B", "BRK-B"),
        ("BRK-B", "BRK-B"),
        ("BF.A", "BF-A"),
    ],
)
def test_normalize_ticker(raw, expected):
    assert normalize_ticker(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "AAPL!", "$TSLA", "TOOLONGTICKER", "A--B", "-A"])
def test_normalize_rejects_garbage(raw):
    with pytest.raises(InvalidTickerError):
        normalize_ticker(raw)


def _reason(**overrides):
    listing = {
        "ticker": "AAPL",
        "asset_type": "Stock",
        "price_currency": "USD",
        "exchange": "NASDAQ",
        "end_date": date(2026, 12, 2),
        "as_of": AS_OF,
    }
    listing.update(overrides)
    return rejection_reason(**listing)


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        pytest.param({}, None, id="NASDAQ stock"),
        pytest.param({"exchange": "NYSE"}, None, id="NYSE stock"),
        pytest.param({"exchange": "NYSE MKT"}, None, id="NYSE MKT stock"),
        pytest.param({"exchange": "AMEX"}, None, id="AMEX is NYSE MKT"),
        pytest.param({"exchange": "BATS"}, "exchange_not_allowed", id="BATS rejected"),
        pytest.param({"exchange": "NYSE ARCA"}, "exchange_not_allowed", id="ARCA rejected"),
        pytest.param({"asset_type": "ETF"}, "not_a_stock", id="ETF rejected"),
        pytest.param({"asset_type": "Mutual Fund"}, "not_a_stock", id="mutual fund rejected"),
        pytest.param({"exchange": "PINK"}, "exchange_not_allowed", id="OTC pink rejected"),
        pytest.param({"exchange": "OTCQX"}, "exchange_not_allowed", id="OTCQX rejected"),
        pytest.param({"exchange": "SHE"}, "exchange_not_allowed", id="Shenzhen rejected"),
        pytest.param({"price_currency": "CNY"}, "not_usd", id="non-USD rejected"),
        pytest.param({"end_date": date(2022, 10, 28)}, "not_trading", id="stopped trading"),
        pytest.param({"end_date": None}, "not_trading", id="no end date"),
        pytest.param({"end_date": date(2026, 11, 26)}, None, id="7 days old still ok"),
        pytest.param({"end_date": date(2026, 11, 25)}, "not_trading", id="8 days old stale"),
    ],
)
def test_rejection_reason(overrides, reason):
    assert _reason(**overrides) == reason


@pytest.mark.parametrize(
    ("ticker", "exchange", "reason"),
    [
        ("BRK-B", "NYSE", None),
        ("BF-A", "NYSE", None),
        ("MKC-V", "NYSE", None),
        ("GOOGL", "NASDAQ", None),
        ("ACONW", "NYSE", None),  # 5-letter rule is NASDAQ-only
        ("BAC-P-B", "NYSE", "not_common_stock"),
        ("AXIA-P", "NYSE", "not_common_stock"),
        ("AAC-WS", "NYSE", "not_common_stock"),
        ("ABC-W", "NYSE", "not_common_stock"),
        ("AAC-U", "NYSE", "not_common_stock"),
        ("DGAC-UN", "NYSE", "not_common_stock"),
        ("AIIA-R", "NYSE", "not_common_stock"),
        ("XYZ-RT", "AMEX", "not_common_stock"),
        ("ATEST-A", "NYSE", "not_common_stock"),
        ("NTEST", "NASDAQ", "not_common_stock"),
        ("ACONW", "NASDAQ", "not_common_stock"),
        ("AACIU", "NASDAQ", "not_common_stock"),
        ("ABCDR", "NASDAQ", "not_common_stock"),
    ],
)
def test_non_common_symbols_rejected(ticker, exchange, reason):
    assert _reason(ticker=ticker, exchange=exchange) == reason
