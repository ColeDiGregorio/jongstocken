"""Serving the built frontend (frontend/dist, copied to backend/static by the Docker build).

The app's own routes win; any other GET that would be a 404 gets the frontend's file if
one exists, else index.html (the frontend routes it). Paths under /api/ keep their JSON
404, so API clients never get HTML. Nothing changes when there is no build (tests, dev).
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.errors import http_error

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


def install_frontend(app: FastAPI, static_dir: Path = STATIC_DIR) -> bool:
    index = static_dir / "index.html"
    if not index.is_file():
        return False
    root = static_dir.resolve()

    async def frontend_or_error(request: Request, exc: StarletteHTTPException) -> Response:
        path = request.url.path
        if exc.status_code != 404 or request.method not in ("GET", "HEAD"):
            return await http_error(request, exc)
        if path == "/api" or path.startswith("/api/"):
            return await http_error(request, exc)
        rel = path.lstrip("/")
        file = (root / rel).resolve()
        if rel and file.is_file() and file.is_relative_to(root):
            # Hashed build assets never change; everything else is checked each time.
            cache = (
                "public, max-age=31536000, immutable" if rel.startswith("assets/") else "no-cache"
            )
            return FileResponse(file, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    app.add_exception_handler(StarletteHTTPException, frontend_or_error)
    return True
