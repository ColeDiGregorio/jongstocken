"""W4 (context/WHEEL_PLAN.md): the Wheel page's slot machine. GET /wheel/pull draws one stock
from everything the players can pick, just for fun; GET /wheel/reel gives tickers for the
reels. Neither stores anything nor calls a provider."""

from random import Random

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import Pick, WheelPick
from app.db.seed import seed_participants
from app.db.session import get_session
from app.main import app
from app.services import wheel, wheel_machine
from tests.integration.test_picks_api import MIDWEEK, add_week

TICKERS = ["AAPL", "MSFT", "BRK-B", "NVDA", "KO"]


@pytest.fixture
def setup(db):
    seed_participants(db, Settings(_env_file=None))
    players = {p.name: p for p in repo.list_participants(db)}
    stocks = {
        t: repo.add_security(db, ticker=t, exchange="NYSE", asset_type="Stock") for t in TICKERS
    }
    stopped = repo.add_security(db, ticker="GONE", exchange="NYSE", asset_type="Stock")
    stopped.last_trade_date = MIDWEEK.date()
    week = add_week(db)
    repo.save_pick(
        db,
        week_id=week.id,
        participant_id=players["jon"].id,
        security_id=stocks["NVDA"].id,
        at=MIDWEEK,
    )
    db.flush()
    return players, stocks


@pytest.fixture
def client(db):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: MIDWEEK
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    yield TestClient(app, headers={"Cf-Access-Authenticated-User-Email": "cole@example.com"})
    app.dependency_overrides.clear()


def test_pull_draws_from_the_whole_pool_and_never_a_stopped_stock(db, setup, monkeypatch):
    monkeypatch.setattr(wheel, "RNG", Random(7))
    seen = {wheel_machine.pull(db, MIDWEEK).security.ticker for _ in range(200)}
    assert seen == set(TICKERS)  # every pickable stock comes up; GONE never does


def test_pull_marks_a_stock_already_picked_this_week(db, setup):
    class Always:
        def choice(self, seq):
            return next(i for i in seq if i == setup[1]["NVDA"].id)

    p = wheel_machine.pull(db, MIDWEEK, Always())  # type: ignore[arg-type]
    assert p.security.ticker == "NVDA"
    assert p.taken_by is not None and p.taken_by.name == "jon"
    assert p.pool_size == len(TICKERS)


def test_pull_endpoint_is_fresh_and_stores_nothing(db, setup, client):
    before = (
        db.scalar(select(func.count()).select_from(Pick)),
        db.scalar(select(func.count()).select_from(WheelPick)),
    )
    r = client.get("/api/v1/wheel/pull")
    assert r.status_code == 200
    body = r.json()
    assert body["ticker"] in TICKERS
    assert body["pool_size"] == len(TICKERS)
    assert body["exchange"] == "NYSE"
    assert set(body) == {"ticker", "name", "exchange", "pool_size", "taken_by"}
    assert r.headers["cache-control"] == "no-store"
    after = (
        db.scalar(select(func.count()).select_from(Pick)),
        db.scalar(select(func.count()).select_from(WheelPick)),
    )
    assert after == before


def test_pull_with_no_stocks(db, client):
    seed_participants(db, Settings(_env_file=None))
    r = client.get("/api/v1/wheel/pull")
    assert r.status_code == 409
    assert r.json()["code"] == "empty_pool"


def test_reel_gives_distinct_pool_tickers(db, setup, client):
    r = client.get("/api/v1/wheel/reel", params={"n": 3})
    assert r.status_code == 200
    body = r.json()
    assert body["pool_size"] == len(TICKERS)
    assert len(body["tickers"]) == 3 == len(set(body["tickers"]))
    assert set(body["tickers"]) <= set(TICKERS)
    # asking for more than the pool gives the whole pool; past the cap is refused
    assert sorted(client.get("/api/v1/wheel/reel", params={"n": 50}).json()["tickers"]) == sorted(
        TICKERS
    )
    assert client.get("/api/v1/wheel/reel", params={"n": 61}).status_code == 422
