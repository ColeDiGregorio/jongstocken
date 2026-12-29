"""K2 done-when (context/KALSHI_PLAN.md): a frozen-time night goes upload → tipoff → settled
→ record with hand-checked numbers, and the game's jobs run the same with Kalshi down. Plus
the on-time check against the game's start on Kalshi (its milestone) and the one-time
import (KX-D14).

Kalshi is served from tests/fixtures/kalshi through respx; nothing reaches the network.

Mon Dec 28 (New York), as in the fixtures' milestones:
- LAL@BOS, scheduled 7:30 PM ET (00:30 UTC), final. Three bets uploaded at 6:00 PM:
  BOS to win, 3 YES at 61¢, cost $1.88 → Kalshi YES → +$1.12 (won)
  Example Player 20+ points, 3 NO at 50¢, cost $1.5525 → Kalshi YES → −$1.5525 (lost)
  Other Player 8+ rebounds, 4 YES at 45¢, cost $1.8693 → settled at 0.123456
     → 4 × 0.123456 − 1.8693 = −$1.375476 (settled partway)
  Moneyline: 1 bet, $1.88 in, +$1.12, return 1.12 / 1.88 = 0.5957
  Props: 2 bets, $3.4218 in, −$2.927976, return −0.8557
  Together: 3 bets, $5.3018 in, −$1.807976, return −0.3410
- NYK@MIA, 5:30 PM ET: postponed.
- DEN@PHX, 10:00 PM ET: not started at 10:30 PM.
"""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import cli
from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db.models import KalshiMarket, KalshiPick
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain.calendar import EASTERN
from app.jobs.runner import run_job
from app.main import app
from app.providers.fake import FakeProvider
from app.providers.kalshi import API_URL
from app.services.kalshi_settle import settle_kalshi

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def et(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=EASTERN)


NOW = et(28, 18)
LAL_BOS = et(28, 19, 30)
ML = "KXNBAGAME-26DEC28LALBOS-BOS"
PTS = "KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20"
REB = "KXNBAREB-26DEC28LALBOS-LALOTHER8-8"


def recorded(path: str) -> httpx.Response:
    body = json.loads((FIXTURES / path).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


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
        "market": PTS,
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
    market=ML,
    side="yes",
    price="0.6100",
    chance="0.6600",
    contracts=3,
    cost="1.8800",
)
REBOUNDS = dict(
    bet="Other Player (LAL) 8+ rebounds",
    player="Other Player",
    market=REB,
    side="yes",
    price="0.4500",
    chance="0.5600",
    contracts=4,
    cost="1.8693",
)


def upload(client, *bets):
    resp = client.post("/api/v1/kalshi/uploads", json={"picks": list(bets)})
    assert resp.status_code == 200, resp.text
    assert resp.json()["refused"] == 0, resp.json()
    return resp.json()


def upload_the_night(client):
    upload(client, bet(**MONEYLINE), bet(), bet(**REBOUNDS))


MILESTONES = {
    "KXNBAGAME-26DEC28LALBOS": "milestone_lalbos.json",
    "KXNBAGAME-26DEC28DENPHX": "milestone_denphx.json",
    "KXNBAGAME-26DEC28NYKMIA": "milestone_nykmia_postponed.json",
    "KXNBAGAME-26DEC20NYKMIA": "real_milestones_none_KXNBAGAME-26DEC28LALBOS.json",
}


def milestone_route(router, event):
    return router.get(f"{API_URL}/milestones", params__contains={"related_event_ticker": event})


@pytest.fixture
def kalshi():
    """Kalshi as recorded: ML and PTS settled YES, REB settled partway."""
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{API_URL}/markets/{ML}").mock(
            return_value=recorded("kalshi/market_finalized_yes.json")
        )
        router.get(f"{API_URL}/markets/{PTS}").mock(
            return_value=recorded("kalshi/market_finalized_props_yes.json")
        )
        router.get(f"{API_URL}/markets/{REB}").mock(
            return_value=recorded("kalshi/market_scalar.json")
        )
        for event, name in MILESTONES.items():
            router.get(
                f"{API_URL}/milestones", params__contains={"related_event_ticker": event}
            ).mock(return_value=recorded(f"kalshi/{name}"))
        yield router


def settle(db, now):
    return run_job("settle_kalshi", session=db, provider=FakeProvider(), now=now)


def line(body, name):
    x = body[name]
    return (x["bets"], x["won"], x["lost"], x["settled_partway"], x["money_in"], x["profit"])


