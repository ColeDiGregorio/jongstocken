"""Research API end to end with a real database: search over securities, the allowed badge,
shared recently viewed (research_views), allowed-only earnings, and the 503 when no key is
set. Finnhub is served from recorded responses through respx."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.api.research import LiveTiming, get_live, get_live_timing, get_research
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.seed import seed_participants
from app.db.session import get_session
from app.main import app
from app.providers.finnhub import API_URL, FinnhubClient, WindowLimiter
from app.services import research as svc
from app.services.research_live import LiveTrade

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "finnhub"
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)  # 10:00 AM ET


def recorded(name: str) -> httpx.Response:
    body = json.loads((FIXTURES / name).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


class Clock:
    now = NOW


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


@pytest.fixture
def stocks(db):
    rows = {}
    for ticker, name, exchange in [
        ("AAPL", "Apple Inc", "NASDAQ"),
        ("APP", "Applovin Corp", "NASDAQ"),
        ("APLE", "Apple Hospitality REIT Inc", "NYSE"),
        ("BRK-B", "Berkshire Hathaway Inc Class B", "NYSE"),
        ("DELL", "Dell Technologies Inc", "NYSE"),
        ("AVGO", "Broadcom Inc", "NASDAQ"),
        ("COST", "Costco Wholesale Corp", "NASDAQ"),
        ("APPX", "Gone Apple Co", "NASDAQ"),
        ("MLP", None, "NYSE"),  # like prod: Tiingo's list has no names
    ]:
        rows[ticker] = repo.add_security(
            db, ticker=ticker, exchange=exchange, asset_type="Stock", name=name
        )
    rows["APPX"].status = "delisted"
    db.flush()
    return rows


@pytest.fixture
def api():
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture(autouse=True)
def finnhub_search(api):
    """Finnhub's symbol search; finds nothing unless a test says otherwise."""
    return api.get(f"{API_URL}/search").mock(
        return_value=httpx.Response(200, json={"count": 0, "result": []})
    )


@pytest.fixture
def research(clock):
    return svc.Research(
        client=FinnhubClient("test-key", WindowLimiter()),
        cache=svc.TtlCache(clock=lambda: clock.now),
    )


@pytest.fixture
def client(db, clock, players, stocks, research):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    app.dependency_overrides[get_research] = lambda: research
    yield TestClient(app, headers={"Cf-Access-Authenticated-User-Email": "jon@example.com"})
    app.dependency_overrides.clear()


def as_player(email: str) -> dict:
    return {"Cf-Access-Authenticated-User-Email": email}


def mock_aapl(api):
    api.get(f"{API_URL}/stock/profile2").mock(return_value=recorded("profile_aapl.json"))
    return api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_aapl.json"))


# --- search -------------------------------------------------------------------------------


def test_search_ticker_prefix_exact_first(client):
    hits = client.get("/api/v1/research/search", params={"q": "app"}).json()
    # exact ticker, then ticker prefixes (shorter first), then name matches
    assert [h["ticker"] for h in hits] == ["APP", "AAPL", "APLE"]
    assert "APPX" not in [h["ticker"] for h in hits]  # delisted


def test_search_by_name(client):
    hits = client.get("/api/v1/research/search", params={"q": "apple"}).json()
    assert {h["ticker"] for h in hits} == {"AAPL", "APLE"}


def test_search_class_share_forms(client):
    for q in ("brk.b", "BRK/B", "brk-b"):
        hits = client.get("/api/v1/research/search", params={"q": q}).json()
        assert hits[0]["ticker"] == "BRK-B"


def test_search_empty_and_wildcards(client, finnhub_search):
    assert client.get("/api/v1/research/search").json() == []
    assert client.get("/api/v1/research/search", params={"q": "%"}).json() == []
    assert finnhub_search.call_count == 0  # under 2 characters: local only


def test_search_adds_allowed_finnhub_name_matches(client, finnhub_search):
    finnhub_search.return_value = recorded("search_apple.json")
    hits = client.get("/api/v1/research/search", params={"q": "Apple"}).json()
    assert finnhub_search.calls.last.request.url.params["q"] == "apple"
    assert hits == [
        {"ticker": "AAPL", "name": "Apple Inc", "exchange": "NASDAQ"},  # local first
        {"ticker": "APLE", "name": "Apple Hospitality REIT Inc", "exchange": "NYSE"},
        # from Finnhub, allowed here; PTIV, SUNE, PNPL... aren't securities, so left out
        {"ticker": "MLP", "name": "Maui Land & Pineapple Company Inc", "exchange": "NYSE"},
    ]


