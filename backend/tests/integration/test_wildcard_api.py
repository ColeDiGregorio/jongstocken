"""WC2 done-when (context/WILDCARD_PLAN.md): the seeded 5-week history from
test_standings_portfolios_api, with Wildcards, returns the expected season tables; and
making a Wildcard pick through the API, with Finnhub served from recorded responses.

Regular points by week (submitted picks, from that file) and the Wildcards (wager, return):

1. Dec 14: Cole 5, Jon 1, Aditya 3. Wildcard: Cole WCAA 3 +20%, Jon WCAB 5 −10%, Aditya
   WCAC 1 0% → Cole +3, Aditya 0, Jon −5.
2. Dec 21: Cole 5, Jon 5, Aditya missed 0. Wildcard: Cole WCBA 2 +5%; Aditya WCBB 4 isn't
   entered (he missed his regular pick) → one entrant: 0.
3. Dec 28: void. Cole's WCCA 5 isn't entered.
4. Jan 4: Cole 1, Jon 5, Aditya 3. Wildcard: Cole WCDA 4 −10%, Jon WCDB 2 +10% → Jon +2,
   Cole −4.
5. Jan 11: Cole 5, Jon 1, Aditya 3. Wildcard: Cole WCEA 3 (no price yet), Jon WCEB 1 +10%
   → still scoring: not in the table.

Season 2026 (weeks 1–3). Wildcard: Cole 3 (2 entries, 1 win, wagered 5), Aditya 0 (1, 0,
1), Jon −5 (1, 0, 5). Regular: Cole 10 (2 wins), Jon 6 (1), Aditya 3 (0); 2 weeks each.
Season 2027 (weeks 4–5). Wildcard: Jon 2 (1, 1, 2), Aditya 0 (0, 0, 0), Cole −4 (1, 0, 4);
week 5 pending. Regular: 6 each, all ranked 1st (Cole and Jon 1 win each).
"""

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.api.deps import get_now
from app.api.research import get_research
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import Week, WildcardPick, WildcardRule
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain import wildcard as wc
from app.domain.calendar import EASTERN, week_for_anchor
from app.main import app
from app.providers.finnhub import API_URL, FinnhubClient, WindowLimiter
from app.services import research as research_svc
from app.services import wildcard
from tests.integration.test_standings_portfolios_api import NOW, d, path, seed

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "finnhub"

WILD_PATHS = {
    "WCAA": path(d(12, 8), "10", {d(12, 14): "12"}),
    "WCAB": path(d(12, 8), "10", {d(12, 14): "9"}),
    "WCAC": path(d(12, 8), "10", {}),
    "WCBA": path(d(12, 15), "20", {d(12, 21): "21"}),
    "WCBB": path(d(12, 15), "20", {d(12, 21): "22"}),
    "WCCA": path(d(12, 22), "5", {}),
    "WCDA": path(d(12, 29), "30", {d(1, 4): "27"}),
    "WCDB": path(d(12, 29), "30", {d(1, 4): "33"}),
    "WCEA": [],  # no price yet
    "WCEB": path(d(1, 5), "10", {d(1, 11): "11"}),
}
# week index → [(player, ticker, wager)]
WILD_PICKS = {
    0: [("cole", "WCAA", 3), ("jon", "WCAB", 5), ("aditya", "WCAC", 1)],
    1: [("cole", "WCBA", 2), ("aditya", "WCBB", 4)],
    2: [("cole", "WCCA", 5)],
    3: [("cole", "WCDA", 4), ("jon", "WCDB", 2)],
    4: [("cole", "WCEA", 3), ("jon", "WCEB", 1)],
}


class Clock:
    def __init__(self, now):
        self.now = now


@pytest.fixture
def clock():
    return Clock(NOW)


@pytest.fixture
def api():
    with respx.mock(assert_all_called=False) as router:
        yield router


