"""Record real Tiingo responses as test fixtures (tests never call Tiingo).

Run by hand, rarely: `uv run python scripts/record_tiingo_fixtures.py`
Uses TIINGO_API_KEY from .env and about 7 requests. Responses contain no key.
"""

import csv
import io
import json
import zipfile
from pathlib import Path

import httpx

from app.config import get_settings

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tiingo"
API = "https://api.tiingo.com"
SUPPORTED_TICKERS_URL = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"

REQUESTS = {
    # NVDA 10-for-1 split, effective 2024-06-10
    "daily_nvda_split.json": "/tiingo/daily/nvda/prices?startDate=2024-06-05&endDate=2024-06-14",
    # TWTR stopped trading after 2022-10-27 (taken private)
    "daily_twtr_last_days.json": (
        "/tiingo/daily/twtr/prices?startDate=2022-10-24&endDate=2022-11-04"
    ),
    "daily_unknown_ticker.json": "/tiingo/daily/notarealtickerxyz/prices?startDate=2024-06-05",
    "meta_aapl.json": "/tiingo/daily/aapl",
    "meta_brk_b.json": "/tiingo/daily/brk-b",
    "iex_aapl_msft.json": "/iex/?tickers=aapl,msft",
}

# Rows kept from the supported-tickers list: allowed stocks plus every kind of reject.
SAMPLE_TICKERS = {
    "AAPL",
    "MSFT",
    "NVDA",
    "BRK-B",
    "TSM",
    "BABA",  # stocks (incl. ADRs)
    "SPY",
    "QQQ",
    "VTI",
    "VFIAX",  # ETFs / mutual fund
    "TWTR",  # stopped trading
    "TCEHY",
    "NSRGY",  # OTC
}


def main() -> None:
    key = get_settings().tiingo_api_key.get_secret_value()
    if not key or key == "your-tiingo-api-key":
        raise SystemExit("Set TIINGO_API_KEY in .env first")
    OUT.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Token {key}"}
    with httpx.Client(base_url=API, headers=headers, timeout=30) as client:
        for name, path in REQUESTS.items():
            resp = client.get(path)
            body = {"status_code": resp.status_code, "json": resp.json()}
            (OUT / name).write_text(json.dumps(body, indent=2) + "\n")
            print(f"{resp.status_code} {name}")

    resp = httpx.get(SUPPORTED_TICKERS_URL, timeout=120)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        text = zf.read(zf.namelist()[0]).decode()
    rows = list(csv.DictReader(io.StringIO(text)))
    print(f"supported tickers: {len(rows)} rows; columns {list(rows[0])}")
    kept = [r for r in rows if r["ticker"].upper() in SAMPLE_TICKERS]
    sample = io.StringIO()
    writer = csv.DictWriter(sample, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(kept)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("supported_tickers.csv", sample.getvalue())
    (OUT / "supported_tickers_sample.zip").write_bytes(buf.getvalue())
    print(f"supported_tickers_sample.zip: {len(kept)} rows")


if __name__ == "__main__":
    main()
