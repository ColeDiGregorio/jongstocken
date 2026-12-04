"""W2 done-when (context/WHEEL_PLAN.md): the seeded 5-week history from
test_standings_portfolios_api, with the Wheel, returns the expected scoreboard.

The players' effective returns (from that file) and the Wheel's:

| # | Cole  | Jon   | Aditya          | the Wheel                      | vs the Wheel (C/J/A) |
| 1 | +10%  | −10%  | +5%             | WAA 40 → 42: +5%               | beat / lost / tied   |
| 2 | +5%   | +5%   | missed → +5%    | WBB 50 → 53: +6%               | lost / lost / lost   |
| 3 | void                            | WCC 10 → 10: 0% (recorded)     | none (void)          |
| 4 | −10%  | +20%  | +10%            | no spin                        | none                 |
| 5 | +10%  | −10%  | +8%             | WEE 25 → 20: −20%              | beat / beat / beat   |

Overall: 3 weeks compared, the Wheel's sum +5 + 6 − 20 = −9%.
- Cole 2–1–0, sum +25%, edge +34%. Aditya 1–1–1, +18%, +27%. Jon 1–2–0, −15%, −6%.
- At least one of us beat it in weeks 1 and 5 (2); it beat all of us in week 2 (1).
December (weeks 1–3): weeks 1, 2; the Wheel +11%. Cole 1–1–0 +15% (edge +4%), Aditya
0–1–1 +10% (−1%), Jon 0–2–0 −5% (−16%). January (4–5): week 5 only.

The Wheel's portfolio at Jan 12 ($1 each): WAA 46/40 = 1.15, WBB 55/50 = 1.10, WCC stopped
Dec 30 at 8 → 0.80 cash, WEE 21/25 = 0.84. In $4, value $3.89, cash $0.80.
"""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.seed import seed_participants
from app.db.session import get_session
from app.main import app
from app.services import admin, wheel
from tests.integration.test_standings_portfolios_api import NOW, d, et, path, seed

WHEEL_PATHS = {
    "WAA": path(d(12, 8), "40", {d(12, 14): "42", d(12, 31): "44", d(1, 12): "46"}),
    "WBB": path(d(12, 15), "50", {d(12, 21): "53", d(1, 12): "55"}),
    "WCC": path(d(12, 22), "10", {d(12, 29): "9", d(12, 30): "8"}, last=d(12, 30)),
    "WEE": path(d(1, 5), "25", {d(1, 6): "24", d(1, 7): "22.5", d(1, 11): "20", d(1, 12): "21"}),
}
SPINS = {0: "WAA", 1: "WBB", 2: "WCC", 4: "WEE"}  # week index → stock; week 4 no spin


class Clock:
    def __init__(self, now):
        self.now = now


@pytest.fixture
def clock():
    return Clock(NOW)


@pytest.fixture
def client(db, clock):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    yield TestClient(app, headers={"Cf-Access-Authenticated-User-Email": "jon@example.com"})
    app.dependency_overrides.clear()


def with_wheel(db, now):
    """The 5-week history at `now`, plus the Wheel's spins, prices and results."""
    seed_participants(db, Settings(_env_file=None))
    players = {p.name: p for p in repo.list_participants(db)}
    weeks = seed(db, players, now)
    stocks = {
        t: repo.add_security(db, ticker=t, exchange="NYSE", asset_type="Stock") for t in WHEEL_PATHS
    }
    for ticker, bars in WHEEL_PATHS.items():
        for b in bars:
            if b.trade_date <= now.date():
                repo.upsert_daily_price(
                    db,
                    security_id=stocks[ticker].id,
                    trade_date=b.trade_date,
                    open=b.open,
                    close=b.close,
                    split_factor=b.split_factor,
                    source="test",
                )
    for i, ticker in SPINS.items():
        if i < len(weeks):
            repo.add_wheel_pick(
                db,
                week_id=weeks[i].id,
                security_id=stocks[ticker].id,
                pool_size=6000 + i,
                tries=1,
                at=weeks[i].lock_at,
            )
    if now.date() > d(12, 30):
        admin.delist_ticker(db, None, "WCC", d(12, 30))
    wheel.score_wheel(db, None, now)
    db.flush()
    return weeks


@pytest.fixture
def history(db):
    return with_wheel(db, NOW)


def get(client, url, status=200):
    resp = client.get(url)
    assert resp.status_code == status, resp.json()
    return resp.json()


def dec(x):
    return None if x is None else Decimal(x)


