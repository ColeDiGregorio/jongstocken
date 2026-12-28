"""FastAPI app. Feature routers are mounted under /api/v1; the built frontend is served
at / when present (api/frontend.py)."""

from fastapi import APIRouter, Depends, FastAPI

from app.api import (
    health,
    kalshi,
    me,
    participants,
    picks,
    portfolios,
    research,
    standings,
    tickers,
    weeks,
    wheel,
    wildcard,
)
from app.api.deps import current_player
from app.api.errors import install_error_handlers
from app.api.frontend import install_frontend

app = FastAPI(title="jongstocken API", version="0.1.0")
install_error_handlers(app)

# /health is served at the root (for Docker and uptime checks) and under /api/v1.
app.include_router(health.router)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(health.router)
# Every feature route needs a known player (Access email; DEV_USER_EMAIL in dev).
for feature in (
    me,
    participants,
    weeks,
    picks,
    tickers,
    standings,
    portfolios,
    research,
    wheel,
    wildcard,
    kalshi,
):
    api_v1.include_router(feature.router, dependencies=[Depends(current_player)])
# The Kalshi trader's upload signs in with its own service token, not as a player
# (context/KALSHI_PLAN.md KX-D4), so it is mounted apart.
api_v1.include_router(kalshi.upload_router)
app.include_router(api_v1)
install_frontend(app)
