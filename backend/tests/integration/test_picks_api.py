"""Phase 5: pick submission through the API, on a real database.

Done when (context/PLAN.md): edit before the lock, refused after the lock, unknown email
refused, missing list.

The week anchored on Tue 2026-12-08 takes picks from Mon 2026-11-30 4:00 PM ET (the previous
lock) until Mon 2026-12-07 4:00 PM ET (its lock).
"""

from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import Week
from app.db.seed import seed_participants
from app.db.session import get_session
from app.domain.calendar import week_for_anchor
from app.main import app
from app.services import picks as picks_svc

ANCHOR = date(2026, 12, 8)
OPENS = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)  # Mon 4:00 PM ET
LOCK = datetime(2026, 12, 7, 21, 0, tzinfo=UTC)  # Mon 4:00 PM ET
MIDWEEK = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)  # Thu 10:00 AM ET, picks open

COLE = "cole@example.com"
JON = "jon@example.com"
ADITYA = "aditya@example.com"


class Clock:
    def __init__(self, now: datetime):
        self.now = now


def add_week(db, anchor: date = ANCHOR, status: str = "open") -> Week:
    span = week_for_anchor(anchor)
    return repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status=status,
    )


@pytest.fixture
def clock():
    return Clock(MIDWEEK)


@pytest.fixture
def settings():
    return Settings(_env_file=None, env="prod")


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


@pytest.fixture
def week(db, players):
    for ticker, exchange in [("AAPL", "NASDAQ"), ("MSFT", "NASDAQ"), ("BRK-B", "NYSE")]:
        repo.add_security(db, ticker=ticker, exchange=exchange, asset_type="Stock")
    return add_week(db)


@pytest.fixture
def client(db, clock, settings):
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_now] = lambda: clock.now
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def put_pick(client, week, player, ticker, email=None):
    return client.put(
        f"/api/v1/weeks/{week.id}/picks/{player.id}",
        json={"ticker": ticker},
        headers={"Cf-Access-Authenticated-User-Email": email or player.email},
    )


def get_week(client, week, email=COLE):
    resp = client.get(
        f"/api/v1/weeks/{week.id}", headers={"Cf-Access-Authenticated-User-Email": email}
    )
    assert resp.status_code == 200, resp.json()
    return resp.json()


def history(db, week, player):
    pick = repo.get_pick(db, week.id, player.id)
    return [(h.old_security_id, h.new_security_id) for h in repo.list_pick_history(db, pick.id)]


# --- edit before the lock -----------------------------------------------------------------


def test_submit_then_edit_before_lock(client, db, week, players, clock):
    cole = players["cole"]
    resp = put_pick(client, week, cole, "aapl")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["participant"] == {"id": cole.id, "name": "cole", "display_name": "Cole"}
    assert body["submitted_at"] == "2026-12-03T10:00:00-05:00"  # shown in ET

    clock.now = LOCK - timedelta(seconds=1)  # last second before the lock
    resp = put_pick(client, week, cole, "MSFT")
    assert resp.status_code == 200
    assert resp.json()["ticker"] == "MSFT"
    assert resp.json()["submitted_at"] == "2026-12-03T10:00:00-05:00"
    assert resp.json()["updated_at"] == "2026-12-07T15:59:59-05:00"

    assert [p["ticker"] for p in get_week(client, week)["picks"]] == ["MSFT"]
    aapl = repo.get_active_security(db, "AAPL").id
    msft = repo.get_active_security(db, "MSFT").id
    assert history(db, week, cole) == [(None, aapl), (aapl, msft)]


def test_picks_open_at_previous_lock(client, week, players, clock):
    clock.now = OPENS
    assert put_pick(client, week, players["cole"], "AAPL").status_code == 200


def test_resubmitting_same_stock_changes_nothing(client, db, week, players):
    cole = players["cole"]
    put_pick(client, week, cole, "AAPL")
    assert put_pick(client, week, cole, "AAPL").status_code == 200
    assert len(history(db, week, cole)) == 1