def record(body):
    return [
        (
            p["participant"]["name"],
            p["weeks"],
            p["beat"],
            p["lost"],
            p["tied"],
            dec(p["sum_return"]),
            dec(p["edge"]),
        )
        for p in body["players"]
    ]


# --- the scoreboard -------------------------------------------------------------------------


def test_scoreboard_overall(client, history):
    body = get(client, "/api/v1/wheel/scoreboard")
    assert body["scope"] == "overall"
    assert [w["id"] for w in body["weeks"]] == [history[i].id for i in (0, 1, 4)]
    assert [(n["week"]["id"], n["reason"]) for n in body["not_compared"]] == [
        (history[2].id, "void"),
        (history[3].id, "no_spin"),
    ]
    assert dec(body["wheel_sum_return"]) == Decimal("-0.09")
    assert (body["weeks_any_beat"], body["weeks_wheel_beat_all"]) == (2, 1)
    assert record(body) == [
        ("cole", 3, 2, 1, 0, Decimal("0.25"), Decimal("0.34")),
        ("aditya", 3, 1, 1, 1, Decimal("0.18"), Decimal("0.27")),
        ("jon", 3, 1, 2, 0, Decimal("-0.15"), Decimal("-0.06")),
    ]
    assert all(dec(p["wheel_sum_return"]) == Decimal("-0.09") for p in body["players"])


def test_scoreboard_by_month(client, history):
    dec_ = get(client, "/api/v1/wheel/scoreboard?scope=2026-12")
    assert [w["start_date"] for w in dec_["weeks"]] == ["2026-12-08", "2026-12-15"]
    assert dec(dec_["wheel_sum_return"]) == Decimal("0.11")
    assert record(dec_) == [
        ("cole", 2, 1, 1, 0, Decimal("0.15"), Decimal("0.04")),
        ("aditya", 2, 0, 1, 1, Decimal("0.10"), Decimal("-0.01")),
        ("jon", 2, 0, 2, 0, Decimal("-0.05"), Decimal("-0.16")),
    ]
    jan = get(client, "/api/v1/wheel/scoreboard?scope=2027-01")
    assert [w["start_date"] for w in jan["weeks"]] == ["2027-01-05"]
    assert [n["reason"] for n in jan["not_compared"]] == ["no_spin"]
    empty = get(client, "/api/v1/wheel/scoreboard?scope=2026-11")
    assert (empty["weeks"], empty["wheel_sum_return"]) == ([], "0")
    assert get(client, "/api/v1/wheel/scoreboard?scope=dec", 422)["code"] == "invalid_scope"


def test_not_scored_and_sat_out_weeks_arent_compared(client, db, history):
    row = repo.get_wheel_pick(db, history[0].id)
    row.start_price = row.end_price = row.return_pct = None  # score_wheel hasn't run yet
    wee = repo.get_active_security(db, "WEE")
    wee.last_trade_date, wee.final_price = d(1, 4), Decimal("25")  # stopped before week 5
    db.flush()
    body = get(client, "/api/v1/wheel/scoreboard")
    assert [(n["week"]["id"], n["reason"]) for n in body["not_compared"]] == [
        (history[0].id, "not_scored"),
        (history[2].id, "void"),
        (history[3].id, "no_spin"),
        (history[4].id, "sat_out"),
    ]
    week5 = get(client, f"/api/v1/weeks/{history[4].id}")["wheel"]
    assert (week5["status"], week5["ticker"]) == ("sat_out", "WEE")


# --- the Wheel in week views ----------------------------------------------------------------


def test_weekly_standings_say_who_lost_to_the_wheel(client, history):
    body = get(client, f"/api/v1/standings/weekly/{history[0].id}")
    assert [(r["participant"]["name"], r["vs_wheel"]) for r in body["results"]] == [
        ("cole", "beat"),
        ("aditya", "tied"),
        ("jon", "lost"),
    ]
    assert [w["name"] for w in body["winners"]] == ["cole"]  # the Wheel never wins
    w = body["wheel"]
    assert (w["status"], w["ticker"], w["pool_size"]) == ("spun", "WAA", 6000)
    assert [dec(w[k]) for k in ("start_price", "end_price", "return_pct")] == [
        Decimal(40),
        Decimal(42),
        Decimal("0.05"),
    ]
    assert w["spins_at"] == w["spun_at"] == "2026-12-07T16:00:00-05:00"
    # Week 2: Aditya missed; the penalty (+5%) still lost to the Wheel's +6%.
    week2 = get(client, f"/api/v1/standings/weekly/{history[1].id}")
    assert {r["participant"]["name"]: r["vs_wheel"] for r in week2["results"]} == {
        "cole": "lost",
        "jon": "lost",
        "aditya": "lost",
    }


