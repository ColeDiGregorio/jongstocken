"""K1 done-when (context/KALSHI_PLAN.md): bets uploaded on the local stack show up in
/kalshi/today and /kalshi/history, and every refusal in the plan holds.

Local dev sign-in (no Access): uploads and reads act as DEV_USER_EMAIL, Jon.

Tonight, Mon Dec 28, it is 6:00 PM in New York:
- LAL@BOS tips at 7:30 PM: a moneyline bet on BOS and two props.
- NYK@MIA tipped at 5:30 PM: too late for new bets.
"""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db.models import (
    KalshiMarket,
    KalshiPick,
    Pick,
    WeekResult,
    WheelPick,
    WildcardPick,
)
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain.calendar import EASTERN
from app.main import app


def et(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=EASTERN)


NOW = et(28, 18)
LAL_BOS = et(28, 19, 30)
NYK_MIA = et(28, 17, 30)


class Clock:
    now = NOW


@pytest.fixture
def clock():
    c = Clock()
    c.now = NOW
    return c


@pytest.fixture
def client(db, clock):
    seed_participants(db, Settings(_env_file=None))
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, env="dev", dev_user_email="jon@example.com"
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def bet(**overrides):
    b = {
        "game": "LAL@BOS",
        "starts_at": LAL_BOS.isoformat(),
        "strategy": "props",
        "bet": "Example Player (BOS) 20+ points",
        "player": "Example Player",
        "market": "KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20",
        "side": "no",
        "price": "0.5000",
        "chance": "0.5300",
        "contracts": 3,
        "cost": "1.5525",
        "picked_at": (NOW - timedelta(minutes=2)).isoformat(),
    }
    b.update(overrides)
    return b


MONEYLINE = dict(
    strategy="moneyline",
    bet="BOS to win",
    player=None,
    market="KXNBAGAME-26DEC28LALBOS-BOS",
    side="yes",
    price="0.6100",
    chance="0.6600",
    contracts=3,
    cost="1.8800",  # 3 × 0.61 = 1.83, fee 0.0500
)
REBOUNDS = dict(
    bet="Other Player (LAL) 8+ rebounds",
    player="Other Player",
    market="KXNBAREB-26DEC28LALBOS-LALOTHER8-8",
    side="yes",
    price="0.4500",
    chance="0.5600",
    contracts=4,
    cost="1.8693",  # 4 × 0.45 = 1.80, fee 0.0693
)


def upload(client, *bets):
    resp = client.post("/api/v1/kalshi/uploads", json={"picks": list(bets)})
    assert resp.status_code == 200, resp.text
    return resp.json()


def outcomes(body):
    return [(r["outcome"], r["code"]) for r in body["results"]]


def test_uploaded_bets_show_up_today(client, db):
    body = upload(client, bet(**MONEYLINE), bet(), bet(**REBOUNDS))
    assert body["saved"] == 3 and body["refused"] == 0

    today = client.get("/api/v1/kalshi/today").json()
    assert today["day"] == "2026-12-28"
    assert today["last_upload_at"] == NOW.isoformat()
    assert [b["market"] for b in today["bets"]] == [
        MONEYLINE["market"],
        bet()["market"],
        REBOUNDS["market"],
    ]
    first = today["bets"][0]
    assert first["participant"]["name"] == "jon"
    assert first["starts_at"] == LAL_BOS.isoformat()
    assert (first["price"], first["chance"], first["cost"]) == ("0.6100", "0.66000000", "1.8800")
    assert first["nba_player"] is None
    assert (first["status"], first["timing"]) == ("upcoming", "unchecked")
    assert first["payout"] is None and first["profit"] is None


def test_same_bet_again_changes_nothing(client, db):
    upload(client, bet())
    body = upload(client, bet())
    assert outcomes(body) == [("already_had", None)]
    assert db.scalar(select(func.count()).select_from(KalshiPick)) == 1


def test_retry_after_tipoff_is_still_already_had(client, clock):
    """The trader may retry after a slow connection; the saved bet just stands."""
    upload(client, bet())
    clock.now = LAL_BOS + timedelta(minutes=5)
    assert outcomes(upload(client, bet())) == [("already_had", None)]


def test_changed_bet_refused_and_first_stands(client, db):
    upload(client, bet())
    body = upload(client, bet(contracts=4, cost="2.0700"))
    assert outcomes(body) == [("refused", "pick_conflict")]
    assert db.scalar(select(KalshiPick.contracts)) == 3


def test_game_started_refused(client):
    late = bet(
        game="NYK@MIA",
        starts_at=NYK_MIA.isoformat(),
        market="KXNBAPTS-26DEC28NYKMIA-MIAX20-20",
        picked_at=(NYK_MIA - timedelta(minutes=10)).isoformat(),
    )
    assert outcomes(upload(client, late)) == [("refused", "game_started")]