def test_search_cached(client, finnhub_search):
    for _ in range(2):
        client.get("/api/v1/research/search", params={"q": "apple"})
    assert finnhub_search.call_count == 1


def test_search_survives_finnhub_failure(client, finnhub_search):
    finnhub_search.return_value = httpx.Response(500, text="down")
    resp = client.get("/api/v1/research/search", params={"q": "apple"})
    assert resp.status_code == 200
    assert {h["ticker"] for h in resp.json()} == {"AAPL", "APLE"}


def test_search_without_key_is_local_only(client):
    app.dependency_overrides[get_research] = lambda: svc.Research(client=None)
    hits = client.get("/api/v1/research/search", params={"q": "apple"}).json()
    assert {h["ticker"] for h in hits} == {"AAPL", "APLE"}


# --- stock page ---------------------------------------------------------------------------


def test_overview_json(client, api):
    mock_aapl(api)
    body = client.get("/api/v1/research/stocks/AAPL").json()
    assert body["allowed"] is True
    assert body["price"] == "346.85"  # decimal strings, never floats
    assert body["change_pct"] == "-0.011683"
    assert body["quote_time"] == "2026-12-03T16:00:00-05:00"
    assert body["freshness"] == {"as_of": "2026-12-04T10:00:00-05:00", "stale": False}


def test_class_share_path(client, api):
    api.get(f"{API_URL}/stock/profile2").mock(return_value=httpx.Response(200, json={}))
    quote = api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_brk_b.json"))
    body = client.get("/api/v1/research/stocks/BRK.B").json()
    assert body["ticker"] == "BRK-B"
    assert body["allowed"] is True
    assert quote.calls.last.request.url.params["symbol"] == "BRK.B"


def test_sections_route_to_their_handlers(client, api):
    api.get(f"{API_URL}/stock/peers").mock(return_value=recorded("peers_aapl.json"))
    body = client.get("/api/v1/research/stocks/AAPL/peers").json()
    assert body["ticker"] == "AAPL"
    dell = next(p for p in body["peers"] if p["ticker"] == "DELL")
    assert dell == {"ticker": "DELL", "name": "Dell Technologies Inc", "allowed": True}


def test_unknown_ticker_404(client, api):
    api.get(f"{API_URL}/stock/profile2").mock(return_value=recorded("profile_unknown.json"))
    api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_unknown.json"))
    resp = client.get("/api/v1/research/stocks/ZZQX")
    assert resp.status_code == 404
    assert resp.json()["code"] == "unknown_ticker"


def test_indexes(client, api):
    def answer(request: httpx.Request) -> httpx.Response:
        return recorded(f"quote_{request.url.params['symbol'].lower()}.json")

    api.get(f"{API_URL}/quote").mock(side_effect=answer)
    resp = client.get("/api/v1/research/indexes")
    assert resp.status_code == 200
    body = resp.json()
    assert [i["ticker"] for i in body["items"]] == ["SPY", "DIA", "QQQ", "USO"]
    assert body["items"][0] == {
        "key": "sp500",
        "label": "S&P 500",
        "ticker": "SPY",
        "price": "729.81",
        "change": "-9.37",
        "change_pct": "-0.012676",
        "previous_close": "739.18",
        "quote_time": "2026-12-04T14:34:12-05:00",
    }
    assert body["freshness"]["stale"] is False


def test_not_configured_503(client):
    app.dependency_overrides[get_research] = lambda: svc.Research(client=None)
    resp = client.get("/api/v1/research/market")
    assert resp.status_code == 503
    assert resp.json()["code"] == "research_not_configured"


def test_needs_a_known_player(client):
    resp = client.get("/api/v1/research/search", headers=as_player("stranger@x.test"))
    assert resp.status_code == 403


# --- calendars ----------------------------------------------------------------------------


def test_earnings_calendar_allowed_only(client, api):
    api.get(f"{API_URL}/calendar/earnings").mock(return_value=recorded("earnings_calendar.json"))
    body = client.get(
        "/api/v1/research/calendar/earnings", params={"from": "2026-12-08", "to": "2026-12-14"}
    ).json()
    tickers = {e["ticker"] for e in body["events"]}
    assert tickers and tickers <= {"AVGO", "COST", "AAPL", "APP", "APLE", "BRK-B", "DELL"}
    assert all(e["name"] for e in body["events"])