# --- the night, end to end ---------------------------------------------------------------------


def test_upload_tipoff_settled_record(client, clock, db, kalshi):
    upload_the_night(client)
    before = client.get("/api/v1/kalshi/record").json()
    # Before tipoff nothing is settled, and the three aren't checked against the schedule yet.
    assert before["total"]["bets"] == 0 and before["left_out_unchecked"] == 3

    clock.now = et(28, 23)
    run = settle(db, clock.now)
    assert sorted(run.settled) == sorted([ML, PTS, REB]) and run.checked == 3

    body = client.get("/api/v1/kalshi/record").json()
    assert line(body, "moneyline") == (1, 1, 0, 0, "1.8800", "1.120000")
    assert line(body, "props") == (2, 0, 1, 1, "3.4218", "-2.927976")
    assert line(body, "total") == (3, 1, 1, 1, "5.3018", "-1.807976")
    assert [body[k]["return_on_cost"] for k in ("moneyline", "props", "total")] == [
        "0.5957",
        "-0.8557",
        "-0.3410",
    ]
    assert body["imported"]["bets"] == 0
    assert (body["left_out_late"], body["left_out_unchecked"]) == (0, 0)
    assert body["last_bet_received_at"] == NOW.isoformat()

    hist = client.get("/api/v1/kalshi/history", params={"before": "2026-12-29"}).json()
    got = {b["market"]: (b["status"], b["timing"]) for b in hist["days"][0]["bets"]}
    assert got == {
        ML: ("won", "on_time"),
        PTS: ("lost", "on_time"),
        REB: ("settled_partway", "on_time"),
    }

    # Rerun: nothing left to ask about, nothing changes.
    saved = {m.market: (m.result, m.settled_value) for m in db.scalars(select(KalshiMarket))}
    assert saved[REB] == ("other", Decimal("0.123456"))
    assert settle(db, et(29, 0)) is None
    assert {m.market: (m.result, m.settled_value) for m in db.scalars(select(KalshiMarket))} == (
        saved
    )


def test_not_finalized_yet_waits_then_saves(client, clock, db, kalshi):
    upload(client, bet(**MONEYLINE))
    kalshi.get(f"{API_URL}/markets/{ML}").mock(return_value=recorded("kalshi/market_active.json"))
    run = settle(db, et(28, 21))
    assert run.settled == [] and run.waiting == 1
    kalshi.get(f"{API_URL}/markets/{ML}").mock(
        return_value=recorded("kalshi/market_finalized_yes.json")
    )
    assert settle(db, et(28, 23)).settled == [ML]


def test_archived_market_read_from_historical(client, clock, db, kalshi):
    upload(client, bet(**MONEYLINE))
    kalshi.get(f"{API_URL}/markets/{ML}").mock(return_value=recorded("kalshi/not_found.json"))
    kalshi.get(f"{API_URL}/historical/markets/{ML}").mock(
        return_value=recorded("kalshi/market_finalized_yes.json")
    )
    assert settle(db, et(29, 12)).settled == [ML]


def test_nothing_asked_before_tipoff(client, db, kalshi):
    upload_the_night(client)
    assert settle(db, et(28, 19)) is None
    assert not kalshi.calls


# --- outages ------------------------------------------------------------------------------------


def test_kalshi_down_ends_the_run_without_an_error(client, db, kalshi):
    upload_the_night(client)
    kalshi.get(f"{API_URL}/markets/{ML}").mock(side_effect=httpx.ConnectTimeout("down"))
    run = settle(db, et(28, 23))  # doesn't raise: the job ends normally
    assert run.kalshi_down and run.settled == [] and run.unchecked == 3
    assert db.scalar(select(func.count()).select_from(KalshiMarket)) == 0
    # Only one request went out: a timeout means Kalshi is down, so the run stops.
    assert len(kalshi.calls) == 1


def test_429_ends_the_run_but_keeps_what_was_saved(client, db, kalshi):
    upload_the_night(client)
    kalshi.get(f"{API_URL}/markets/{REB}").mock(return_value=httpx.Response(429))
    run = settle(db, et(28, 23))
    assert run.kalshi_down and sorted(run.settled) == sorted([ML, PTS])
    assert db.scalar(select(func.count()).select_from(KalshiMarket)) == 2