def recorded(name: str) -> httpx.Response:
    body = json.loads((FIXTURES / name).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


@pytest.fixture
def profiles(api):
    """Finnhub's profile2 from recorded responses, by symbol; anything else unknown."""

    def answer(request):
        symbol = request.url.params["symbol"].lower().replace(".", "_")
        name = f"profile_{symbol}.json"
        return recorded(name if (FIXTURES / name).exists() else "profile_unknown.json")

    return api.get(f"{API_URL}/stock/profile2").mock(side_effect=answer)


@pytest.fixture
def research(clock):
    return research_svc.Research(
        client=FinnhubClient("test-key", WindowLimiter()),
        cache=research_svc.TtlCache(clock=lambda: clock.now),
    )


@pytest.fixture
def client(db, clock, research):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    app.dependency_overrides[get_research] = lambda: research
    yield TestClient(app, headers=as_player("jon"))
    app.dependency_overrides.clear()


def as_player(name: str) -> dict:
    return {"Cf-Access-Authenticated-User-Email": f"{name}@example.com"}


def get(client, url, status=200, **kw):
    resp = client.get(url, **kw)
    assert resp.status_code == status, resp.json()
    return resp.json()


def put(client, url, body, status=200, who="jon"):
    resp = client.put(url, json=body, headers=as_player(who))
    assert resp.status_code == status, resp.json()
    return resp.json()


# --- the 5-week season ("Done when") --------------------------------------------------------


def with_wildcards(db, now):
    seed_participants(db, Settings(_env_file=None))
    players = {p.name: p for p in repo.list_participants(db)}
    weeks = seed(db, players, now)
    stocks = {
        t: repo.add_security(db, ticker=t, exchange="NYSE", asset_type="Stock") for t in WILD_PATHS
    }
    for ticker, bars in WILD_PATHS.items():
        for b in bars:
            repo.upsert_daily_price(
                db,
                security_id=stocks[ticker].id,
                trade_date=b.trade_date,
                open=b.open,
                close=b.close,
                split_factor=b.split_factor,
                source="test",
            )
    for i, rows in WILD_PICKS.items():
        week = weeks[i]
        repo.save_wildcard_rule(
            db, week_id=week.id, kind="ticker_length", params={"length": 4},
            label="Four-letter tickers", at=week.lock_at,
        )  # fmt: skip
        for name, ticker, wager in rows:
            repo.save_wildcard_pick(
                db,
                week_id=week.id,
                participant_id=players[name].id,
                security_id=stocks[ticker].id,
                wager=wager,
                check=None,
                at=week.lock_at,
            )
    wildcard.score_due_weeks(db, None, now)
    db.flush()
    return weeks


@pytest.fixture
def history(db):
    return with_wildcards(db, NOW)


def table(rows, *keys):
    return [(r["participant"]["name"], *(r[k] for k in keys)) for r in rows]


def test_season_2026(client, history):
    body = get(client, "/api/v1/wildcard/season/2026")
    assert (body["year"], body["seasons"], body["pending"]) == (2026, [2026, 2027], [])
    assert table(body["wildcard"], "rank", "points", "entries", "wins", "wagered") == [
        ("cole", 1, 3, 2, 1, 5),
        ("aditya", 2, 0, 1, 0, 1),
        ("jon", 3, -5, 1, 0, 5),
    ]
    assert table(body["regular"], "rank", "points", "wins", "weeks") == [
        ("cole", 1, 10, 2, 2),
        ("jon", 2, 6, 1, 2),
        ("aditya", 3, 3, 0, 2),
    ]
    weeks = body["weeks"]
    assert [w["week"]["id"] for w in weeks] == [history[i].id for i in (0, 1, 2)]
    assert [(w["rule"], w["wildcard_status"]) for w in weeks] == [
        ("Four-letter tickers", "scored")
    ] * 3
    week2 = {p["participant"]["name"]: p for p in weeks[1]["players"]}
    assert [
        (n, p["regular_points"], p["wildcard_points"], p["wager"], p["entered"])
        for n, p in week2.items()
    ] == [
        ("cole", 5, 0, 2, True),
        ("jon", 5, 0, None, False),
        ("aditya", 0, 0, 4, False),
    ]
    void = weeks[2]["players"]
    assert [(p["regular_points"], p["wildcard_points"]) for p in void] == [(None, 0)] * 3


def test_season_2027_leaves_out_a_week_still_scoring(client, history):
    body = get(client, "/api/v1/wildcard/season/2027")
    assert table(body["wildcard"], "rank", "points", "entries", "wins", "wagered") == [
        ("jon", 1, 2, 1, 1, 2),
        ("aditya", 2, 0, 0, 0, 0),
        ("cole", 3, -4, 1, 0, 4),
    ]
    assert table(body["regular"], "rank", "points", "wins", "weeks") == [
        ("cole", 1, 6, 1, 2),
        ("jon", 1, 6, 1, 2),
        ("aditya", 1, 6, 0, 2),
    ]
    assert [w["id"] for w in body["pending"]] == [history[4].id]
    assert [w["wildcard_status"] for w in body["weeks"]] == ["scored", "scoring"]
    assert all(p["wildcard_points"] is None for p in body["weeks"][1]["players"])


def test_season_without_weeks_and_a_bad_year(client, history):
    body = get(client, "/api/v1/wildcard/season/2025")
    assert (body["weeks"], body["seasons"]) == ([], [2025, 2026, 2027])
    assert all(r["points"] == 0 and r["rank"] == 1 for r in body["wildcard"] + body["regular"])
    assert get(client, "/api/v1/wildcard/season/1999", 422)["code"] == "invalid_season"


def test_a_finished_week_shows_its_wildcard(client, history):
    body = get(client, f"/api/v1/weeks/{history[0].id}")["wildcard"]
    assert body["status"] == "scored"
    assert (body["rule"]["kind"], body["rule"]["label"], body["rule"]["params"]) == (
        "ticker_length",
        "Four-letter tickers",
        {"length": 4},
    )
    assert [
        (p["participant"]["name"], p["ticker"], p["wager"], p["entered"], p["place"], p["points"])
        for p in body["picks"]
    ] == [
        ("cole", "WCAA", 3, True, 1, 3),
        ("jon", "WCAB", 5, True, 3, -5),
        ("aditya", "WCAC", 1, True, 2, 0),
    ]
    assert Decimal(body["picks"][0]["return_pct"]) == Decimal("0.2")
    week2 = get(client, f"/api/v1/weeks/{history[1].id}")["wildcard"]["picks"]
    assert [(p["entered"], p["why_not"], p["points"]) for p in week2] == [
        (True, None, 0),
        (False, "missed_regular_pick", 0),
    ]
    week5 = get(client, f"/api/v1/weeks/{history[4].id}")["wildcard"]
    assert week5["status"] == "scoring"
    assert all(p["points"] is None for p in week5["picks"])


def test_standings_identical_with_and_without_wildcards(client, db):
    with_wildcards(db, NOW)
    with_ = [
        get(client, url)
        for url in ("/api/v1/standings/overall", "/api/v1/standings/monthly/2027-01")
    ]
    weekly = get(client, "/api/v1/weeks")
    db.execute(delete(WildcardPick))
    db.execute(delete(WildcardRule))
    db.flush()
    without = [
        get(client, url)
        for url in ("/api/v1/standings/overall", "/api/v1/standings/monthly/2027-01")
    ]
    assert with_ == without
    assert weekly == get(client, "/api/v1/weeks")


# --- making a Wildcard pick -----------------------------------------------------------------

LOCK = datetime(2026, 12, 7, 16, tzinfo=EASTERN)
BEFORE = datetime(2026, 12, 4, 12, tzinfo=EASTERN)


@pytest.fixture
def week(db, clock):
    """Week 1 (Dec 8–14) taking picks on Fri Dec 4; Jon and Cole made regular picks."""
    clock.now = BEFORE
    seed_participants(db, Settings(_env_file=None))
    players = {p.name: p for p in repo.list_participants(db)}
    for t in ("AAPL", "MSFT", "AMZN", "NVDA", "DOW", "PLD", "NOPE", "BRK-B"):
        repo.add_security(db, ticker=t, exchange="NASDAQ", asset_type="Stock")
    span = week_for_anchor(date(2026, 12, 8))
    w = repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status="open",
    )
    for name, ticker in (("jon", "MSFT"), ("cole", "NVDA")):
        repo.save_pick(
            db,
            week_id=w.id,
            participant_id=players[name].id,
            security_id=repo.get_active_security(db, ticker).id,
            at=BEFORE,
        )
    db.flush()
    w.players = players
    return w


