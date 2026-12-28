"""Who may upload Kalshi bets (context/KALSHI_PLAN.md KX-D4, KX-D5) and what a request may
hold, checked before any database work. A local RSA key stands in for Cloudflare's.

Two Access applications: the main site (AUD) admits players, the upload application
(UPLOAD_AUD) admits one service token. Neither token works on the other's routes.
"""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api import kalshi
from app.api.access import AccessVerifier, ServiceTokenVerifier
from app.api.deps import get_access_verifier
from app.config import Settings, get_settings
from app.db.session import get_session
from app.main import app
from app.services import kalshi as svc
from tests.unit.test_access_jwt import ACCESS_KEY, AUD, OTHER_KEY, TEAM, StaticKeys

UPLOAD_AUD = "upload-aud-456"
CLIENT_ID = "client-id-abc.access"
NOW = datetime.now(UTC)
URL = "/api/v1/kalshi/uploads"
JON = SimpleNamespace(id=2, name="jon", active=True)


def service_token(key=ACCESS_KEY, **overrides):
    claims = {
        "aud": [UPLOAD_AUD],
        "iss": f"https://{TEAM}",
        "common_name": CLIENT_ID,
        "iat": NOW - timedelta(minutes=1),
        "exp": NOW + timedelta(hours=1),
        "sub": "",
        "type": "app",
    }
    claims.update(overrides)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm="RS256")


def player_token(**overrides):
    claims = {
        "aud": [AUD],
        "iss": f"https://{TEAM}",
        "email": "jon@example.com",
        "iat": NOW - timedelta(minutes=1),
        "exp": NOW + timedelta(hours=1),
    }
    claims.update(overrides)
    return jwt.encode(claims, ACCESS_KEY, algorithm="RS256")


def configured(**kw) -> Settings:
    base = dict(
        _env_file=None,
        env="prod",
        cf_access_team_domain=TEAM,
        cf_access_aud=AUD,
        cf_access_upload_aud=UPLOAD_AUD,
        kalshi_upload_client_jon=CLIENT_ID,
        dev_user_email="jon@example.com",
    )
    base.update(kw)
    return Settings(**base)


class FakeSession:
    def commit(self):
        pass


@pytest.fixture
def calls(monkeypatch):
    """Stand-ins for the database: the players, and what the service was asked to save."""
    seen = []
    monkeypatch.setattr(kalshi.repo, "list_participants", lambda s, **kw: [JON])
    monkeypatch.setattr(kalshi.repo, "get_participant_by_email", lambda s, e: JON)
    monkeypatch.setattr(
        kalshi.svc, "upload", lambda s, p, bets, now: seen.append((p, bets)) or svc.UploadResult()
    )
    return seen


def client_with(settings: Settings) -> TestClient:
    app.dependency_overrides[get_session] = FakeSession
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_access_verifier] = (
        (lambda: AccessVerifier(TEAM, AUD, keys=StaticKeys()))
        if settings.access_jwt_configured
        else (lambda: None)
    )
    app.dependency_overrides[kalshi.get_upload_verifier] = (
        (lambda: ServiceTokenVerifier(TEAM, UPLOAD_AUD, keys=StaticKeys()))
        if settings.kalshi_upload_configured
        else (lambda: None)
    )
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear():
    yield
    app.dependency_overrides.clear()


def post(client, token=None, body=None, **kw):
    headers = {"Cf-Access-Jwt-Assertion": token} if token else {}
    return client.post(URL, json={"picks": []} if body is None else body, headers=headers, **kw)


# --- not set up: never the dev sign-in -------------------------------------------------------


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param(configured(cf_access_upload_aud=""), id="prod, Access set, no upload AUD"),
        pytest.param(configured(kalshi_upload_client_jon=""), id="prod, no client ID"),
        pytest.param(
            Settings(_env_file=None, env="prod", dev_user_email="jon@example.com"),
            id="prod, nothing set",
        ),
        pytest.param(configured(env="dev", cf_access_upload_aud=""), id="dev with Access set"),
    ],
)
def test_not_configured_is_503_never_dev_user(settings, calls):
    resp = client_with(settings).post(
        URL, json={"picks": []}, headers={"Cf-Access-Authenticated-User-Email": "jon@example.com"}
    )
    assert resp.status_code == 503
    assert resp.json()["code"] == "kalshi_upload_not_configured"
    assert calls == []


def test_local_dev_without_access_uses_dev_user(calls):
    client = client_with(Settings(_env_file=None, env="dev", dev_user_email="jon@example.com"))
    resp = post(client)
    assert resp.status_code == 200
    assert resp.json() == {"saved": 0, "already_had": 0, "refused": 0, "results": []}
    assert calls[0][0] is JON


# --- the upload token ------------------------------------------------------------------------


def test_valid_service_token_uploads_as_its_player(calls):
    resp = post(client_with(configured()), service_token())
    assert resp.status_code == 200
    assert calls[0][0] is JON


def test_client_id_in_service_token_id_claim_also_works(calls):
    token = service_token(common_name=None, service_token_id=CLIENT_ID)
    assert post(client_with(configured()), token).status_code == 200