@pytest.mark.parametrize("status", [400, 500])
def test_one_bad_market_is_skipped_and_the_rest_settle(client, db, kalshi, status):
    """Cole's item 5: a market that keeps answering 400 or 500 used to block the ones after
    it. ML comes first (it's the first bet), so the others are after it."""
    upload_the_night(client)
    kalshi.get(f"{API_URL}/markets/{ML}").mock(return_value=httpx.Response(status))
    run = settle(db, et(28, 23))
    assert not run.kalshi_down and run.skipped == 1
    assert sorted(run.settled) == sorted([PTS, REB]) and run.checked == 3
    # Next hour it's asked again, and saved once Kalshi answers.
    kalshi.get(f"{API_URL}/markets/{ML}").mock(
        return_value=recorded("kalshi/market_finalized_yes.json")
    )
    assert settle(db, et(29, 0)).settled == [ML]


def test_three_errors_in_a_row_end_only_that_part(client, db, kalshi):
    upload_the_night(client)
    for m in (ML, PTS, REB):
        kalshi.get(f"{API_URL}/markets/{m}").mock(return_value=httpx.Response(500))
    run = settle(db, et(28, 23))
    assert run.kalshi_down and run.skipped == 3 and run.settled == []
    assert run.checked == 3  # the on-time check still ran


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"milestones": None}),
        httpx.Response(200, json={"cursor": "", "milestones": [{"type": "basketball_game"}]}),
        httpx.Response(200, text="<html>oops</html>"),
        httpx.Response(500),
    ],
)
def test_unexpected_game_response_keeps_the_results(client, db, kalshi, response):
    """Cole's item 4: an odd schedule answer used to raise and roll back the run's results."""
    upload_the_night(client)
    milestone_route(kalshi, "KXNBAGAME-26DEC28LALBOS").mock(return_value=response)
    run = settle(db, et(28, 23))
    assert sorted(run.settled) == sorted([ML, PTS, REB])
    assert run.checked == 0 and run.unchecked == 3
    assert db.scalar(select(func.count()).select_from(KalshiMarket)) == 3


def test_game_jobs_run_the_same_with_kalshi_down(client, db, kalshi):
    """settle_kalshi is its own job; with Kalshi down it ends normally, and the game's jobs
    neither call it nor wait for it."""
    upload_the_night(client)
    kalshi.get(f"{API_URL}/markets/{ML}").mock(side_effect=httpx.ConnectError("down"))
    run = settle(db, et(28, 23))
    assert run.kalshi_down
    calls = len(kalshi.calls)
    for job in ("lock_week", "finalize_week", "score_wildcard"):
        run_job(job, session=db, provider=FakeProvider(), now=et(28, 23))
    assert len(kalshi.calls) == calls


# --- the on-time check --------------------------------------------------------------------------


def test_game_moved_earlier_makes_a_bet_late(client, clock, db, kalshi):
    """The trader said 7:45 PM; Kalshi's game says 7:30 PM. A bet received at 7:35 was
    after the real start, so it's late and left out (KX-D7)."""
    clock.now = et(28, 19, 35)
    upload(client, bet(starts_at=et(28, 19, 45).isoformat(), picked_at=clock.now.isoformat()))
    settle(db, et(28, 23))
    pick = db.scalar(select(KalshiPick))
    assert pick.nba_start == LAL_BOS
    body = client.get("/api/v1/kalshi/record").json()
    assert body["total"]["bets"] == 0 and body["left_out_late"] == 1


def test_postponed_game_stays_unchecked(client, clock, db, kalshi):
    clock.now = et(28, 17)
    nyk = "KXNBAGAME-26DEC28NYKMIA-MIA"
    upload(
        client,
        bet(
            **MONEYLINE
            | {
                "game": "NYK@MIA",
                "bet": "MIA to win",
                "market": nyk,
                "starts_at": et(28, 17, 30).isoformat(),
                "picked_at": et(28, 16, 58).isoformat(),
            }
        ),
    )
    kalshi.get(f"{API_URL}/markets/{nyk}").mock(return_value=recorded("kalshi/market_active.json"))
    run = settle(db, et(28, 23))
    assert run.checked == 0 and run.unchecked == 1
    assert db.scalar(select(KalshiPick.nba_start)) is None


def test_start_is_saved_an_hour_after_it(client, clock, db, kalshi):
    """DEN@PHX at 10:00 PM: unchecked at 10:30 PM, checked at 11:05, so a late change to
    the start is seen first."""
    clock.now = et(28, 21)
    den = "KXNBAGAME-26DEC28DENPHX-PHX"
    upload(
        client,
        bet(
            **MONEYLINE
            | {
                "game": "DEN@PHX",
                "bet": "PHX to win",
                "market": den,
                "starts_at": et(28, 22).isoformat(),
                "picked_at": et(28, 20, 58).isoformat(),
            }
        ),
    )
    kalshi.get(f"{API_URL}/markets/{den}").mock(return_value=recorded("kalshi/market_active.json"))
    assert settle(db, et(28, 22, 30)).unchecked == 1
    assert settle(db, et(28, 23, 5)).checked == 1
    assert db.scalar(select(KalshiPick.nba_start)) == et(28, 22)


