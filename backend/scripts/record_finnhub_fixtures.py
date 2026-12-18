"""Record real Finnhub responses as test fixtures (tests never call Finnhub).

Run by hand, rarely: `uv run python scripts/record_finnhub_fixtures.py [name.json ...]`
(names record just those files). Uses FINNHUB_API_KEY from .env and about 45 requests (a
second apart). The key goes in a
header and responses contain no key. Long lists are cut to keep the fixtures small.
"""

import json
import sys
import time
from pathlib import Path

import httpx

from app.config import get_settings

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "finnhub"
API = "https://finnhub.io/api/v1"

# Dates are fixed so a re-record asks for the same windows.
REQUESTS = {
    "profile_aapl.json": "/stock/profile2?symbol=AAPL",
    "profile_unknown.json": "/stock/profile2?symbol=NOTAREALXYZ",
    # The Wildcard's sector groups (context/WILDCARD_PLAN.md): one stock per Finnhub
    # industry it maps, plus a few it doesn't.
    "profile_nvda.json": "/stock/profile2?symbol=NVDA",
    "profile_msft.json": "/stock/profile2?symbol=MSFT",
    "profile_t.json": "/stock/profile2?symbol=T",
    "profile_nflx.json": "/stock/profile2?symbol=NFLX",
    "profile_jnj.json": "/stock/profile2?symbol=JNJ",
    "profile_amgn.json": "/stock/profile2?symbol=AMGN",
    "profile_jpm.json": "/stock/profile2?symbol=JPM",
    "profile_brk_b.json": "/stock/profile2?symbol=BRK.B",
    "profile_xom.json": "/stock/profile2?symbol=XOM",
    "profile_nee.json": "/stock/profile2?symbol=NEE",
    "profile_ko.json": "/stock/profile2?symbol=KO",
    "profile_amzn.json": "/stock/profile2?symbol=AMZN",
    "profile_tsla.json": "/stock/profile2?symbol=TSLA",
    "profile_cat.json": "/stock/profile2?symbol=CAT",
    "profile_ba.json": "/stock/profile2?symbol=BA",
    "profile_ups.json": "/stock/profile2?symbol=UPS",
    "profile_dow.json": "/stock/profile2?symbol=DOW",
    "profile_fcx.json": "/stock/profile2?symbol=FCX",
    "profile_pld.json": "/stock/profile2?symbol=PLD",
    "quote_aapl.json": "/quote?symbol=AAPL",
    "quote_brk_b.json": "/quote?symbol=BRK.B",
    "quote_unknown.json": "/quote?symbol=NOTAREALXYZ",
    "quote_spy.json": "/quote?symbol=SPY",
    "quote_dia.json": "/quote?symbol=DIA",
    "quote_qqq.json": "/quote?symbol=QQQ",
    "quote_uso.json": "/quote?symbol=USO",
    "metric_aapl.json": "/stock/metric?symbol=AAPL&metric=all",
    "recommendation_aapl.json": "/stock/recommendation?symbol=AAPL",
    "earnings_aapl.json": "/stock/earnings?symbol=AAPL",
    "next_earnings_aapl.json": "/calendar/earnings?from=2026-12-04&to=2027-04-03&symbol=AAPL",
    "news_aapl.json": "/company-news?symbol=AAPL&from=2026-11-27&to=2026-12-04",
    "peers_aapl.json": "/stock/peers?symbol=AAPL",
    "insiders_aapl.json": "/stock/insider-transactions?symbol=AAPL",
    "filings_aapl.json": "/stock/filings?symbol=AAPL",
    "market_status.json": "/stock/market-status?exchange=US",
    "market_news.json": "/news?category=general",
    "earnings_calendar.json": "/calendar/earnings?from=2026-12-08&to=2026-12-14",
    "ipo_calendar.json": "/calendar/ipo?from=2026-12-01&to=2026-12-21",
    "search_apple.json": "/search?q=apple&exchange=US",
    "insider_sentiment_aapl.json": (
        "/stock/insider-sentiment?symbol=AAPL&from=2025-12-01&to=2026-12-04"
    ),
    "financials_annual_aapl.json": "/stock/financials-reported?symbol=AAPL&freq=annual",
    "candle_forbidden.json": "/stock/candle?symbol=AAPL&resolution=D&from=1764000000&to=1764800000",
}

KEEP = 30  # rows kept from long lists
KEEP_REPORTS = 6  # financials-reported: each report is hundreds of line items


def trim(body):
    if isinstance(body, dict) and isinstance(body.get("data"), list) and "cik" in body:
        return {**body, "data": body["data"][:KEEP_REPORTS]}
    if isinstance(body, list):
        return body[:KEEP]
    if isinstance(body, dict) and isinstance(body.get("data"), list):
        return {**body, "data": body["data"][:KEEP]}
    if isinstance(body, dict) and isinstance(body.get("series"), dict):  # /stock/metric
        series = {
            freq: {name: points[:10] for name, points in by_name.items()}
            for freq, by_name in body["series"].items()
        }
        return {**body, "series": series}
    return body


def main() -> None:
    key = get_settings().finnhub_api_key.get_secret_value().strip()
    if not key:
        raise SystemExit("Set FINNHUB_API_KEY in .env first")
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=API, headers={"X-Finnhub-Token": key}, timeout=30) as client:
        names = sys.argv[1:] or list(REQUESTS)
        for name in names:
            path = REQUESTS[name]
            resp = client.get(path)
            body = {"status_code": resp.status_code, "json": trim(resp.json())}
            text = json.dumps(body, indent=2) + "\n"
            assert key not in text, "a response contained the key; not saved"
            (OUT / name).write_text(text)
            print(f"{resp.status_code} {name}")
            time.sleep(1.1)


if __name__ == "__main__":
    main()