def test_calendar_weeks_from_today_et(client):
    body = client.get("/api/v1/research/calendar/weeks").json()  # NOW is Friday 2026-12-04
    assert [(w["first"], w["last"]) for w in body] == [
        ("2026-12-01", "2026-12-07"),
        ("2026-12-08", "2026-12-14"),
        ("2026-12-15", "2026-12-21"),
    ]
    assert body[0]["start_date"] == "2026-12-01" and body[0]["end_date"] == "2026-12-07"


def test_calendar_range_422(client):
    resp = client.get(
        "/api/v1/research/calendar/ipo", params={"from": "2026-12-01", "to": "2027-01-31"}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_range"


# --- shared recently viewed ---------------------------------------------------------------


def test_recent_views_shared_and_newest_first(client, api, clock, players):
    mock_aapl(api)
    client.get("/api/v1/research/stocks/AAPL")  # profile now cached
    saved = client.post("/api/v1/research/recent", json={"ticker": "aapl"}).json()
    assert saved["name"] == "Apple Inc."  # from the cached Finnhub profile
    assert saved["viewed_by"] == players["jon"].id

    clock.now = NOW + timedelta(minutes=5)
    saved = client.post("/api/v1/research/recent", json={"ticker": "BRK.B"}).json()
    assert saved["ticker"] == "BRK-B"
    assert saved["name"] == "Berkshire Hathaway Inc Class B"  # nothing cached: securities

    clock.now = NOW + timedelta(minutes=10)
    client.post(
        "/api/v1/research/recent", json={"ticker": "AAPL"}, headers=as_player("cole@example.com")
    )

    recent = client.get("/api/v1/research/recent").json()
    assert [(r["ticker"], r["viewed_by"]) for r in recent] == [
        ("AAPL", players["cole"].id),
        ("BRK-B", players["jon"].id),
    ]
    assert recent[0]["name"] == "Apple Inc."  # kept from the first view
    assert recent[0]["viewed_at"] == "2026-12-04T10:10:00-05:00"


def test_recording_a_view_never_calls_finnhub(client, api):
    route = api.route(host="finnhub.io")
    client.post("/api/v1/research/recent", json={"ticker": "DELL"})
    assert route.call_count == 0


def test_recent_view_invalid_ticker(client):
    resp = client.post("/api/v1/research/recent", json={"ticker": "not a ticker!"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_ticker"


# --- watchlist (R5) -----------------------------------------------------------------------

WATCH = "/api/v1/research/watchlist"


def test_watchlist_add_list_remove(client, api, clock, players):
    route = api.route(host="finnhub.io")
    first = client.put(f"{WATCH}/brk.b").json()
    assert first == {
        "ticker": "BRK-B",
        "name": "Berkshire Hathaway Inc Class B",  # from securities: nothing cached
        "added_at": "2026-12-04T10:00:00-05:00",
    }
    clock.now = NOW + timedelta(minutes=1)
    client.put(f"{WATCH}/DELL")
    clock.now = NOW + timedelta(minutes=2)
    again = client.put(f"{WATCH}/BRK-B").json()  # already there: unchanged
    assert again["added_at"] == "2026-12-04T10:00:00-05:00"

    assert [w["ticker"] for w in client.get(WATCH).json()] == ["DELL", "BRK-B"]  # newest first
    assert client.delete(f"{WATCH}/DELL").status_code == 204
    assert client.delete(f"{WATCH}/DELL").status_code == 204  # not there: fine
    assert [w["ticker"] for w in client.get(WATCH).json()] == ["BRK-B"]
    assert route.call_count == 0  # the watchlist never calls Finnhub


def test_watchlist_is_your_own(client):
    client.put(f"{WATCH}/AAPL")
    assert client.get(WATCH, headers=as_player("cole@example.com")).json() == []
    client.put(f"{WATCH}/AAPL", headers=as_player("cole@example.com"))
    client.delete(f"{WATCH}/AAPL", headers=as_player("cole@example.com"))
    assert [w["ticker"] for w in client.get(WATCH).json()] == ["AAPL"]  # Jon's is untouched


def test_watchlist_full(client):
    for i in range(svc.WATCHLIST_MAX):
        assert client.put(f"{WATCH}/W{i:02d}").status_code == 200
    resp = client.put(f"{WATCH}/XTRA")
    assert resp.status_code == 409
    assert resp.json()["code"] == "watchlist_full"
    assert client.put(f"{WATCH}/W00").status_code == 200  # one already there is still fine


def test_watchlist_invalid_ticker(client):
    resp = client.put(f"{WATCH}/not a ticker!")
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_ticker"


def test_watchlist_works_without_a_key(client, clock):
    app.dependency_overrides[get_research] = lambda: svc.Research(
        client=None, cache=svc.TtlCache(clock=lambda: clock.now)
    )
    assert client.put(f"{WATCH}/AAPL").status_code == 200
    assert [w["ticker"] for w in client.get(WATCH).json()] == ["AAPL"]


# --- insider sentiment and financials (R7) ------------------------------------------------


def test_insider_sentiment_json(client, api):
    api.get(f"{API_URL}/stock/insider-sentiment").mock(
        return_value=recorded("insider_sentiment_aapl.json")
    )
    body = client.get("/api/v1/research/stocks/AAPL/insider-sentiment").json()
    assert body["ticker"] == "AAPL"
    assert body["months"][-1] == {"month": "2026-11-01", "mspr": "-100", "change": -259594}


def test_financials_json(client, api):
    api.get(f"{API_URL}/stock/financials-reported").mock(
        return_value=recorded("financials_annual_aapl.json")
    )
    body = client.get("/api/v1/research/stocks/AAPL/financials").json()
    fy = body["years"][0]
    assert (fy["year"], fy["form"], fy["end_date"]) == (2026, "10-K", "2026-09-26")
    assert fy["eps_diluted"] == "8.98"
    assert fy["free_cash_flow"] == "136056000000"


# --- live prices (R7) ---------------------------------------------------------------------


class FakeLive:
    def __init__(self, trades=()):
        self.trades = {t.ticker: t for t in trades}
        self.joined: list[list[str]] = []
        self.left: list[list[str]] = []

    def join(self, tickers):
        tickers = list(tickers)
        self.joined.append(tickers)
        return tickers

    def leave(self, tickers):
        self.left.append(list(tickers))

    def latest(self, ticker):
        return self.trades.get(ticker)


@pytest.fixture
def fake_live(client):
    live = FakeLive(
        [LiveTrade("AAPL", svc.Decimal("347.02"), datetime(2026, 12, 4, 15, 59, 35, tzinfo=UTC))]
    )
    app.dependency_overrides[get_live] = lambda: live
    app.dependency_overrides[get_live_timing] = lambda: LiveTiming(
        tick=0.01, heartbeat=0.05, max_seconds=0.2
    )
    return live


def test_live_stream_sends_each_trade_once_then_ends(client, fake_live):
    resp = client.get("/api/v1/research/live?tickers=AAPL,brk.b,AAPL")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["cache-control"] == "no-cache"
    data = [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]
    assert data == [[{"ticker": "AAPL", "price": "347.02", "at": "2026-12-04T10:59:35-05:00"}]]
    assert ": ping" in resp.text  # heartbeats while nothing changes
    assert fake_live.joined == [["AAPL", "BRK-B"]]
    assert fake_live.left == [["AAPL", "BRK-B"]]  # always let go of the tickers


def test_live_checks_tickers(client, fake_live):
    resp = client.get("/api/v1/research/live?tickers=")
    assert resp.status_code == 422 and resp.json()["code"] == "invalid_ticker"
    resp = client.get("/api/v1/research/live?tickers=AAPL,$$$")
    assert resp.status_code == 422 and resp.json()["code"] == "invalid_ticker"
    many = ",".join(f"T{i}" for i in range(31))
    resp = client.get(f"/api/v1/research/live?tickers={many}")
    assert resp.status_code == 422 and resp.json()["code"] == "too_many_tickers"
    assert fake_live.joined == []


def test_live_without_a_key_503(client):
    app.dependency_overrides[get_live] = lambda: None
    resp = client.get("/api/v1/research/live?tickers=AAPL")
    assert resp.status_code == 503 and resp.json()["code"] == "research_not_configured"


def test_live_needs_a_known_player(client, fake_live):
    resp = client.get("/api/v1/research/live?tickers=AAPL", headers=as_player("x@x.test"))
    assert resp.status_code == 403
    assert fake_live.joined == []