def test_void_and_no_spin_weeks(client, history):
    void = get(client, f"/api/v1/standings/weekly/{history[2].id}")
    assert all(r["vs_wheel"] is None for r in void["results"])
    assert (void["wheel"]["status"], dec(void["wheel"]["return_pct"])) == ("spun", 0)
    none = get(client, f"/api/v1/standings/weekly/{history[3].id}")
    assert all(r["vs_wheel"] is None for r in none["results"])
    assert none["wheel"] == {
        "status": "no_spin",
        "spins_at": "2026-12-28T16:00:00-05:00",
        "ticker": None,
        "pool_size": None,
        "spun_at": None,
        "start_price": None,
        "end_price": None,
        "return_pct": None,
    }


def test_week_view_waiting_then_running(client, db, clock):
    # Thu Jan 7, 8:00 PM: week 5 runs. Before its spin, the Wheel is waiting.
    now = et(1, 7, 20)
    clock.now = now
    weeks = with_wheel(db, now)
    row = repo.get_wheel_pick(db, weeks[4].id)
    db.delete(row)
    db.flush()
    running = get(client, "/api/v1/weeks/running")
    assert running["week"]["id"] == weeks[4].id
    assert running["wheel"]["status"] == "waiting"
    assert running["wheel"]["return_so_far"] is None
    assert get(client, f"/api/v1/weeks/{weeks[4].id}")["wheel"]["status"] == "waiting"

    # Spun: its return so far, from the latest stored close (22.5 / 25 − 1 = −10%).
    repo.add_wheel_pick(
        db,
        week_id=weeks[4].id,
        security_id=repo.get_active_security(db, "WEE").id,
        pool_size=6004,
        tries=2,
        at=weeks[4].lock_at,
    )
    db.flush()
    w = get(client, "/api/v1/weeks/running")["wheel"]
    assert (w["status"], w["ticker"], w["source"]) == ("spun", "WEE", "close")
    assert [dec(w[k]) for k in ("start_price", "latest_price", "return_so_far")] == [
        Decimal(25),
        Decimal("22.5"),
        Decimal("-0.1"),
    ]
    assert w["return_pct"] is None  # official only once final
    assert w["as_of"] == "2027-01-07T16:00:00-05:00"
    # The players' rows are unchanged by it.
    assert {p["participant"]["name"] for p in get(client, "/api/v1/weeks/running")["picks"]} == {
        "cole",
        "jon",
        "aditya",
    }


# --- the Wheel's portfolio ------------------------------------------------------------------


def test_wheel_portfolio(client, history):
    body = get(client, "/api/v1/wheel/portfolio")
    assert body["valued_as_of"] == "2027-01-12"
    assert [
        (p["week_id"], p["picked_ticker"], p["status"], dec(p["value"])) for p in body["positions"]
    ] == [
        (history[0].id, "WAA", "held", Decimal("1.15")),
        (history[1].id, "WBB", "held", Decimal("1.10")),
        (history[2].id, "WCC", "cash", Decimal("0.80")),
        (history[4].id, "WEE", "held", Decimal("0.84")),
    ]
    assert [dec(body[k]) for k in ("dollars_in", "value", "gain", "cash")] == [
        Decimal(4),
        Decimal("3.89"),
        Decimal("-0.11"),
        Decimal("0.80"),
    ]
    assert body["positions"][2]["holding"]["last_trade_date"] == "2026-12-30"
    assert body["not_yet_priced"] == []


def test_wheel_left_out_of_the_players_portfolios_and_standings(client, history):
    shared = get(client, "/api/v1/portfolios/shared")
    tickers = {p["picked_ticker"] for p in shared["positions"]}
    assert not tickers & {"WAA", "WBB", "WCC", "WEE"}
    overall = get(client, "/api/v1/standings/overall")
    assert {r["participant"]["name"] for r in overall["by_sum"]} == {"cole", "jon", "aditya"}


def test_wheel_portfolio_before_any_spin(client, db):
    seed_participants(db, Settings(_env_file=None))
    body = get(client, "/api/v1/wheel/portfolio")
    assert (body["valued_as_of"], body["positions"], body["value"]) == (None, [], "0")


def test_wheel_needs_a_known_player(client, history):
    resp = client.get(
        "/api/v1/wheel/scoreboard", headers={"Cf-Access-Authenticated-User-Email": "x@y.z"}
    )
    assert resp.status_code == 403


def test_score_wheel_left_nothing_to_do(db, history):
    assert wheel.score_wheel(db, None, et(1, 12, 21)) is None