def set_rule(db, week: Week, rule: wc.Rule):
    repo.save_wildcard_rule(
        db, week_id=week.id, kind=rule.kind, params=dict(rule.params), label=rule.label, at=BEFORE
    )
    db.flush()


def url(week, who="jon"):
    return f"/api/v1/weeks/{week.id}/wildcard/{week.players[who].id}"


def test_a_ticker_rule_pick_needs_no_finnhub(client, db, week, profiles):
    set_rule(db, week, wc.ticker_length_rule(4))
    body = put(client, url(week), {"ticker": "amzn", "wager": 3})
    assert (body["ticker"], body["wager"], body["seen"], body["entered"]) == ("AMZN", 3, None, None)
    assert profiles.call_count == 0
    # Same stock, new wager; then a new stock. Both logged.
    put(client, url(week), {"ticker": "AMZN", "wager": 5})
    put(client, url(week), {"ticker": "AAPL", "wager": 5})
    pick = repo.get_wildcard_pick(db, week.id, week.players["jon"].id)
    assert [(h.old_wager, h.new_wager) for h in repo.list_wildcard_pick_history(db, pick.id)] == [
        (None, 3),
        (3, 5),
        (5, 5),
    ]
    current = get(client, "/api/v1/weeks/current")["wildcard"]
    assert current["status"] == "open"
    assert [(p["participant"]["name"], p["ticker"], p["wager"]) for p in current["picks"]] == [
        ("jon", "AAPL", 5)
    ]


