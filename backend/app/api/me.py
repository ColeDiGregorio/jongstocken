"""GET /me: the signed-in player (from the Access token; DEV_USER_EMAIL in local dev)."""

from fastapi import APIRouter

from app.api.deps import PlayerDep
from app.api.schemas import ParticipantOut

router = APIRouter(tags=["participants"])


@router.get("/me", response_model=ParticipantOut)
def me(player: PlayerDep) -> ParticipantOut:
    return ParticipantOut.of(player)
