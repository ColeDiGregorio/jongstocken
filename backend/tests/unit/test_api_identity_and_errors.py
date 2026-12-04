"""Identity refusals that happen before any database lookup, and the JSON error format."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db.session import get_session
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[get_session] = lambda: None  # never reached in these tests
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(settings: Settings) -> None:
    app.dependency_overrides[get_settings] = lambda: settings


@pytest.mark.parametrize(
    "path", ["/api/v1/participants", "/api/v1/weeks/current", "/api/v1/weeks/1"]
)
def test_prod_without_access_header_refused(client, path):
    use(Settings(_env_file=None, env="prod", dev_user_email="cole@example.com"))
    resp = client.get(path)
    assert resp.status_code == 401
    assert resp.json() == {"code": "not_signed_in", "message": "Sign in through Access."}


def test_prod_ignores_dev_user_email(client):
    use(Settings(_env_file=None, env="prod", dev_user_email="cole@example.com"))
    resp = client.put("/api/v1/weeks/1/picks/1", json={"ticker": "AAPL"})
    assert resp.json()["code"] == "not_signed_in"


def test_blank_header_counts_as_missing(client):
    use(Settings(_env_file=None, env="prod"))
    resp = client.get("/api/v1/participants", headers={"Cf-Access-Authenticated-User-Email": " "})
    assert resp.json()["code"] == "not_signed_in"


def test_dev_without_dev_user_email_refused(client):
    use(Settings(_env_file=None, env="dev", dev_user_email=None))
    assert client.get("/api/v1/participants").json()["code"] == "not_signed_in"


def test_health_needs_no_identity(client, monkeypatch):
    use(Settings(_env_file=None, env="prod"))
    monkeypatch.setattr("app.api.health.database_is_up", lambda engine: True)
    assert client.get("/api/v1/health").status_code == 200


def test_unknown_route_is_json_error(client):
    resp = client.get("/api/v1/nope")
    assert resp.status_code == 404
    assert resp.json() == {"code": "not_found", "message": "Not Found"}
