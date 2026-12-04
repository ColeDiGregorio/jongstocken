"""Cloudflare Access JWT checks (phase 9): only tokens Access signed for this app count.

A local RSA key stands in for Cloudflare's; no network.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.api import deps
from app.api.access import AccessTokenError, AccessVerifier, issuer
from app.api.deps import current_player, get_access_verifier
from app.api.errors import ApiError
from app.config import Settings, get_settings
from app.db.session import get_session
from app.main import app

TEAM = "jongstocken.cloudflareaccess.com"
AUD = "aud-tag-123"
NOW = datetime.now(UTC)


def _key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


ACCESS_KEY = _key()
OTHER_KEY = _key()


class StaticKeys:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=ACCESS_KEY.public_key())


def token(key=ACCESS_KEY, alg="RS256", **overrides):
    claims = {
        "aud": [AUD],
        "iss": f"https://{TEAM}",
        "email": "Cole@Example.com",
        "iat": NOW - timedelta(minutes=1),
        "exp": NOW + timedelta(hours=1),
        "sub": "user-id",
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg)


@pytest.fixture
def verifier():
    return AccessVerifier(TEAM, AUD, keys=StaticKeys())


def test_valid_token_gives_email(verifier):
    assert verifier.email(token()) == "Cole@Example.com"


def test_issuer_accepts_url_or_bare_domain():
    assert issuer("https://team.cloudflareaccess.com/") == "https://team.cloudflareaccess.com"
    assert issuer(" team.cloudflareaccess.com ") == "https://team.cloudflareaccess.com"


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(dict(aud=["another-app"]), id="another app"),
        pytest.param(dict(iss="https://evil.cloudflareaccess.com"), id="another team"),
        pytest.param(dict(exp=NOW - timedelta(minutes=5)), id="expired"),
        pytest.param(dict(exp=None), id="no expiry"),
        pytest.param(dict(email=None), id="no email (service token)"),
        pytest.param(dict(email="  "), id="blank email"),
        pytest.param(dict(key=OTHER_KEY), id="not signed by Access"),
    ],
)
def test_bad_tokens_refused(verifier, bad):
    with pytest.raises(AccessTokenError):
        verifier.email(token(**bad))


def test_hmac_and_unsigned_tokens_refused(verifier):
    hmac = jwt.encode({"aud": [AUD], "iss": f"https://{TEAM}", "email": "x@y.z"}, "s" * 32)
    unsigned = jwt.encode({"aud": [AUD], "email": "x@y.z"}, None, algorithm="none")
    for t in (hmac, unsigned, "not-a-jwt"):
        with pytest.raises(AccessTokenError):
            verifier.email(t)


def test_no_verifier_without_settings():
    assert get_access_verifier(Settings(_env_file=None)) is None
    assert get_access_verifier(Settings(_env_file=None, cf_access_team_domain=TEAM)) is None
    v = get_access_verifier(Settings(_env_file=None, cf_access_team_domain=TEAM, cf_access_aud=AUD))
    assert isinstance(v, AccessVerifier) and v.aud == AUD


# Through the API: player routes need the token once Access is configured.


@pytest.fixture
def client(verifier):
    app.dependency_overrides[get_session] = lambda: None  # never reached in these tests
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, env="prod")
    app.dependency_overrides[get_access_verifier] = lambda: verifier
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_forged_email_header_without_token_refused(client):
    resp = client.get(
        "/api/v1/participants", headers={"Cf-Access-Authenticated-User-Email": "cole@example.com"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "not_signed_in"


def test_invalid_token_refused(client):
    resp = client.get("/api/v1/participants", headers={"Cf-Access-Jwt-Assertion": token(aud="x")})
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid_access_token"


def test_dev_user_email_ignored_once_access_configured(verifier):
    settings = Settings(_env_file=None, env="dev", dev_user_email="cole@example.com")
    with pytest.raises(ApiError) as exc:
        current_player(None, settings, verifier, access_jwt=None, access_email=None)
    assert exc.value.code == "not_signed_in"


def test_token_email_is_who_plays(verifier, monkeypatch):
    seen = []
    player = SimpleNamespace(id=1, active=True)
    monkeypatch.setattr(
        deps.repo, "get_participant_by_email", lambda s, email: seen.append(email) or player
    )
    settings = Settings(_env_file=None, env="prod")
    got = current_player(
        None, settings, verifier, access_jwt=token(), access_email="jon@example.com"
    )
    assert got is player
    assert seen == ["Cole@Example.com"]  # the signed email wins over the plain header


def test_health_and_docs_need_no_token(client, monkeypatch):
    monkeypatch.setattr("app.api.health.database_is_up", lambda engine: True)
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