def test_game_found_by_ticker_not_by_the_trader_s_game(client, db, kalshi):
    """A props bet's game is KXNBAGAME- plus its ticker's event part, one request per game."""
    upload_the_night(client)
    route = milestone_route(kalshi, "KXNBAGAME-26DEC28LALBOS").mock(
        return_value=recorded("kalshi/milestone_lalbos.json")
    )
    settle(db, et(28, 23))
    assert route.call_count == 1
    assert {p.nba_start for p in db.scalars(select(KalshiPick))} == {LAL_BOS}


def test_a_long_outage_loses_no_bets(client, clock, db, kalshi):
    """Cole's item 3: bets used to stay unchecked for good after 7 days without a start."""
    upload_the_night(client)
    milestone_route(kalshi, "KXNBAGAME-26DEC28LALBOS").mock(return_value=httpx.Response(503))
    for day in (29, 31):
        assert settle(db, et(day, 12)).checked == 0
    milestone_route(kalshi, "KXNBAGAME-26DEC28LALBOS").mock(
        return_value=recorded("kalshi/milestone_lalbos.json")
    )
    late = datetime(2027, 2, 15, 12, tzinfo=EASTERN)  # seven weeks later
    run = run_job("settle_kalshi", session=db, provider=FakeProvider(), now=late)
    assert run.checked == 3


# --- the import (KX-D14) ------------------------------------------------------------------------

DEC20 = et(20, 19, 30)
OLD_ML = "KXNBAGAME-26DEC20NYKMIA-MIA"


def old_bet(**overrides):
    b = bet(
        **MONEYLINE
        | {
            "game": "NYK@MIA",
            "bet": "MIA to win",
            "market": OLD_ML,
            "price": "0.5000",
            "chance": "0.6000",
            "contracts": 1,
            "cost": "0.5175",
            "starts_at": DEC20.isoformat(),
            "picked_at": (DEC20 - timedelta(minutes=35)).isoformat(),
        }
    )
    b.update(overrides)
    return b


OLD_PTS = dict(
    strategy="props",
    bet="Some Player (MIA) 20+ points",
    player="Some Player",
    market="KXNBAPTS-26DEC20NYKMIA-MIASOME20-20",
    side="yes",
    price="0.4000",
    chance="0.5500",
    contracts=2,
    cost="0.8336",
)


def write_file(tmp_path, *rows):
    path = tmp_path / "bets.json"
    path.write_text(json.dumps({"picks": list(rows)}))
    return str(path)


def import_(db, path, *extra, now=None):
    return cli.main(
        ["kalshi-import", path, "--player", "jon", *extra],
        session=db,
        provider=FakeProvider(),
        now=now or et(29, 12),
    )


def imported_count(db):
    return db.scalar(select(func.count()).where(KalshiPick.imported.is_(True)))


def test_import_refused_before_any_upload(client, db, tmp_path, capsys):
    assert import_(db, write_file(tmp_path, old_bet())) == 1
    assert "first night of uploads" in capsys.readouterr().err
    assert imported_count(db) == 0


def test_import_good_file_then_twice_adds_nothing(client, db, tmp_path, capsys, kalshi):
    upload_the_night(client)
    path = write_file(tmp_path, old_bet(), old_bet(**OLD_PTS))
    assert import_(db, path) == 0
    assert "added 2 bet(s) for jon" in capsys.readouterr().out
    assert imported_count(db) == 2
    assert import_(db, path) == 0
    assert "already saved, skipped: 2" in capsys.readouterr().out
    assert imported_count(db) == 2

    # Imported bets get results like the rest, and sit on their own line of the record.
    kalshi.get(f"{API_URL}/markets/{OLD_ML}").mock(return_value=recorded("kalshi/not_found.json"))
    kalshi.get(f"{API_URL}/historical/markets/{OLD_ML}").mock(
        return_value=recorded("kalshi/historical_market_finalized_no.json")
    )
    kalshi.get(f"{API_URL}/markets/{OLD_PTS['market']}").mock(
        return_value=recorded("kalshi/market_active.json")
    )
    settle(db, et(29, 12))
    body = client.get("/api/v1/kalshi/record").json()
    # MIA YES at 50¢, Kalshi NO: −$0.5175. The props bet is still pending.
    assert line(body, "imported") == (1, 0, 1, 0, "0.5175", "-0.517500")
    assert body["imported"]["pending"] == 1
    assert body["total"]["bets"] == 3  # tonight's three, imports not among them
    assert body["last_bet_received_at"] == NOW.isoformat()  # imports don't count
    t = client.get("/api/v1/kalshi/history", params={"before": "2026-12-21"}).json()
    assert {b["timing"] for b in t["days"][0]["bets"]} == {"imported"}