def test_refusals(client, db, week):
    put(client, url(week), {"ticker": "AMZN", "wager": 1}, 409)  # no rule yet
    assert put(client, url(week), {"ticker": "AMZN", "wager": 1}, 409)["code"] == (
        "wildcard_not_drawn"
    )
    set_rule(db, week, wc.ticker_starts_rule("A"))
    cases = [
        (url(week, "aditya"), {"ticker": "AMZN", "wager": 1}, "jon", 403, "not_your_pick"),
        (
            url(week, "aditya"),
            {"ticker": "AMZN", "wager": 1},
            "aditya",
            409,
            "regular_pick_required",
        ),
        (url(week), {"ticker": "AMZN", "wager": 6}, "jon", 422, "invalid_wager"),
        (url(week), {"ticker": "AMZN", "wager": -1}, "jon", 422, "invalid_wager"),
        (url(week), {"ticker": "SPY", "wager": 1}, "jon", 422, "ticker_not_allowed"),
        (url(week), {"ticker": "!!", "wager": 1}, "jon", 422, "invalid_ticker"),
        (url(week), {"ticker": "MSFT", "wager": 1}, "jon", 422, "wildcard_rule_not_met"),
    ]
    for u, body, who, status, code in cases:
        assert put(client, u, body, status, who)["code"] == code, (body, who)
    msg = put(client, url(week), {"ticker": "MSFT", "wager": 1}, 422)["message"]
    assert msg == "MSFT doesn't start with A."


def test_a_wildcard_stock_is_one_players_but_can_be_anyones_regular_pick(client, db, week):
    set_rule(db, week, wc.ticker_length_rule(4))
    put(client, url(week, "cole"), {"ticker": "NVDA", "wager": 2}, who="cole")  # his regular too
    put(client, url(week), {"ticker": "NVDA", "wager": 2}, 409)
    assert put(client, url(week), {"ticker": "NVDA", "wager": 2}, 409)["message"] == (
        "NVDA is already Cole's Wildcard this week. Pick another stock."
    )
    put(client, url(week), {"ticker": "MSFT", "wager": 2})  # Jon's own regular pick


def test_locked_after_the_lock(client, db, week, clock):
    set_rule(db, week, wc.ticker_length_rule(4))
    clock.now = LOCK
    assert put(client, url(week), {"ticker": "AMZN", "wager": 1}, 409)["code"] == "pick_locked"


def test_sector_rule_checks_finnhub_and_saves_what_it_saw(client, db, week, profiles):
    set_rule(db, week, wc.sector_rule("technology"))
    body = put(client, url(week), {"ticker": "AAPL", "wager": 4})
    seen = body["seen"]
    assert seen["industry"] == "Technology"
    assert seen["market_cap"] == "5040487377373"  # Finnhub millions, to whole dollars
    assert seen["as_of"].startswith("2026-12-04T12:00")
    assert profiles.call_count == 1
    put(client, url(week), {"ticker": "AAPL", "wager": 1})  # wager only: no new check
    assert profiles.call_count == 1
    pick = repo.get_wildcard_pick(db, week.id, week.players["jon"].id)
    assert pick.check["industry"] == "Technology"
    msg = put(client, url(week), {"ticker": "AMZN", "wager": 1}, 422)["message"]
    assert msg == "Finnhub lists AMZN as Retail: not in technology stocks only."
    msg = put(client, url(week), {"ticker": "PLD", "wager": 1}, 422)["message"]
    assert msg == "Finnhub lists PLD as Real Estate: not in technology stocks only."


