"""Frontend v1 backend additions: GET /me and GET /weeks/running (returns so far, display
only).

Week of Tue 2026-12-08..Mon 2026-12-14, locked Mon Dec 7 4:00 PM ET. Cole holds AAPL, Jon
MSFT, Aditya missed. Bars by hand:

| Stock | Dec 8 open | Dec 8 close | Dec 9 close | Live (Thu Dec 10, 1:45 PM ET) |
| ----- | ---------- | ----------- | ----------- | ----------------------------- |
| AAPL  | 100        | 101         | 104         | 106 -> 1.04 x 106/104 - 1 = +6% |
| MSFT  | 200        | 198         | 196         | none -> 196/200 - 1 = -2%      |
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain.calendar import week_for_anchor
from app.main import app

THU_2PM = datetime(2026, 12, 10, 19, 0, tzinfo=UTC)
MON_AFTER_LOCK = datetime(2026, 12, 7, 22, 0, tzinfo=UTC)  # 5:00 PM ET, before the start
TUE_11AM = datetime(2026, 12, 8, 16, 0, tzinfo=UTC)  # day 1, no bars stored yet


class Clock:
    now = THU_2PM


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


@pytest.fixture
def client(db, clock):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    yield TestClient(app, headers={"Cf-Access-Authenticated-User-Email": "jon@example.com"})
    app.dependency_overrides.clear()


@pytest.fixture
def week(db, players):
    span = week_for_anchor(date(2026, 12, 8))
    week = repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status="locked",
    )
    stocks = {}
    for ticker in ("AAPL", "MSFT"):
        stocks[ticker] = repo.add_security(db, ticker=ticker, exchange="NASDAQ", asset_type="Stock")
    db.flush()
    at = datetime(2026, 12, 5, tzinfo=UTC)
    repo.save_pick(
        db, week_id=week.id, participant_id=players["cole"].id, security_id=stocks["AAPL"].id, at=at
    )
    repo.save_pick(
        db, week_id=week.id, participant_id=players["jon"].id, security_id=stocks["MSFT"].id, at=at
    )
    return week, stocks


def bars(db, stocks):
    for ticker, rows in {
        "AAPL": [(date(2026, 12, 8), "100", "101"), (date(2026, 12, 9), "101", "104")],
        "MSFT": [(date(2026, 12, 8), "200", "198"), (date(2026, 12, 9), "197", "196")],
    }.items():
        for day, o, c in rows:
            repo.upsert_daily_price(
                db,
                security_id=stocks[ticker].id,
                trade_date=day,
                open=Decimal(o),
                close=Decimal(c),
                source="test",
            )


def test_me_is_the_signed_in_player(client, players):
    resp = client.get("/api/v1/me")
    assert resp.status_code == 200
    assert resp.json() == {"id": players["jon"].id, "name": "jon", "display_name": "Jon"}


def test_no_running_week_before_the_first_lock(client, players):
    resp = client.get("/api/v1/weeks/running")
    assert resp.status_code == 404
    assert resp.json()["code"] == "no_running_week"


def test_returns_so_far_close_and_live(client, db, week):
    _, stocks = week
    bars(db, stocks)
    repo.upsert_live_quote(
        db,
        security_id=stocks["AAPL"].id,
        price=Decimal("106"),
        as_of=datetime(2026, 12, 10, 18, 45, tzinfo=UTC),
    )
    body = client.get("/api/v1/weeks/running").json()
    assert body["week"]["start_date"] == "2026-12-08"
    assert (body["started"], body["ended"]) == (True, False)
    assert [m["name"] for m in body["missing"]] == ["aditya"]
    cole, jon = body["picks"]  # best first
    assert cole["participant"]["name"] == "cole"
    assert (cole["ticker"], cole["source"]) == ("AAPL", "live")
    assert Decimal(cole["start_price"]) == 100 and Decimal(cole["latest_price"]) == 106
    assert Decimal(cole["return_pct"]) == Decimal("0.06")
    assert cole["as_of"] == "2026-12-10T13:45:00-05:00"
    assert (jon["ticker"], jon["source"]) == ("MSFT", "close")
    assert Decimal(jon["return_pct"]) == Decimal("-0.02")
    assert jon["as_of"] == "2026-12-09T16:00:00-05:00"  # Wednesday's close


def test_stale_live_quote_ignored(client, db, week):
    _, stocks = week
    bars(db, stocks)
    repo.upsert_live_quote(
        db,
        security_id=stocks["AAPL"].id,
        price=Decimal("90"),
        as_of=datetime(2026, 12, 9, 18, 0, tzinfo=UTC),
    )  # older than Dec 9 close
    cole = client.get("/api/v1/weeks/running").json()["picks"][0]
    assert cole["source"] == "close" and Decimal(cole["return_pct"]) == Decimal("0.04")


def test_after_lock_before_start(client, week, clock):
    clock.now = MON_AFTER_LOCK
    body = client.get("/api/v1/weeks/running").json()
    assert body["started"] is False
    assert all(p["return_pct"] is None and p["start_price"] is None for p in body["picks"])


def test_day_one_live_price_without_start_price(client, db, week, clock):
    _, stocks = week
    clock.now = TUE_11AM
    repo.upsert_live_quote(
        db,
        security_id=stocks["MSFT"].id,
        price=Decimal("201.5"),
        as_of=datetime(2026, 12, 8, 15, 45, tzinfo=UTC),
    )
    picks = {p["ticker"]: p for p in client.get("/api/v1/weeks/running").json()["picks"]}
    assert Decimal(picks["MSFT"]["latest_price"]) == Decimal("201.5")
    assert picks["MSFT"]["return_pct"] is None and picks["MSFT"]["source"] == "live"
    assert picks["AAPL"]["latest_price"] is None


def test_week_running_route_not_read_as_an_id(client, week):
    assert client.get("/api/v1/weeks/running").status_code == 200