def test_old_imported_bets_still_get_results(client, db, tmp_path, kalshi):
    """Cole's item 2: run after Jan 18, the Dec 19 bets used to stay pending forever."""
    upload_the_night(client)
    feb = datetime(2027, 2, 1, 12, tzinfo=EASTERN)
    assert import_(db, write_file(tmp_path, old_bet()), now=feb) == 0
    kalshi.get(f"{API_URL}/markets/{OLD_ML}").mock(return_value=recorded("kalshi/not_found.json"))
    kalshi.get(f"{API_URL}/historical/markets/{OLD_ML}").mock(
        return_value=recorded("kalshi/historical_market_finalized_no.json")
    )
    run = run_job("settle_kalshi", session=db, provider=FakeProvider(), now=feb)
    assert OLD_ML in run.settled


@pytest.mark.parametrize("status", [400, 500])
def test_old_failing_markets_dont_hold_up_new_bets(client, db, tmp_path, kalshi, status):
    """Three old markets that never answer used to come first and end every run, so newer
    bets got no result and no on-time check (Cole, 2026-12-28)."""
    upload_the_night(client)
    third = OLD_PTS | {"market": "KXNBAPTS-26DEC20NYKMIA-MIASOME20-25"}
    rows = [old_bet(), old_bet(**OLD_PTS), old_bet(**third)]
    assert import_(db, write_file(tmp_path, *rows)) == 0
    for r in rows:
        kalshi.get(f"{API_URL}/markets/{r['market']}").mock(return_value=httpx.Response(status))
    run = settle(db, et(29, 13))
    assert run.skipped == 3 and sorted(run.settled) == sorted([ML, PTS, REB])
    assert run.checked == 3
    assert client.get("/api/v1/kalshi/record").json()["total"]["bets"] == 3


def test_import_file_not_utf8(client, db, tmp_path, capsys):
    upload_the_night(client)
    path = tmp_path / "latin1.json"
    path.write_bytes('{"picks": [{"bet": "Jos\xe9"}]}'.encode("latin-1"))
    assert import_(db, str(path)) == 1
    assert "isn't UTF-8" in capsys.readouterr().err


def test_import_check_saves_nothing(client, db, tmp_path, capsys):
    upload_the_night(client)
    assert import_(db, write_file(tmp_path, old_bet()), "--check") == 0
    out = capsys.readouterr().out
    assert "would add 1 bet(s)" in out and "nothing saved" in out
    assert imported_count(db) == 0


@pytest.mark.parametrize(
    "row,why",
    [
        pytest.param(
            dict(starts_at=et(18, 19, 30).isoformat(), picked_at=et(18, 19).isoformat()),
            "from 2026-12-19",
            id="before Dec 19",
        ),
        pytest.param(
            dict(starts_at=et(28, 18, 30).isoformat(), picked_at=et(28, 17).isoformat()),
            "before the first upload",
            id="after uploads began",
        ),
        pytest.param(
            dict(picked_at=(DEC20 - timedelta(days=4)).isoformat()),
            "within 3 days",
            id="picked days before",
        ),
        pytest.param(dict(picked_at=DEC20.isoformat()), "within 3 days", id="picked at tipoff"),
        pytest.param(dict(starts_at="0001-01-01T00:00:00+00:00"), "from 2026-12-19", id="year 1"),
        pytest.param(
            dict(starts_at="9999-12-31T23:59:59+00:00"), "from 2026-12-19", id="year 9999"
        ),
        pytest.param(dict(cost="0.1000"), "impossible_value", id="cost below price"),
        pytest.param(dict(chance="1.0000"), "impossible_value", id="chance of 1"),
        pytest.param(dict(contracts=0), "impossible_value", id="no contracts"),
        pytest.param(
            dict(market="KXNBAGAME-26DEC20LALBOS-BOS"), "unknown_market", id="another game"
        ),
        pytest.param(dict(market="KXBTCD-26DEC2017-T95000"), "unknown_market", id="not NBA"),
    ],
)
def test_import_one_bad_row_saves_nothing(client, db, tmp_path, capsys, row, why):
    upload_the_night(client)
    path = write_file(tmp_path, old_bet(**OLD_PTS), old_bet(**row))
    assert import_(db, path) == 1
    err = capsys.readouterr().err
    assert "nothing saved" in err and "row 2" in err and why in err
    assert imported_count(db) == 0