def test_market_cap_rule(client, db, week, profiles):
    set_rule(db, week, wc.market_cap_rule("over_200b"))
    put(client, url(week), {"ticker": "BRK.B", "wager": 2})
    assert (
        repo.get_wildcard_pick(db, week.id, week.players["jon"].id).check["industry"]
        == "Financial Services"
    )
    msg = put(client, url(week), {"ticker": "DOW", "wager": 2}, 422)["message"]
    assert msg == "DOW is worth $18.64 billion: not companies worth over $200 billion."


def test_no_profile_is_unverifiable(client, db, week, profiles):
    set_rule(db, week, wc.sector_rule("technology"))
    assert put(client, url(week), {"ticker": "NOPE", "wager": 1}, 422)["code"] == (
        "wildcard_unverifiable"
    )


def test_finnhub_down_or_not_set_up(client, db, week, api):
    set_rule(db, week, wc.sector_rule("technology"))
    api.get(f"{API_URL}/stock/profile2").mock(return_value=httpx.Response(500))
    body = put(client, url(week), {"ticker": "AAPL", "wager": 1}, 503)
    assert body["code"] == "wildcard_check_unavailable"
    app.dependency_overrides[get_research] = lambda: research_svc.Research(client=None)
    assert put(client, url(week), {"ticker": "AAPL", "wager": 1}, 503)["code"] == (
        "wildcard_check_unavailable"
    )
    # A ticker rule still works without Finnhub.
    set_rule(db, week, wc.ticker_length_rule(4))
    put(client, url(week), {"ticker": "AAPL", "wager": 1})


def test_check_for_the_picker(client, db, week, profiles):
    assert get(client, "/api/v1/wildcard/check?ticker=AAPL", 409)["code"] == "wildcard_not_drawn"
    set_rule(db, week, wc.sector_rule("technology"))
    put(client, url(week, "cole"), {"ticker": "AAPL", "wager": 2}, who="cole")
    body = get(client, "/api/v1/wildcard/check?ticker=aapl")
    assert (body["ticker"], body["fits"], body["reason"]) == ("AAPL", True, None)
    assert body["taken_by"]["name"] == "cole"
    assert body["rule"]["label"] == "Technology stocks only"
    assert body["week"]["id"] == week.id
    body = get(client, "/api/v1/wildcard/check?ticker=AMZN")
    assert (body["fits"], body["seen"]["industry"], body["taken_by"]) == (False, "Retail", None)
    assert get(client, "/api/v1/wildcard/check?ticker=SPY", 422)["code"] == "ticker_not_allowed"


def test_running_week_shows_returns_so_far(client, db, week, clock):
    set_rule(db, week, wc.ticker_length_rule(4))
    put(client, url(week), {"ticker": "AMZN", "wager": 3})
    week.status = "locked"
    amzn = repo.get_active_security(db, "AMZN")
    for day, o, c in ((date(2026, 12, 8), "50", "52"), (date(2026, 12, 9), "52", "55")):
        repo.upsert_daily_price(
            db, security_id=amzn.id, trade_date=day, open=Decimal(o), close=Decimal(c),
            split_factor=Decimal(1), source="test",
        )  # fmt: skip
    db.flush()
    clock.now = datetime(2026, 12, 9, 20, tzinfo=EASTERN)
    body = get(client, "/api/v1/weeks/running")["wildcard"]
    assert body["status"] == "running"
    [p] = body["picks"]
    assert (p["ticker"], p["source"], p["entered"], p["points"]) == ("AMZN", "close", None, None)
    assert [Decimal(p[k]) for k in ("start_price", "latest_price", "return_so_far")] == [
        Decimal(50),
        Decimal(55),
        Decimal("0.1"),
    ]
    assert get(client, f"/api/v1/weeks/{week.id}")["wildcard"]["status"] == "running"


def test_not_drawn_is_shown(client, week):
    body = get(client, "/api/v1/weeks/current")["wildcard"]
    assert body == {"status": "not_drawn", "rule": None, "picks": []}
