"""Record real Finnhub responses as test fixtures (tests never call Finnhub).

Run by hand, rarely: `uv run python scripts/record_finnhub_fixtures.py`
Uses FINNHUB_API_KEY from .env and about 19 requests (a second apart). The key goes in a
header and responses contain no key. Long lists are cut to keep the fixtures small.
"""

import json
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
    "quote_aapl.json": "/quote?symbol=AAPL",
    "quote_brk_b.json": "/quote?symbol=BRK.B",
    "quote_unknown.json": "/quote?symbol=NOTAREALXYZ",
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
    "candle_forbidden.json": "/stock/candle?symbol=AAPL&resolution=D&from=1764000000&to=1764800000",
}

KEEP = 30  # rows kept from long lists


def trim(body):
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
        for name, path in REQUESTS.items():
            resp = client.get(path)
            body = {"status_code": resp.status_code, "json": trim(resp.json())}
            text = json.dumps(body, indent=2) + "\n"
            assert key not in text, "a response contained the key; not saved"
            (OUT / name).write_text(text)
            print(f"{resp.status_code} {name}")
            time.sleep(1.1)


if __name__ == "__main__":
    main()
