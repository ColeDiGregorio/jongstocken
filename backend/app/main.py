"""FastAPI app. Feature routers are mounted under /api/v1."""

from fastapi import APIRouter, FastAPI

from app.api import health

app = FastAPI(title="jongstocken API", version="0.1.0")

# /health is served at the root (for Docker and uptime checks) and under /api/v1.
app.include_router(health.router)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(health.router)
app.include_router(api_v1)
