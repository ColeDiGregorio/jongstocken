"""PUT /weeks/{week_id}/picks/{participant_id}: submit or change your pick."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import NowDep, PlayerDep, SessionDep
from app.api.schemas import PickOut
from app.services.picks import submit_pick

router = APIRouter(tags=["picks"])


class PickIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=30, examples=["AAPL", "BRK.B"])


@router.put("/weeks/{week_id}/picks/{participant_id}", response_model=PickOut)
def put_pick(
    week_id: int,
    participant_id: int,
    body: PickIn,
    session: SessionDep,
    player: PlayerDep,
    now: NowDep,
) -> PickOut:
    """Refused after the week's lock, for someone else's pick, for a ticker that isn't an
    allowed US common stock, and for a stock another player already picked this week."""
    view = submit_pick(
        session,
        week_id=week_id,
        participant_id=participant_id,
        player=player,
        raw_ticker=body.ticker,
        now=now,
    )
    session.commit()
    return PickOut.of(view)
