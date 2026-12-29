"""Kalshi's client (context/KALSHI_PLAN.md K2): market results and game starts from
milestones, against Kalshi's responses (tests/fixtures/kalshi). No network."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx

from app.providers.kalshi import (
    API_URL,
    KalshiClient,
    KalshiRequestError,
    KalshiUnavailableError,
    game_start,
    settlement,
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


@pytest.mark.parametrize("status", [400, 500, 502, 503])
def test_one_failed_request_is_a_request_error(api, status):
    """Cole, 2026-12-28: one bad market must not stop the rest, so an error status is about
    that request, not Kalshi as a whole."""
    api.get(f"{API_URL}/markets/{ML}").mock(return_value=httpx.Response(status))
    with pytest.raises(KalshiRequestError):
        KalshiClient().market(ML)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>busy</html>"),
        httpx.Response(200, json=[1, 2]),
        httpx.Response(200, json={"market": None}),
        httpx.Response(200, json={"market": "x"}),
    ],
)
def test_unexpected_body_is_a_request_error(api, response):
    api.get(f"{API_URL}/markets/{ML}").mock(return_value=response)
    with pytest.raises(KalshiRequestError):
        KalshiClient().market(ML)


def test_429_means_kalshi_is_down(api):
    api.get(f"{API_URL}/markets/{ML}").mock(return_value=httpx.Response(429))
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


# --- game starts from milestones --------------------------------------------------------------

LALBOS = "KXNBAGAME-26DEC28LALBOS"
DEC28 = date(2026, 12, 28)


def milestones(name: str) -> list:
    return json.loads((FIXTURES / "kalshi" / name).read_text())["json"]["milestones"]


def test_game_start_from_the_milestone(api):
    route = api.get(f"{API_URL}/milestones").mock(
        return_value=recorded("kalshi/milestone_lalbos.json")
    )
    g = KalshiClient().game_start(LALBOS, DEC28)
    assert g is not None and not g.postponed
    assert g.starts_at == datetime(2026, 12, 29, 0, 30, tzinfo=UTC)  # 7:30 PM ET on Dec 28
    assert route.calls[0].request.url.params["related_event_ticker"] == LALBOS


def test_no_milestone_is_none(api):
    api.get(f"{API_URL}/milestones").mock(
        return_value=recorded("kalshi/real_milestones_none_KXNBAGAME-26DEC28LALBOS.json")
    )
    assert KalshiClient().game_start(LALBOS, DEC28) is None


def test_start_not_on_the_ticker_s_eastern_date_is_none():
    """Moved to another day: the ticker keeps its original date, so it doesn't match."""
    moved = milestones("milestone_lalbos.json")[0] | {"start_date": "2026-12-30T00:30:00Z"}
    assert game_start([moved], LALBOS, DEC28) is None


def test_two_matching_games_is_none():
    m = milestones("milestone_lalbos.json")[0]
    assert game_start([m, m | {"id": "other"}], LALBOS, DEC28) is None


def test_only_basketball_games_tied_to_the_event_count():
    m = milestones("milestone_lalbos.json")[0]
    other_type = m | {"type": "basketball_quarter"}
    other_game = m | {
        "primary_event_tickers": ["KXNBAGAME-26DEC28DENPHX"],
        "related_event_tickers": ["KXNBAGAME-26DEC28DENPHX"],
        "details": m["details"] | {"main_game_event_ticker": "KXNBAGAME-26DEC28DENPHX"},
    }
    assert game_start([other_type, other_game], LALBOS, DEC28) is None
    assert game_start([other_type, other_game, m], LALBOS, DEC28) is not None


def test_postponed_status():
    g = game_start(milestones("milestone_nykmia_postponed.json"), "KXNBAGAME-26DEC28NYKMIA", DEC28)
    assert g is not None and g.postponed


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "x",
        {"type": "basketball_game"},
        {"type": "basketball_game", "related_event_tickers": None, "details": None},
        {"type": "basketball_game", "related_event_tickers": [LALBOS], "start_date": 5},
        {"type": "basketball_game", "related_event_tickers": [LALBOS], "start_date": "soon"},
        {"type": "basketball_game", "related_event_tickers": [LALBOS], "details": "closed"},
    ],
)
def test_odd_milestones_never_crash(bad):
    assert game_start([bad], LALBOS, DEC28) is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"milestones": None}),
        httpx.Response(200, json={"milestones": {"a": 1}}),
        httpx.Response(200, text="not json"),
        httpx.Response(500),
    ],
)
def test_unexpected_milestones_response_is_a_request_error(api, response):
    """Cole, 2026-12-28: an unexpected shape must not crash the job."""
    api.get(f"{API_URL}/milestones").mock(return_value=response)
    with pytest.raises(KalshiRequestError):
        KalshiClient().game_start(LALBOS, DEC28)


def test_not_a_game_event_asks_nothing(api):
    route = api.get(f"{API_URL}/milestones")
    assert KalshiClient().game_start("KXBTCD-26DEC28", DEC28) is None
    assert not route.called


# --- real responses from Kalshi (Jon saved them 2026-12-28) -------------------------------------

REAL_MIN = "KXNBAGAME-26DEC27MINGSW-MIN"
REAL_UTA = "KXNBAGAME-26NOV18UTALAL-UTA"
MINGSW = "KXNBAGAME-26DEC27MINGSW"


def test_real_finalized_market_settled_no(api):
    api.get(f"{API_URL}/markets/{REAL_MIN}").mock(
        return_value=recorded(f"kalshi/real_market_{REAL_MIN}.json")
    )
    s = settlement(KalshiClient().market(REAL_MIN))
    assert s is not None and (s.result, s.value) == ("no", Decimal("0.0000"))
    assert s.settled_at == datetime(2026, 12, 28, 4, 2, 1, 902170, tzinfo=UTC)


def test_real_archived_market_settled_yes(api):
    api.get(f"{API_URL}/markets/{REAL_UTA}").mock(return_value=recorded("kalshi/not_found.json"))
    api.get(f"{API_URL}/historical/markets/{REAL_UTA}").mock(
        return_value=recorded(f"kalshi/real_historical_market_{REAL_UTA}.json")
    )
    s = settlement(KalshiClient().market(REAL_UTA))
    assert s is not None and (s.result, s.value) == ("yes", Decimal("1.0000"))


def test_real_milestone_gives_the_game_start(api):
    api.get(f"{API_URL}/milestones").mock(
        return_value=recorded(f"kalshi/real_milestones_{MINGSW}.json")
    )
    g = KalshiClient().game_start(MINGSW, date(2026, 12, 27))
    # 01:30 UTC on Dec 28 is 8:30 PM on Dec 27 in New York, the ticker's date.
    assert g is not None and not g.postponed
    assert g.starts_at == datetime(2026, 12, 28, 1, 30, tzinfo=UTC)


def test_real_milestone_on_the_wrong_day_is_none():
    ms = json.loads((FIXTURES / "kalshi" / f"real_milestones_{MINGSW}.json").read_text())
    assert game_start(ms["json"]["milestones"], MINGSW, date(2026, 12, 28)) is None