def test_class_shares_accept_dot_and_slash(client, week, players):
    cole = players["cole"]
    assert put_pick(client, week, cole, "brk.b").json()["ticker"] == "BRK-B"
    assert put_pick(client, week, cole, "BRK/B").json()["ticker"] == "BRK-B"


# --- refused after the lock ---------------------------------------------------------------


@pytest.mark.parametrize("now", [LOCK, LOCK + timedelta(minutes=1), LOCK + timedelta(days=3)])
def test_refused_after_lock(client, db, week, players, clock, now):
    cole = players["cole"]
    put_pick(client, week, cole, "AAPL")
    clock.now = now
    resp = put_pick(client, week, cole, "MSFT")
    assert resp.status_code == 409
    assert resp.json()["code"] == "pick_locked"
    assert "Mon Dec 7, 4:00 PM ET" in resp.json()["message"]
    assert (
        repo.get_pick(db, week.id, cole.id).security_id == repo.get_active_security(db, "AAPL").id
    )


def test_first_pick_refused_after_lock(client, db, week, players, clock):
    clock.now = LOCK
    assert put_pick(client, week, players["jon"], "AAPL").json()["code"] == "pick_locked"
    assert repo.get_pick(db, week.id, players["jon"].id) is None


def test_refused_once_lock_job_has_run(client, db, week, players):
    week.status = "locked"  # the lock job ran (phase 7); refused even if the clock disagrees
    db.flush()
    assert put_pick(client, week, players["cole"], "AAPL").json()["code"] == "pick_locked"


def test_next_week_not_open_until_this_week_locks(client, db, week, players, clock):
    following = add_week(db, ANCHOR + timedelta(days=7))
    resp = put_pick(client, following, players["cole"], "AAPL")
    assert resp.status_code == 409
    assert resp.json()["code"] == "week_not_open"
    assert "Mon Dec 7, 4:00 PM ET" in resp.json()["message"]

    clock.now = LOCK
    assert put_pick(client, following, players["cole"], "AAPL").status_code == 200


def test_real_clock_is_used_when_not_overridden(client, week, players):
    del app.dependency_overrides[get_now]
    with time_machine.travel(LOCK + timedelta(hours=1), tick=False):
        assert put_pick(client, week, players["cole"], "AAPL").json()["code"] == "pick_locked"
    with time_machine.travel(MIDWEEK, tick=False):
        assert put_pick(client, week, players["cole"], "AAPL").status_code == 200


# --- who may submit -----------------------------------------------------------------------


def test_unknown_email_refused(client, db, week, players):
    resp = put_pick(client, week, players["cole"], "AAPL", email="stranger@example.com")
    assert resp.status_code == 403
    assert resp.json() == {
        "code": "unknown_player",
        "message": "stranger@example.com is not a jongstocken player.",
    }
    assert repo.get_pick(db, week.id, players["cole"].id) is None


@pytest.mark.parametrize(
    "path",
    ["/api/v1/participants", "/api/v1/weeks", "/api/v1/weeks/current", "/api/v1/tickers/AAPL"],
)
def test_unknown_email_refused_everywhere(client, week, path):
    resp = client.get(path, headers={"Cf-Access-Authenticated-User-Email": "stranger@example.com"})
    assert resp.status_code == 403
    assert resp.json()["code"] == "unknown_player"


