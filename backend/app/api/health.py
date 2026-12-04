"""GET /health: API + database up."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine

from app.db.session import database_is_up, get_engine

router = APIRouter(tags=["health"])


class HealthOut(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


@router.get("/health", response_model=HealthOut)
def health(engine: Annotated[Engine, Depends(get_engine)], response: Response) -> HealthOut:
    if database_is_up(engine):
        return HealthOut(status="ok", database="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status="error", database="unavailable")