def test_one_bad_bet_does_not_block_the_others(client):
    bad = bet(market="KXNBAPTS-26DEC28LALBOS-BOSX25-25", cost="9.0000")
    body = upload(client, bet(**MONEYLINE), bad, bet())
    assert outcomes(body) == [
        ("saved", None),
        ("refused", "impossible_value"),
        ("saved", None),
    ]
    assert (body["saved"], body["refused"]) == (2, 1)


@pytest.mark.parametrize(
    "change,code",
    [
        pytest.param(dict(price="0.9999", cost="2.9997"), None, id="99.99¢ is fine"),
        pytest.param(dict(cost="1.4000"), "impossible_value", id="cost below price"),
        pytest.param(dict(player=None), "impossible_value", id="props without a player"),
        pytest.param(dict(**MONEYLINE | {"player": "X"}), "impossible_value", id="ml with player"),
        pytest.param(
            dict(starts_at=(NOW + timedelta(days=4)).isoformat()),
            "starts_too_far",
            id="tipoff days away",
        ),
        pytest.param(
            dict(picked_at=(NOW + timedelta(minutes=30)).isoformat()),
            "picked_in_future",
            id="picked in the future",
        ),
    ],
)
def test_single_bet_checks(client, change, code):
    (result,) = upload(client, bet(**change))["results"]
    assert result["code"] == code
    assert result["outcome"] == ("saved" if code is None else "refused")


def test_bets_on_one_game_must_agree_on_its_tipoff(client):
    upload(client, bet())
    other_time = bet(**REBOUNDS | {"starts_at": (LAL_BOS + timedelta(hours=1)).isoformat()})
    other_name = bet(**REBOUNDS | {"game": "LAC@BOS", "market": "KXNBAAST-26DEC28LALBOS-X5-5"})
    assert outcomes(upload(client, other_time, other_name)) == [
        ("refused", "game_mismatch"),
        ("refused", "game_mismatch"),
    ]


def test_mismatch_inside_one_request(client):
    """The first bet on a game sets its tipoff for the rest of the request."""
    other_time = bet(**REBOUNDS | {"starts_at": (LAL_BOS + timedelta(minutes=30)).isoformat()})
    assert outcomes(upload(client, bet(), other_time)) == [
        ("saved", None),
        ("refused", "game_mismatch"),
    ]


def test_empty_upload_is_a_connection_test(client, db):
    assert upload(client) == {"saved": 0, "already_had": 0, "refused": 0, "results": []}
    assert client.get("/api/v1/kalshi/today").json()["last_upload_at"] is None


def test_floats_refused_and_nothing_saved(client, db):
    resp = client.post("/api/v1/kalshi/uploads", json={"picks": [bet(price=0.5)]})
    assert resp.status_code == 422
    assert db.scalar(select(func.count()).select_from(KalshiPick)) == 0


def test_history_by_day_and_settled_view(client, clock, db):
    """Last night's bets move to history; a settled market shows won, lost or void."""
    upload(client, bet(**MONEYLINE), bet(), bet(**REBOUNDS))
    db.add_all(
        [
            KalshiMarket(
                market=MONEYLINE["market"],
                result="yes",
                settled_value=Decimal(1),
                settled_at=et(28, 22),
            ),
            KalshiMarket(
                market=bet()["market"],
                result="yes",
                settled_value=Decimal(1),
                settled_at=et(28, 22),
            ),
            KalshiMarket(
                market=REBOUNDS["market"],
                result="other",
                settled_value=Decimal("0.5"),
                settled_at=et(28, 22),
            ),
        ]
    )
    db.flush()
    clock.now = et(29, 12)

    today = client.get("/api/v1/kalshi/today").json()
    assert today["day"] == "2026-12-29" and today["bets"] == []

    hist = client.get("/api/v1/kalshi/history", params={"days": 7}).json()
    assert hist["next_before"] == "2026-12-22"
    (day,) = hist["days"]
    assert day["day"] == "2026-12-28"
    got = {b["market"]: (b["status"], b["payout"], b["profit"]) for b in day["bets"]}
    assert got == {
        MONEYLINE["market"]: ("won", "3.0000", "1.1200"),  # 3 × $1 − 1.88
        bet()["market"]: ("lost", "0.0000", "-1.5525"),  # a NO bet on a YES result
        REBOUNDS["market"]: ("void", "2.0000", "0.1307"),  # 4 × 0.5 − 1.8693
    }


def test_unsettled_bets_from_earlier_days_stay_on_today(client, clock):
    upload(client, bet())
    clock.now = et(29, 12)
    (b,) = client.get("/api/v1/kalshi/today").json()["bets"]
    assert b["status"] == "awaiting_result"


def test_game_tables_untouched(client, db):
    """The game never reads Kalshi data, and uploads never write the game's tables."""
    upload(client, bet(**MONEYLINE), bet())
    for model in (Pick, WeekResult, WheelPick, WildcardPick):
        assert db.scalar(select(func.count()).select_from(model)) == 0
