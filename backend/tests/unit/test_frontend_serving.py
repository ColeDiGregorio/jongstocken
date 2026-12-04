"""The api serves the built frontend at / with an index.html fallback; /api/ keeps JSON 404s."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.errors import install_error_handlers
from app.api.frontend import install_frontend


def make_app(tmp_path, build=True):
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    if build:
        (tmp_path / "assets").mkdir()
        (tmp_path / "index.html").write_text("<html>app</html>")
        (tmp_path / "assets" / "app-123.js").write_text("console.log(1)")
        (tmp_path / "favicon.svg").write_text("<svg/>")
    assert install_frontend(app, tmp_path) is build
    return TestClient(app)


def test_app_routes_get_index(tmp_path):
    client = make_app(tmp_path)
    for path in ("/", "/standings", "/history/3"):
        resp = client.get(path)
        assert resp.status_code == 200 and resp.text == "<html>app</html>"
        assert resp.headers["cache-control"] == "no-cache"


def test_files_served_assets_cached(tmp_path):
    client = make_app(tmp_path)
    resp = client.get("/assets/app-123.js")
    assert resp.text == "console.log(1)"
    assert "immutable" in resp.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"


def test_api_and_routes_untouched(tmp_path):
    client = make_app(tmp_path)
    assert client.get("/health").json() == {"status": "ok"}
    resp = client.get("/api/v1/nope")
    assert resp.status_code == 404 and resp.json() == {"code": "not_found", "message": "Not Found"}
    assert client.post("/whatever").status_code == 404  # only GET falls back


def test_no_escape_from_static_dir(tmp_path):
    (tmp_path / "secret.txt").write_text("nope")
    static = tmp_path / "dist"
    static.mkdir()
    client = make_app(static)
    resp = client.get("/../secret.txt")
    assert "nope" not in resp.text


def test_nothing_without_a_build(tmp_path):
    client = make_app(tmp_path, build=False)
    assert client.get("/").json()["code"] == "not_found"