@pytest.mark.parametrize(
    "token,code",
    [
        pytest.param(None, "not_signed_in", id="no token"),
        pytest.param(service_token(aud=[AUD]), "invalid_upload_token", id="main site's AUD"),
        pytest.param(player_token(), "invalid_upload_token", id="a player's token"),
        pytest.param(
            service_token(email="jon@example.com"), "invalid_upload_token", id="person's token"
        ),
        pytest.param(
            service_token(exp=NOW - timedelta(minutes=5)), "invalid_upload_token", id="expired"
        ),
        pytest.param(service_token(key=OTHER_KEY), "invalid_upload_token", id="forged"),
        pytest.param(
            service_token(iss="https://evil.cloudflareaccess.com"),
            "invalid_upload_token",
            id="another team",
        ),
        pytest.param(service_token(common_name=None), "invalid_upload_token", id="no client ID"),
        pytest.param(service_token(common_name="someone-else"), "unknown_uploader", id="unknown"),
    ],
)
def test_bad_upload_tokens_refused(token, code, calls):
    resp = post(client_with(configured()), token)
    assert resp.json()["code"] == code
    assert resp.status_code == (403 if code == "unknown_uploader" else 401)
    assert calls == []


def test_email_header_ignored_once_uploads_configured(calls):
    resp = client_with(configured()).post(
        URL, json={"picks": []}, headers={"Cf-Access-Authenticated-User-Email": "jon@example.com"}
    )
    assert resp.json()["code"] == "not_signed_in"


@pytest.mark.parametrize("path", ["/api/v1/kalshi/today", "/api/v1/participants"])
def test_upload_token_refused_on_player_routes(path, calls):
    resp = client_with(configured()).get(path, headers={"Cf-Access-Jwt-Assertion": service_token()})
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid_access_token"


def test_read_routes_need_a_player():
    resp = client_with(configured()).get("/api/v1/kalshi/history")
    assert resp.json()["code"] == "not_signed_in"


# --- what a request may hold -----------------------------------------------------------------


def bet(**overrides):
    b = {
        "game": "LAL@BOS",
        "starts_at": (NOW + timedelta(hours=1)).isoformat(),
        "strategy": "props",
        "bet": "Example Player 20+ points",
        "player": "Example Player",
        "market": "KXNBAPTS-26DEC28LALBOS-BOSEX20-20",
        "side": "no",
        "price": "0.5000",
        "chance": "0.5300",
        "contracts": 3,
        "cost": "1.5525",
        "picked_at": NOW.isoformat(),
    }
    b.update(overrides)
    return {k: v for k, v in b.items() if v is not None}


def test_good_bet_reaches_the_service_as_sent(calls):
    """Money stays the trader's string until the service reads it as a Decimal."""
    resp = post(client_with(configured()), service_token(), {"picks": [bet()]})
    assert resp.status_code == 200
    (got,) = calls[0][1]
    assert (got.price, got.cost, got.contracts) == ("0.5000", "1.5525", 3)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"price": 0.5}, id="price as a float"),
        pytest.param({"cost": 1.5525}, id="cost as a float"),
        pytest.param({"chance": 0.53}, id="chance as a float"),
        pytest.param({"contracts": 3.0}, id="contracts as a float"),
        pytest.param({"contracts": "3"}, id="contracts as text"),
        pytest.param({"starts_at": "2026-12-28T19:30:00"}, id="no time zone"),
        pytest.param({"side": "YES"}, id="upper-case side"),
        pytest.param({"strategy": "parlay"}, id="unknown strategy"),
        pytest.param({"market": "K" * 81}, id="market too long"),
        pytest.param({"extra": 1}, id="unknown field"),
        pytest.param({"cost": None}, id="missing field"),
    ],
)
def test_malformed_bets_refuse_the_request(change, calls):
    resp = post(client_with(configured()), service_token(), {"picks": [bet(**change)]})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"
    assert calls == []


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"price": "-0.5"}, id="negative"),
        pytest.param({"price": "1e-1"}, id="exponent"),
        pytest.param({"price": "0.12345"}, id="too many decimals"),
        pytest.param({"chance": "1.0000"}, id="chance not below 1"),
        pytest.param({"contracts": 0}, id="no contracts"),
        pytest.param({"game": "lakers"}, id="bad game"),
        pytest.param({"market": "x"}, id="bad market"),
        pytest.param({"bet": "a\u0000b"}, id="null character"),
    ],
)
def test_bad_values_go_to_the_service_to_refuse_that_bet_alone(change, calls):
    """Cole, 2026-12-28: a bad value refuses only its own bet (tests/integration)."""
    resp = post(client_with(configured()), service_token(), {"picks": [bet(**change)]})
    assert resp.status_code == 200 and len(calls[0][1]) == 1


def test_more_than_100_bets_refused(calls):
    body = {"picks": [bet(market=f"KXNBAPTS-26DEC28LALBOS-P{i}") for i in range(101)]}
    resp = post(client_with(configured()), service_token(), body)
    assert resp.status_code == 422 and calls == []


def test_body_over_64kb_refused(calls):
    body = {"picks": [bet(bet="x" * 200)] * 100, "pad": "y" * 70_000}
    resp = post(client_with(configured()), service_token(), body)
    assert resp.status_code == 413
    assert resp.json()["code"] == "too_large"
    assert calls == []


def test_body_over_64kb_refused_without_content_length(calls):
    """A chunked request has no Content-Length; the limit still holds while reading."""
    data = json.dumps({"picks": [], "pad": "y" * 70_000}).encode()

    def chunks():
        for i in range(0, len(data), 8192):
            yield data[i : i + 8192]

    resp = client_with(configured()).post(
        URL,
        content=chunks(),
        headers={"Cf-Access-Jwt-Assertion": service_token(), "Content-Type": "application/json"},
    )
    assert resp.status_code == 413 and calls == []


def test_body_is_not_read_before_the_token_is_checked(calls):
    """Without a valid token, even an oversized body is answered 401, not 413."""
    resp = post(client_with(configured()), None, {"pad": "y" * 70_000})
    assert resp.status_code == 401
