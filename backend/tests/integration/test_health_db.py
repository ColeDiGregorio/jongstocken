from fastapi.testclient import TestClient

from app.db.session import get_engine
from app.main import app


def test_health_ok_against_real_postgres(engine):
    app.dependency_overrides[get_engine] = lambda: engine
    try:
        resp = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}
