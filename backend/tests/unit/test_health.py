import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.db.session import get_engine
from app.main import app


class _DownEngine:
    def connect(self):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_health_ok_when_database_up(client, path):
    app.dependency_overrides[get_engine] = lambda: create_engine("sqlite://")
    resp = client.get(path)
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_health_503_when_database_down(client):
    app.dependency_overrides[get_engine] = lambda: _DownEngine()
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "database": "unavailable"}


def test_docs_served(client):
    assert client.get("/docs").status_code == 200
