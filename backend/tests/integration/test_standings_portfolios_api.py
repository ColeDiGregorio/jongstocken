"""Phase 8 done-when: a seeded 5-week history returns the expected tables.

Five weeks, two months (a week's month is the month it ends in):

| # | trading days    | month   | Cole      | Jon       | Aditya          | winner(s) |
| 1 | Dec 8 – Dec 14  | 2026-12 | AAA +10%  | BBB −10%  | CCC +5%         | Cole      |
| 2 | Dec 15 – Dec 21 | 2026-12 | DDD +5%   | EEE +5%   | missed → +5%    | Cole, Jon |
| 3 | Dec 22 – Dec 28 | 2026-12 | void: nobody picked (Christmas)         | —         |
| 4 | Dec 29 – Jan 4  | 2027-01 | FFF −10%  | GGG +20%  | HHH +10%        | Jon       |
| 5 | Jan 5 – Jan 11  | 2027-01 | III +10%  | KKK −10%  | JJJ +8% (split) | Cole      |

- Week 2: Cole and Jon tie for the worst return, so missing Aditya gets +5%, can't win, and
  Aditya's picks-value $1 is credited in Cole's DDD (the lower participant id).
- Week 4 starts in December and ends Jan 4 (Jan 1 holiday), so it counts in January.
- JJJ: open 100 on Jan 5, 2-for-1 split on Jan 7, close 54 on Jan 11: 54 × 2 / 100 − 1 = +8%.
- BBB stops trading Dec 17 at 40 (Cole delists it): Jon's $1 is 40 / 50 = $0.80 cash.
  Jon rolls it into LLL, bought at the Dec 21 open of 20.

Every closing price that matters, and each $1's value (close × splits / buy open):

| stock | bought        | Dec 31 close → value | Jan 12 close → value |
| AAA   | Dec 8 @ 100   | 120 → 1.20           | 125 → 1.25           |
| BBB→LLL | Dec 8 @ 50  | 0.80 × 25/20 → 1.00  | 0.80 × 30/20 → 1.20  |
| CCC   | Dec 8 @ 20    | 22 → 1.10            | 24 → 1.20            |
| DDD   | Dec 15 @ 40   | 42 → 1.05            | 44 → 1.10            |
| EEE   | Dec 15 @ 10   | 11 → 1.10            | 9 → 0.90             |
| FFF   | Dec 29 @ 30   |                      | 33 → 1.10            |
| GGG   | Dec 29 @ 25   |                      | 30 → 1.20            |
| HHH   | Dec 29 @ 80   |                      | 72 → 0.90            |
| III   | Jan 5 @ 60    |                      | 66 → 1.10            |
| KKK   | Jan 5 @ 10    |                      | 9.5 → 0.95           |
| JJJ   | Jan 5 @ 100   |                      | 55 × 2 → 1.10        |

"Now" is Tue Jan 12, 2027, 8:00 PM ET: every price through Jan 12 is stored.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import DailyPrice
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain.calendar import EASTERN, last_closed_session, trading_days, week_for_anchor
from app.main import app
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider
from app.services import admin
from app.services.fetching import fetch_needed_prices
from app.services.results import finalize_due_weeks
from app.services.rollovers import fill_rollover_prices, next_open_day, request_rollover


def d(month: int, day: int) -> date:
    return date(2026 if month == 12 else 2027, month, day)


def et(month: int, day: int, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(d(month, day), datetime.min.time(), tzinfo=EASTERN).replace(
        hour=hh, minute=mm
    )


END = d(1, 12)
NOW = et(1, 12, 20)
ROLL_AT = et(12, 18, 10)  # Fri Dec 18, 10:00 AM ET: Jon rolls BBB's cash into LLL


def path(first, open_, closes, splits=None, last=END) -> list[DailyBar]:
    """A bar for every trading day first..last. Each close is the latest one given (the
    first day's close defaults to its open); each later open is the previous close,
    adjusted for that day's split."""
    out, close = [], Decimal(open_)
    for day in trading_days(first, last):
        split = Decimal((splits or {}).get(day, "1"))
        o = Decimal(open_) if day == first else close / split
        close = Decimal(closes.get(day, close))
        out.append(DailyBar(day, o, close, split, 1000))
    return out


PATHS = {
    "AAA": path(d(12, 8), "100", {d(12, 14): "110", d(12, 30): "120", d(1, 12): "125"}),
    "BBB": path(d(12, 8), "50", {d(12, 14): "45", d(12, 17): "40"}, last=d(12, 17)),
    "CCC": path(d(12, 8), "20", {d(12, 14): "21", d(12, 31): "22", d(1, 12): "24"}),
    "DDD": path(d(12, 15), "40", {d(12, 21): "42", d(1, 12): "44"}),
    "EEE": path(d(12, 15), "10", {d(12, 21): "10.5", d(12, 31): "11", d(1, 12): "9"}),
    "LLL": path(d(12, 21), "20", {d(12, 31): "25", d(1, 12): "30"}),
    "FFF": path(d(12, 29), "30", {d(1, 4): "27", d(1, 12): "33"}),
    "GGG": path(d(12, 29), "25", {d(1, 4): "30"}),
    "HHH": path(d(12, 29), "80", {d(1, 4): "88", d(1, 12): "72"}),
    "III": path(d(1, 5), "60", {d(1, 11): "66"}),
    "KKK": path(d(1, 5), "10", {d(1, 11): "9", d(1, 12): "9.5"}),
    "JJJ": path(d(1, 5), "100", {d(1, 7): "50", d(1, 11): "54", d(1, 12): "55"}, {d(1, 7): "2"}),
}

WEEKS = [
    (d(12, 8), {"cole": "AAA", "jon": "BBB", "aditya": "CCC"}),
    (d(12, 15), {"cole": "DDD", "jon": "EEE"}),
    (d(12, 22), {}),
    (d(12, 29), {"cole": "FFF", "jon": "GGG", "aditya": "HHH"}),
    (d(1, 5), {"cole": "III", "jon": "KKK", "aditya": "JJJ"}),
]


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


def seed(db, players, now, *, roll=True) -> list:
    """The history as it stands at `now`: weeks whose lock has passed, prices through the
    last close, BBB delisted and rolled (if `roll` and it's past ROLL_AT), weeks finalized."""
    securities = {
        t: repo.add_security(db, ticker=t, exchange="NASDAQ", asset_type="Stock") for t in PATHS
    }
    weeks = []
    for anchor, picks in WEEKS:
        span = week_for_anchor(anchor)
        if span.lock_at > now:
            break
        week = repo.add_week(
            db,
            start_date=span.start_date,
            end_date=span.end_date,
            lock_at=span.lock_at,
            month_key=span.month_key,
            status="locked",
        )
        weeks.append(week)
        for name, ticker in picks.items():
            repo.save_pick(
                db,
                week_id=week.id,
                participant_id=players[name].id,
                security_id=securities[ticker].id,
                at=span.lock_at - timedelta(days=1),
            )
    through = last_closed_session(now)
    for ticker, bars in PATHS.items():
        for b in bars:
            if b.trade_date <= through:
                repo.upsert_daily_price(
                    db,
                    security_id=securities[ticker].id,
                    trade_date=b.trade_date,
                    open=b.open,
                    close=b.close,
                    split_factor=b.split_factor,
                    source="test",
                )
    if now >= ROLL_AT:
        admin.delist_ticker(db, None, "BBB", d(12, 17))
        if roll:
            jon = players["jon"]
            request_rollover(
                db,
                participant_id=jon.id,
                player=jon,
                week_id=weeks[0].id,
                raw_ticker="LLL",
                now=ROLL_AT,
            )
    fill_rollover_prices(db)
    finalize_due_weeks(db, None, now)
    db.flush()
    return weeks


class Clock:
    def __init__(self, now: datetime):
        self.now = now


@pytest.fixture
def clock():
    return Clock(NOW)


@pytest.fixture
def client(db, clock):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def history(db, players):
    return seed(db, players, NOW)


def get(client, url, email="cole@example.com", status=200):
    resp = client.get(url, headers={"Cf-Access-Authenticated-User-Email": email})
    assert resp.status_code == status, resp.json()
    return resp.json()


def dec(x):
    return None if x is None else Decimal(x)


def names(people):
    return [p["name"] for p in people]


def table(rows):
    """{name: (rank, weeks, sum, wins, picks value, dollars in)} in ranked order."""
    return [
        (
            r["participant"]["name"],
            r["rank"],
            r["weeks"],
            dec(r["sum_return"]),
            r["wins"],
            dec(r["picks_value"]),
            dec(r["dollars_in"]),
        )
        for r in rows
    ]


# --- weekly -------------------------------------------------------------------------------


def test_weeks_finalized_as_expected(history):
    assert [w.status for w in history] == ["final", "final", "void", "final", "final"]
    assert [w.month_key for w in history] == ["2026-12"] * 3 + ["2027-01"] * 2


def test_weekly_week_1(client, history):
    body = get(client, f"/api/v1/standings/weekly/{history[0].id}")
    assert body["week"]["start_date"] == "2026-12-08"
    assert body["void"] is False
    assert names(body["winners"]) == ["cole"]
    assert body["missed"] == []
    assert [
        (
            r["participant"]["name"],
            r["ticker"],
            dec(r["start_price"]),
            dec(r["end_price"]),
            dec(r["return_pct"]),
            dec(r["effective_return_pct"]),
            r["is_winner"],
        )
        for r in body["results"]
    ] == [
        ("cole", "AAA", Decimal(100), Decimal(110), Decimal("0.1"), Decimal("0.1"), True),
        ("aditya", "CCC", Decimal(20), Decimal(21), Decimal("0.05"), Decimal("0.05"), False),
        ("jon", "BBB", Decimal(50), Decimal(45), Decimal("-0.1"), Decimal("-0.1"), False),
    ]


def test_weekly_week_2_tie_and_missed_pick(client, history, players):
    body = get(client, f"/api/v1/standings/weekly/{history[1].id}")
    assert names(body["winners"]) == ["cole", "jon"]
    assert names(body["missed"]) == ["aditya"]
    aditya = body["results"][-1]
    assert aditya["participant"]["name"] == "aditya"
    assert (aditya["ticker"], aditya["missed"], aditya["return_pct"]) == (None, True, None)
    assert dec(aditya["effective_return_pct"]) == Decimal("0.05")
    assert aditya["is_winner"] is False
    assert aditya["credited_from"]["name"] == "cole"
    assert [r["credited_from"] for r in body["results"][:2]] == [None, None]


def test_weekly_void_week(client, history):
    body = get(client, f"/api/v1/standings/weekly/{history[2].id}")
    assert body["void"] is True
    assert body["winners"] == []
    assert names(body["missed"]) == ["cole", "jon", "aditya"]
    assert all(r["effective_return_pct"] is None for r in body["results"])
    assert all(r["credited_from"] is None for r in body["results"])


def test_weekly_refused_until_final(client, db, players):
    weeks = seed(db, players, et(1, 11, 18))  # week 5's last day, before finalize at 7 PM
    assert weeks[-1].status == "locked"
    body = get(client, f"/api/v1/standings/weekly/{weeks[-1].id}", status=409)
    assert body["code"] == "week_not_final"
    assert "Mon Jan 11, 7:00 PM ET" in body["message"]
    assert get(client, "/api/v1/standings/weekly/999999", status=404)["code"] == "week_not_found"


# --- monthly ------------------------------------------------------------------------------


def test_monthly_december(client, history):
    body = get(client, "/api/v1/standings/monthly/2026-12")
    assert body["month"] == "2026-12"
    assert [w["start_date"] for w in body["weeks"]] == ["2026-12-08", "2026-12-15", "2026-12-22"]
    assert body["weeks_not_final"] == []
    assert body["valued_as_of"] == "2026-12-31"  # the month's last trading day
    # Cole 0.10 + 0.05; Jon −0.10 + 0.05; Aditya 0.05 + 0.05 (missed). Values at Dec 31:
    # Cole AAA 1.20 + DDD 1.05; Jon LLL 1.00 + EEE 1.10; Aditya CCC 1.10 + DDD (credited) 1.05.
    cole = ("cole", 1, 2, Decimal("0.15"), 2, Decimal("2.25"), Decimal(2))
    jon = ("jon", 3, 2, Decimal("-0.05"), 1, Decimal("2.10"), Decimal(2))
    aditya = ("aditya", 2, 2, Decimal("0.10"), 0, Decimal("2.15"), Decimal(2))
    assert table(body["by_sum"]) == [cole, aditya, jon]
    assert table(body["by_picks_value"]) == [cole, aditya, jon]
    assert table(body["by_wins"]) == [cole, (*jon[:1], 2, *jon[2:]), (*aditya[:1], 3, *aditya[2:])]
    assert dec(body["by_sum"][0]["picks_gain"]) == Decimal("0.25")


def test_monthly_january_counts_the_week_crossing_months(client, history):
    body = get(client, "/api/v1/standings/monthly/2027-01")
    assert [w["start_date"] for w in body["weeks"]] == ["2026-12-29", "2027-01-05"]
    assert body["valued_as_of"] == "2027-01-12"  # January still running: latest close
    # Cole −0.10 + 0.10; Jon 0.20 − 0.10; Aditya 0.10 + 0.08.
    # Values at Jan 12: Cole 1.10 + 1.10; Jon 1.20 + 0.95; Aditya 0.90 + 1.10.
    cole = ("cole", 0, 2, Decimal("0"), 1, Decimal("2.20"), Decimal(2))
    jon = ("jon", 0, 2, Decimal("0.10"), 1, Decimal("2.15"), Decimal(2))
    aditya = ("aditya", 0, 2, Decimal("0.18"), 0, Decimal("2.00"), Decimal(2))

    def ranked(*rows):
        return [(r[0], rank, *r[2:]) for rank, r in enumerate(rows, start=1)]

    assert table(body["by_sum"]) == ranked(aditya, jon, cole)
    # Cole and Jon have one win each; Jon is ahead on sum of %.
    assert table(body["by_wins"]) == ranked(jon, cole, aditya)
    assert table(body["by_picks_value"]) == ranked(cole, jon, aditya)


def test_monthly_without_weeks_and_bad_month(client, history):
    body = get(client, "/api/v1/standings/monthly/2026-11")
    assert body["weeks"] == [] and body["valued_as_of"] is None
    assert all(r["rank"] == 1 and r["weeks"] == 0 for r in body["by_sum"])
    assert dec(body["by_sum"][0]["picks_value"]) == 0
    for bad in ("2026-13", "2026-1", "december"):
        assert get(client, f"/api/v1/standings/monthly/{bad}", status=422)["code"] == (
            "invalid_month"
        )


def test_monthly_lists_running_week_as_not_final(client, db, players, clock):
    clock.now = et(1, 8, 20)  # week 5 is running
    seed(db, players, clock.now)
    body = get(client, "/api/v1/standings/monthly/2027-01")
    assert [w["start_date"] for w in body["weeks"]] == ["2026-12-29"]
    assert [w["start_date"] for w in body["weeks_not_final"]] == ["2027-01-05"]
    assert body["valued_as_of"] == "2027-01-08"


# --- overall ------------------------------------------------------------------------------


def test_overall(client, history):
    body = get(client, "/api/v1/standings/overall")
    assert len(body["weeks"]) == 5
    assert body["valued_as_of"] == "2027-01-12"
    # Sum: Cole 0.15 + 0; Jon −0.05 + 0.10; Aditya 0.10 + 0.18. Wins: 3, 2, 0.
    # Value now: Cole 1.25 + 1.10 + 1.10 + 1.10; Jon 1.20 + 0.90 + 1.20 + 0.95;
    # Aditya 1.20 + 1.10 (credited DDD) + 0.90 + 1.10. Four $1 each (the void week has none).
    cole = ("cole", 0, 4, Decimal("0.15"), 3, Decimal("4.55"), Decimal(4))
    jon = ("jon", 0, 4, Decimal("0.05"), 2, Decimal("4.25"), Decimal(4))
    aditya = ("aditya", 0, 4, Decimal("0.28"), 0, Decimal("4.30"), Decimal(4))

    def ranked(*rows):
        return [(r[0], rank, *r[2:]) for rank, r in enumerate(rows, start=1)]

    assert table(body["by_sum"]) == ranked(aditya, cole, jon)
    assert table(body["by_wins"]) == ranked(cole, jon, aditya)
    assert table(body["by_picks_value"]) == ranked(cole, aditya, jon)


def test_values_wait_for_a_missing_price(client, db, history, players):
    """KKK's Jan 12 bar isn't stored yet: everything is valued at the Jan 11 close."""
    kkk = repo.get_active_security(db, "KKK")
    db.execute(
        delete(DailyPrice).where(DailyPrice.security_id == kkk.id, DailyPrice.trade_date == END)
    )
    overall = get(client, "/api/v1/standings/overall")
    assert overall["valued_as_of"] == "2027-01-11"
    jon = get(client, f"/api/v1/portfolios/{players['jon'].id}")
    assert jon["valued_as_of"] == "2027-01-11"
    # LLL closed 25 on Jan 11 (0.80 × 25/20), EEE 11, GGG 30, KKK 9.
    assert [dec(p["value"]) for p in jon["positions"]] == [
        Decimal("1.00"),
        Decimal("1.10"),
        Decimal("1.20"),
        Decimal("0.90"),
    ]


def test_before_the_close_values_use_the_previous_close(client, history, clock):
    clock.now = et(1, 12, 15)  # Jan 12, 3:00 PM: Jan 12 hasn't closed
    assert get(client, "/api/v1/standings/overall")["valued_as_of"] == "2027-01-11"


# --- portfolios ---------------------------------------------------------------------------


def positions(body):
    return [
        (
            p["participant"]["name"],
            p["picked_ticker"],
            p["holding"]["ticker"],
            p["status"],
            dec(p["cost"]),
            dec(p["value"]),
        )
        for p in body["positions"]
    ]


def test_personal_portfolio(client, history, players):
    body = get(client, f"/api/v1/portfolios/{players['jon'].id}", email="aditya@example.com")
    assert body["participant"]["name"] == "jon"
    assert body["valued_as_of"] == "2027-01-12"
    assert positions(body) == [
        ("jon", "BBB", "LLL", "held", Decimal(1), Decimal("1.20")),
        ("jon", "EEE", "EEE", "held", Decimal(1), Decimal("0.90")),
        ("jon", "GGG", "GGG", "held", Decimal(1), Decimal("1.20")),
        ("jon", "KKK", "KKK", "held", Decimal(1), Decimal("0.95")),
    ]
    first = body["positions"][0]
    assert first["week_id"] == history[0].id
    assert first["rollovers"] == [
        {
            "ticker": "LLL",
            "bought_on": "2026-12-21",
            "buy_price": "20.0000",
            "last_trade_date": None,
        }
    ]
    assert (dec(body["dollars_in"]), dec(body["value"]), dec(body["gain"])) == (
        Decimal(4),
        Decimal("4.25"),
        Decimal("0.25"),
    )
    assert dec(body["cash"]) == 0 and body["not_yet_priced"] == []


def test_personal_portfolio_leaves_out_missed_weeks(client, history, players):
    body = get(client, f"/api/v1/portfolios/{players['aditya'].id}")
    # Aditya missed week 2: no position (the credited $1 is for scoring only).
    assert [p[1] for p in positions(body)] == ["CCC", "HHH", "JJJ"]
    assert dec(body["value"]) == Decimal("3.20")


def test_shared_portfolio(client, history):
    body = get(client, "/api/v1/portfolios/shared")
    assert body["participant"] is None
    assert len(body["positions"]) == 11  # every pick anyone actually made
    assert positions(body)[:3] == [
        ("cole", "AAA", "AAA", "held", Decimal(3), Decimal("3.75")),
        ("jon", "BBB", "LLL", "held", Decimal(3), Decimal("3.60")),
        ("aditya", "CCC", "CCC", "held", Decimal(3), Decimal("3.60")),
    ]
    # $1 each: Cole 4.55 + Jon 4.25 + Aditya 3.20 = 12.00, times 3 people.
    assert (dec(body["dollars_in"]), dec(body["value"]), dec(body["gain"])) == (
        Decimal(33),
        Decimal("36.00"),
        Decimal("3.00"),
    )


def test_unknown_participant(client, history):
    assert get(client, "/api/v1/portfolios/999999", status=404)["code"] == "unknown_participant"


def test_standings_need_a_known_player(client, history):
    resp = client.get(
        "/api/v1/standings/overall",
        headers={"Cf-Access-Authenticated-User-Email": "stranger@example.com"},
    )
    assert resp.status_code == 403 and resp.json()["code"] == "unknown_player"


# --- rollovers ----------------------------------------------------------------------------


def post_rollover(client, player, week_id, ticker, email=None):
    return client.post(
        f"/api/v1/portfolios/{player.id}/rollovers",
        json={"week_id": week_id, "ticker": ticker},
        headers={"Cf-Access-Authenticated-User-Email": email or player.email},
    )


def test_rollover_flow(client, db, players, clock):
    """Fri Dec 18: BBB stopped Dec 17 at 40. Jon rolls it into LLL at Mon Dec 21's open."""
    jon, cole = players["jon"], players["cole"]
    clock.now = ROLL_AT
    weeks = seed(db, players, ROLL_AT, roll=False)
    week1, week2 = weeks[0].id, weeks[1].id

    body = get(client, f"/api/v1/portfolios/{jon.id}")
    assert body["valued_as_of"] == "2026-12-17"
    # BBB: cash at 40 / 50. EEE (week 2, running) closed 10 on Dec 17.
    assert positions(body) == [
        ("jon", "BBB", "BBB", "cash", Decimal(1), Decimal("0.80")),
        ("jon", "EEE", "EEE", "held", Decimal(1), Decimal("1.00")),
    ]
    assert body["positions"][0]["holding"]["last_trade_date"] == "2026-12-17"
    assert dec(body["cash"]) == Decimal("0.80")

    # Refusals.
    resp = post_rollover(client, jon, week1, "LLL", email=cole.email)
    assert (resp.status_code, resp.json()["code"]) == (403, "not_your_position")
    resp = post_rollover(client, jon, week2, "LLL")
    assert (resp.status_code, resp.json()["code"]) == (409, "position_not_frozen")
    resp = post_rollover(client, cole, week2, "LLL")  # Cole's DDD still trades
    assert (resp.status_code, resp.json()["code"]) == (409, "position_not_frozen")
    resp = post_rollover(client, jon, 999999, "LLL")
    assert (resp.status_code, resp.json()["code"]) == (404, "position_not_found")
    resp = post_rollover(client, jon, week1, "ZZZZ")
    assert (resp.status_code, resp.json()["code"]) == (422, "ticker_not_allowed")
    resp = post_rollover(client, jon, week1, "BBB")  # delisted
    assert (resp.status_code, resp.json()["code"]) == (422, "ticker_not_allowed")

    # The rollover: bought at the next open (Mon Dec 21); its price isn't known yet.
    resp = post_rollover(client, jon, week1, "lll")
    assert resp.status_code == 201, resp.json()
    assert resp.json() == {
        "week_id": week1,
        "participant": {"id": jon.id, "name": "jon", "display_name": "Jon"},
        "sold_ticker": "BBB",
        "ticker": "LLL",
        "rolled_on": "2026-12-21",
        "start_price": None,
    }
    resp = post_rollover(client, jon, week1, "AAA")
    assert (resp.status_code, resp.json()["code"]) == (409, "position_not_frozen")
    assert "already rolling into LLL" in resp.json()["message"]

    first = get(client, f"/api/v1/portfolios/{jon.id}")["positions"][0]
    assert (first["status"], dec(first["value"])) == ("rolling", Decimal("0.80"))
    assert first["rolling_into"]["ticker"] == "LLL"
    assert first["rolling_into"]["buy_price"] is None

    # Mon Dec 21, 6:00 PM: fetch_prices stores the day's bars and fills in the open.
    fake = FakeProvider(bars=PATHS)
    clock.now = et(12, 21, 18)
    result = fetch_needed_prices(db, fake, clock.now)
    assert result.rollovers_priced == 1
    assert fetch_needed_prices(db, fake, clock.now).rollovers_priced == 0  # idempotent
    rollover = repo.list_rollovers(db, repo.get_pick(db, week1, jon.id).id)[0]
    assert rollover.start_price == Decimal(20)

    first = get(client, f"/api/v1/portfolios/{jon.id}")["positions"][0]
    assert (first["status"], first["holding"]["ticker"], first["holding"]["buy_price"]) == (
        "held",
        "LLL",
        "20.0000",
    )
    assert dec(first["value"]) == Decimal("0.80")  # LLL closed at its open, 20


def test_running_week_picks_not_priced_until_first_open_is_stored(client, db, players, clock):
    """Tue Dec 15, 5:00 PM: week 2 started this morning, but Dec 15's bars come at 6 PM."""
    clock.now = et(12, 15, 17)
    seed(db, players, clock.now)
    for ticker in ("DDD", "EEE"):  # stored early in the seed; not yet in real life
        sec = repo.get_active_security(db, ticker)
        db.execute(delete(DailyPrice).where(DailyPrice.security_id == sec.id))
    body = get(client, "/api/v1/portfolios/shared")
    # Dec 15 isn't fully stored, so everything is valued at Dec 14's close; week 1's three
    # picks are valued, week 2's two picks wait for their first open.
    assert body["valued_as_of"] == "2026-12-14"
    assert [p["picked_ticker"] for p in body["positions"]] == ["AAA", "BBB", "CCC"]
    assert [(p["ticker"], p["bought_on"]) for p in body["not_yet_priced"]] == [
        ("DDD", "2026-12-15"),
        ("EEE", "2026-12-15"),
    ]
    assert dec(body["dollars_in"]) == Decimal(9)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (et(12, 18, 10), d(12, 21)),  # Fri after the open → Mon
        (et(12, 21, 9), d(12, 21)),  # Mon before the open → that day
        (et(12, 24, 14), d(12, 28)),  # Christmas Eve, after its early close → Mon Dec 28
        (et(12, 26, 12), d(12, 28)),  # Saturday
        (et(12, 31, 17), d(1, 4)),  # New Year's Eve → Mon Jan 4 (Jan 1 holiday)
    ],
)
def test_next_open_day(now, expected):
    assert next_open_day(now) == expected


def test_pick_whose_stock_stopped_before_its_week_is_not_held(client, db, players, clock):
    """Mon Dec 14, 8:00 PM: EEE (Jon's week-2 pick) stopped trading Dec 14, before week 2
    starts. It is never bought: no position, nothing to roll (it counts as a missed pick)."""
    clock.now = et(12, 14, 20)
    weeks = seed(db, players, clock.now)
    eee = repo.get_active_security(db, "EEE")
    repo.upsert_daily_price(
        db,
        security_id=eee.id,
        trade_date=d(12, 14),
        open=Decimal(10),
        close=Decimal(10),
        source="test",
    )
    admin.delist_ticker(db, None, "EEE", d(12, 14))
    jon = players["jon"]
    body = get(client, f"/api/v1/portfolios/{jon.id}")
    assert [p["picked_ticker"] for p in body["positions"]] == ["BBB"]
    assert body["not_yet_priced"] == []
    resp = post_rollover(client, jon, weeks[1].id, "LLL")
    assert (resp.status_code, resp.json()["code"]) == (404, "position_not_found")
