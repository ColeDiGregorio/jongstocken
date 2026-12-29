"""Kalshi's market client and the NBA schedule client (context/KALSHI_PLAN.md K2), against
responses in their documented shape (tests/fixtures/kalshi, tests/fixtures/nba). No
network."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx

from app.providers.kalshi import (
    API_URL,
    KalshiClient,
    KalshiUnavailableError,
    settlement,
)
from app.providers.nba_schedule import (
    HEADERS,
    SCHEDULE_URL,
    NbaScheduleClient,
    ScheduleUnavailableError,
    parse_games,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
ML = "KXNBAGAME-26DEC28LALBOS-BOS"
OLD = "KXNBAGAME-26DEC20NYKMIA-MIA"


def recorded(path: str) -> httpx.Response:
    body = json.loads((FIXTURES / path).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


def market_json(name: str) -> dict:
    return json.loads((FIXTURES / "kalshi" / name).read_text())["json"]["market"]


@pytest.fixture
def api():
    with respx.mock(assert_all_called=False) as router:
        yield router


# --- settlement ------------------------------------------------------------------------------


def test_finalized_yes_is_read_as_decimal():
    s = settlement(market_json("market_finalized_yes.json"))
    assert s is not None
    assert (s.result, s.value) == ("yes", Decimal("1.0000"))
    assert s.settled_at == datetime(2026, 12, 29, 2, 58, 41, 512044, tzinfo=UTC)


def test_scalar_is_stored_as_other_with_six_decimals():
    s = settlement(market_json("market_scalar.json"))
    assert s is not None and (s.result, s.value) == ("other", Decimal("0.123456"))


@pytest.mark.parametrize(
    "name", ["market_active.json", "market_determined.json", "market_finalized_no_result.json"]
)
def test_not_finalized_or_no_result_waits(name):
    assert settlement(market_json(name)) is None


@pytest.mark.parametrize("value", [None, 1, "1.5", "-0.1", "0.1234567", "1e0", "NaN", "", "0.5 "])
def test_unusable_settlement_value_waits(value):
    m = market_json("market_finalized_yes.json") | {"settlement_value_dollars": value}
    assert settlement(m) is None


def test_missing_settlement_time_is_none():
    m = market_json("market_finalized_yes.json")
    del m["settlement_ts"]
    s = settlement(m)
    assert s is not None and s.settled_at is None


# --- the Kalshi client ------------------------------------------------------------------------


def test_live_market(api):
    api.get(f"{API_URL}/markets/{ML}").mock(
        return_value=recorded("kalshi/market_finalized_yes.json")
    )
    hist = api.get(f"{API_URL}/historical/markets/{ML}")
    assert KalshiClient().market(ML)["ticker"] == ML
    assert not hist.called


def test_archived_market_is_read_from_historical(api):
    api.get(f"{API_URL}/markets/{OLD}").mock(return_value=recorded("kalshi/not_found.json"))
    api.get(f"{API_URL}/historical/markets/{OLD}").mock(
        return_value=recorded("kalshi/historical_market_finalized_no.json")
    )
    s = settlement(KalshiClient().market(OLD))
    assert s is not None and (s.result, s.value) == ("no", Decimal("0.0000"))


def test_unknown_market_is_none(api):
    api.get(f"{API_URL}/markets/{ML}").mock(return_value=recorded("kalshi/not_found.json"))
    api.get(f"{API_URL}/historical/markets/{ML}").mock(
        return_value=recorded("kalshi/not_found.json")
    )
    assert KalshiClient().market(ML) is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(429),
        httpx.Response(200, text="<html>busy</html>"),
    ],
)
def test_kalshi_errors_are_unavailable(api, response):
    api.get(f"{API_URL}/markets/{ML}").mock(return_value=response)
    with pytest.raises(KalshiUnavailableError):
        KalshiClient().market(ML)


def test_timeout_is_unavailable(api):
    api.get(f"{API_URL}/markets/{ML}").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(KalshiUnavailableError):
        KalshiClient().market(ML)


def test_ten_second_timeout_by_default():
    assert KalshiClient()._client.timeout.read == 10.0


def test_per_run_cap(api):
    api.get(f"{API_URL}/markets/{ML}").mock(
        return_value=recorded("kalshi/market_finalized_yes.json")
    )
    client = KalshiClient(max_calls=2)
    client.market(ML)
    client.market(ML)
    with pytest.raises(KalshiUnavailableError, match="cap"):
        client.market(ML)


# --- the NBA schedule -------------------------------------------------------------------------


def schedule_games() -> list[dict]:
    data = json.loads((FIXTURES / "nba" / "schedule.json").read_text())["json"]
    return [g for d in data["leagueSchedule"]["gameDates"] for g in d["games"]]


def test_games_keyed_by_the_kalshi_event_code(api):
    route = api.get(SCHEDULE_URL).mock(return_value=recorded("nba/schedule.json"))
    games = NbaScheduleClient().games()
    assert route.calls[0].request.headers["Referer"] == HEADERS["Referer"]
    g = games["26DEC28LALBOS"]
    assert g.starts_at == datetime(2026, 12, 29, 0, 30, tzinfo=UTC)
    assert g.started and not g.postponed
    assert games["26DEC28NYKMIA"].postponed
    assert not games["26DEC29GSWSAS"].started
    assert set(games) == {
        "26DEC20NYKMIA",
        "26DEC28LALBOS",
        "26DEC28NYKMIA",
        "26DEC28DENPHX",
        "26DEC29GSWSAS",
    }


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(403, text="Access Denied"),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"leagueSchedule": {}}),
    ],
)
def test_schedule_errors_are_unavailable(api, response):
    api.get(SCHEDULE_URL).mock(return_value=response)
    with pytest.raises(ScheduleUnavailableError):
        NbaScheduleClient().games()


def test_schedule_timeout_is_unavailable(api):
    api.get(SCHEDULE_URL).mock(side_effect=httpx.ConnectTimeout("down"))
    with pytest.raises(ScheduleUnavailableError):
        NbaScheduleClient().games()


def test_unreadable_and_mismatched_games_skipped():
    base = schedule_games()[1]  # LAL@BOS
    bad = [
        base | {"gameCode": "garbage"},
        base | {"gameCode": "20261228/LALBO"},
        base | {"gameDateTimeUTC": "not a time"},
        base | {"gameDateTimeUTC": "2026-12-29T00:30:00"},  # no time zone
        base | {"homeTeam": {"teamTricode": "NYK"}},  # disagrees with the code
    ]
    assert parse_games(bad) == {}


def test_a_game_listed_twice_is_left_out():
    base = schedule_games()[1]
    again = base | {"gameDateTimeUTC": "2026-12-29T02:00:00Z"}
    assert "26DEC28LALBOS" not in parse_games([base, again])


def test_postponed_by_status_text_too():
    base = schedule_games()[1] | {"postponedStatus": "A", "gameStatusText": "Postponed"}
    assert parse_games([base])["26DEC28LALBOS"].postponed