def test_import_game_not_started_refused(client, db, tmp_path, capsys):
    """A game after the import's `now` (here run from the past) hasn't been played."""
    upload_the_night(client)
    assert import_(db, write_file(tmp_path, old_bet()), now=et(20, 19)) == 1
    assert "hasn't started" in capsys.readouterr().err


def test_import_same_market_twice_in_the_file(client, db, tmp_path, capsys):
    upload_the_night(client)
    assert import_(db, write_file(tmp_path, old_bet(), old_bet())) == 1
    assert "twice" in capsys.readouterr().err


def test_import_conflict_with_a_saved_bet(client, db, tmp_path, capsys):
    upload_the_night(client)
    assert import_(db, write_file(tmp_path, old_bet())) == 0
    assert import_(db, write_file(tmp_path, old_bet(contracts=2, cost="1.0350"))) == 1
    assert "pick_conflict" in capsys.readouterr().err
    assert db.scalar(select(KalshiPick.contracts).where(KalshiPick.market == OLD_ML)) == 1


def test_import_tipoffs_on_one_game_must_agree(client, db, tmp_path, capsys):
    upload_the_night(client)
    far = old_bet(**OLD_PTS | {"starts_at": (DEC20 + timedelta(hours=1)).isoformat()})
    assert import_(db, write_file(tmp_path, old_bet(), far)) == 1
    assert "game_mismatch" in capsys.readouterr().err


def test_import_floats_and_bad_shape_refused(client, db, tmp_path, capsys):
    upload_the_night(client)
    assert import_(db, write_file(tmp_path, old_bet(price=0.5))) == 1
    assert "invalid_import_file" in capsys.readouterr().err
    path = tmp_path / "bad.json"
    path.write_text("not json")
    assert import_(db, str(path)) == 1
    assert import_(db, str(tmp_path / "missing.json")) == 1
    assert imported_count(db) == 0


def test_import_unknown_player(client, db, tmp_path, capsys):
    upload_the_night(client)
    code = cli.main(
        ["kalshi-import", write_file(tmp_path, old_bet()), "--player", "nobody"],
        session=db,
        provider=FakeProvider(),
        now=et(29, 12),
    )
    assert code == 1 and "unknown_player" in capsys.readouterr().err


def test_settle_function_takes_its_own_clients(client, db, kalshi):
    """The job's service is callable with injected clients, as tests and the CLI use it."""
    upload(client, bet(**MONEYLINE))
    from app.providers.kalshi import KalshiClient

    run = settle_kalshi(db, et(28, 23), kalshi=KalshiClient())
    assert run.settled == [ML] and run.checked == 1
    assert "1 market(s) settled" in str(run)


def test_a_real_game_end_to_end(client, clock, db):
    """MIN@GSW, Sat Dec 27, 8:30 PM ET, from Kalshi's real responses: MIN lost 104-105.
    3 YES on MIN at 50¢ (fee $0.0525), cost $1.5525 → −$1.5525, on time."""
    real = "KXNBAGAME-26DEC27MINGSW-MIN"
    clock.now = et(27, 19, 55)
    upload(
        client,
        bet(
            **MONEYLINE
            | {
                "game": "MIN@GSW",
                "bet": "MIN to win",
                "market": real,
                "price": "0.5000",
                "cost": "1.5525",
                "starts_at": et(27, 20, 30).isoformat(),
                "picked_at": et(27, 19, 53).isoformat(),
            }
        ),
    )
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{API_URL}/markets/{real}").mock(
            return_value=recorded(f"kalshi/real_market_{real}.json")
        )
        router.get(f"{API_URL}/milestones").mock(
            return_value=recorded("kalshi/real_milestones_KXNBAGAME-26DEC27MINGSW.json")
        )
        run = settle(db, et(28, 0))
    assert run.settled == [real] and run.checked == 1
    body = client.get("/api/v1/kalshi/record").json()
    assert line(body, "moneyline") == (1, 0, 1, 0, "1.5525", "-1.552500")