def test_prod_refuses_request_without_access_header(client, week, players):
    resp = client.put(
        f"/api/v1/weeks/{week.id}/picks/{players['cole'].id}", json={"ticker": "AAPL"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "not_signed_in"


def test_email_match_is_case_insensitive(client, week, players):
    resp = put_pick(client, week, players["cole"], "AAPL", email="  Cole@Example.COM ")
    assert resp.status_code == 200


def test_inactive_player_refused(client, db, week, players):
    players["aditya"].active = False
    db.flush()
    resp = put_pick(client, week, players["aditya"], "AAPL")
    assert resp.json()["code"] == "unknown_player"


def test_cannot_submit_someone_elses_pick(client, db, week, players):
    resp = put_pick(client, week, players["jon"], "AAPL", email=COLE)
    assert resp.status_code == 403
    assert resp.json()["code"] == "not_your_pick"
    assert repo.get_pick(db, week.id, players["jon"].id) is None


def test_dev_uses_dev_user_email_without_header(client, week, players, settings):
    settings.env = "dev"
    settings.dev_user_email = JON
    resp = client.put(f"/api/v1/weeks/{week.id}/picks/{players['jon'].id}", json={"ticker": "AAPL"})
    assert resp.status_code == 200
    # The header still wins in dev, so you can act as another player with curl -H.
    assert put_pick(client, week, players["aditya"], "MSFT").status_code == 200


def test_dev_without_any_email_refused(client, week, players, settings):
    settings.env = "dev"
    settings.dev_user_email = None
    resp = client.get("/api/v1/participants")
    assert resp.json()["code"] == "not_signed_in"


# --- one pick each, no duplicates, allowed tickers ----------------------------------------


def test_taken_stock_refused_for_later_submitter(client, db, week, players):
    assert put_pick(client, week, players["cole"], "AAPL").status_code == 200
    resp = put_pick(client, week, players["jon"], "aapl")
    assert resp.status_code == 409
    assert resp.json() == {
        "code": "ticker_taken",
        "message": "AAPL is already Cole's pick this week. Pick another stock.",
    }
    assert repo.get_pick(db, week.id, players["jon"].id) is None


def test_taken_stock_frees_up_when_its_picker_changes(client, week, players):
    put_pick(client, week, players["cole"], "AAPL")
    put_pick(client, week, players["cole"], "MSFT")
    assert put_pick(client, week, players["jon"], "AAPL").status_code == 200


def test_same_stock_allowed_in_different_weeks(client, db, week, players, clock):
    put_pick(client, week, players["cole"], "AAPL")
    following = add_week(db, ANCHOR + timedelta(days=7))
    clock.now = LOCK
    assert put_pick(client, following, players["jon"], "AAPL").status_code == 200


def test_taken_in_a_race_reports_ticker_taken(client, db, week, players, monkeypatch):
    """Jon saves AAPL between the service's check and its insert."""
    put_pick(client, week, players["cole"], "AAPL")
    real = picks_svc.repo.get_pick_for_security
    calls = []

    def first_call_misses(session, week_id, security_id):
        calls.append(1)
        return None if len(calls) == 1 else real(session, week_id, security_id)

    monkeypatch.setattr(picks_svc.repo, "get_pick_for_security", first_call_misses)
    resp = put_pick(client, week, players["jon"], "AAPL")
    assert resp.status_code == 409
    assert resp.json()["code"] == "ticker_taken"
    # The failed insert was rolled back to its savepoint; the session still works.
    assert put_pick(client, week, players["jon"], "MSFT").status_code == 200


@pytest.mark.parametrize(
    ("ticker", "code"),
    [("SPY", "ticker_not_allowed"), ("ZZZZ", "ticker_not_allowed"), ("$$$", "invalid_ticker")],
)
def test_ticker_not_allowed(client, db, week, players, ticker, code):
    resp = put_pick(client, week, players["cole"], ticker)
    assert resp.status_code == 422
    assert resp.json()["code"] == code
    assert repo.get_pick(db, week.id, players["cole"].id) is None


def test_delisted_stock_refused(client, db, week, players):
    repo.get_active_security(db, "MSFT").status = "delisted"
    db.flush()
    assert put_pick(client, week, players["cole"], "MSFT").json()["code"] == "ticker_not_allowed"


def test_missing_ticker_in_body_is_a_json_error(client, week, players):
    resp = client.put(
        f"/api/v1/weeks/{week.id}/picks/{players['cole'].id}",
        json={},
        headers={"Cf-Access-Authenticated-User-Email": COLE},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"
    assert "ticker" in resp.json()["message"]


def test_unknown_week_and_participant(client, week, players):
    resp = client.put(
        f"/api/v1/weeks/{week.id + 999}/picks/{players['cole'].id}",
        json={"ticker": "AAPL"},
        headers={"Cf-Access-Authenticated-User-Email": COLE},
    )
    assert (resp.status_code, resp.json()["code"]) == (404, "week_not_found")
    resp = client.put(
        f"/api/v1/weeks/{week.id}/picks/999999",
        json={"ticker": "AAPL"},
        headers={"Cf-Access-Authenticated-User-Email": COLE},
    )
    assert (resp.status_code, resp.json()["code"]) == (404, "unknown_participant")


# --- missing list and week views ----------------------------------------------------------


def names(people):
    return [p["name"] for p in people]


def test_missing_list(client, week, players, clock):
    body = get_week(client, week)
    assert body["picks"] == []
    assert names(body["missing"]) == ["cole", "jon", "aditya"]

    put_pick(client, week, players["jon"], "MSFT")
    body = get_week(client, week)
    assert [(p["participant"]["name"], p["ticker"]) for p in body["picks"]] == [("jon", "MSFT")]
    assert names(body["missing"]) == ["cole", "aditya"]

    put_pick(client, week, players["cole"], "AAPL")
    put_pick(client, week, players["aditya"], "BRK-B")
    assert get_week(client, week)["missing"] == []


def test_missing_list_after_lock_shows_who_missed(client, week, players, clock):
    put_pick(client, week, players["cole"], "AAPL")
    clock.now = LOCK
    body = get_week(client, week)
    assert body["accepting_picks"] is False
    assert names(body["missing"]) == ["jon", "aditya"]


def test_inactive_player_not_listed_missing(client, db, week, players):
    players["aditya"].active = False
    db.flush()
    assert names(get_week(client, week)["missing"]) == ["cole", "jon"]


def test_current_week_is_the_one_taking_picks(client, db, week, players, clock):
    following = add_week(db, ANCHOR + timedelta(days=7))
    headers = {"Cf-Access-Authenticated-User-Email": JON}
    body = client.get("/api/v1/weeks/current", headers=headers).json()
    assert body["id"] == week.id
    assert body["start_date"] == "2026-12-08"
    assert body["end_date"] == "2026-12-14"
    assert body["lock_at"] == "2026-12-07T16:00:00-05:00"
    assert body["picks_open_at"] == "2026-11-30T16:00:00-05:00"
    assert body["month_key"] == "2026-12"
    assert body["accepting_picks"] is True

    clock.now = LOCK  # this week locks; the next one takes picks
    assert client.get("/api/v1/weeks/current", headers=headers).json()["id"] == following.id


def test_current_week_not_opened_yet(client, week, clock):
    clock.now = LOCK  # the following week hasn't been created
    resp = client.get("/api/v1/weeks/current", headers={"Cf-Access-Authenticated-User-Email": COLE})
    assert resp.status_code == 404
    assert resp.json()["code"] == "no_current_week"


def test_weeks_listed_newest_first(client, db, week):
    following = add_week(db, ANCHOR + timedelta(days=7))
    body = client.get("/api/v1/weeks", headers={"Cf-Access-Authenticated-User-Email": COLE}).json()
    assert [w["id"] for w in body] == [following.id, week.id]
    assert set(body[0]) == {"id", "start_date", "end_date", "lock_at", "month_key", "status"}


def test_participants_listed_without_emails(client, players):
    body = client.get(
        "/api/v1/participants", headers={"Cf-Access-Authenticated-User-Email": COLE}
    ).json()
    assert body == [
        {"id": players[n].id, "name": n, "display_name": n.capitalize()}
        for n in ["cole", "jon", "aditya"]
    ]


# --- ticker check -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("AAPL", {"ticker": "AAPL", "allowed": True, "reason": None, "exchange": "NASDAQ"}),
        ("brk.b", {"ticker": "BRK-B", "allowed": True, "reason": None, "exchange": "NYSE"}),
        ("BRK/B", {"ticker": "BRK-B", "allowed": True, "reason": None, "exchange": "NYSE"}),
        ("SPY", {"ticker": "SPY", "allowed": False, "reason": "ticker_not_allowed"}),
        ("$$$", {"ticker": "$$$", "allowed": False, "reason": "invalid_ticker"}),
    ],
)
def test_ticker_check(client, week, path, expected):
    resp = client.get(
        f"/api/v1/tickers/{path}", headers={"Cf-Access-Authenticated-User-Email": COLE}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert {k: body[k] for k in expected} == expected
