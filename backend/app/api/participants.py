"""GET /participants: the players."""

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.api.schemas import ParticipantOut
from app.db import repositories as repo

router = APIRouter(tags=["participants"])


@router.get("/participants", response_model=list[ParticipantOut])
def list_participants(session: SessionDep) -> list[ParticipantOut]:
    return [ParticipantOut.of(p) for p in repo.list_participants(session)]
