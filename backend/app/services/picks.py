"""Submitting a pick (context/PLAN.md, phase 5).

Rules: players submit their own pick; one pick each per week, changeable until the lock;
only allowed US common stocks; no two players on the same stock in a week (the later
submitter picks again). Every submission and change is logged in pick_history.
"""

from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Pick
from app.services.errors import ConflictError, InvalidInputError, NotAllowedError, NotFoundError
from app.services.tickers import check_ticker
from app.services.weeks import PickView, check_accepting_picks, get_week, pick_view


def _ticker_taken(session: Session, holder: Pick, ticker: str) -> ConflictError:
    name = session.get_one(Participant, holder.participant_id).display_name
    return ConflictError(
        "ticker_taken", f"{ticker} is already {name}'s pick this week. Pick another stock."
    )


def submit_pick(
    session: Session,
    *,
    week_id: int,
    participant_id: int,
    player: Participant,
    raw_ticker: str,
    now: datetime,
) -> PickView:
    """Create or change `player`'s pick for the week. Flushes; the caller commits."""
    week = get_week(session, week_id)
    participant = session.get(Participant, participant_id)
    if participant is None or not participant.active:
        raise NotFoundError("unknown_participant", f"There is no player {participant_id}.")
    if participant.id != player.id:
        raise NotAllowedError("not_your_pick", "You can only submit your own pick.")
    check_accepting_picks(week, now)

    check = check_ticker(session, raw_ticker)
    if not check.allowed:
        if check.reason == "invalid_ticker":
            raise InvalidInputError("invalid_ticker", f"{raw_ticker!r} isn't a ticker symbol.")
        raise InvalidInputError(
            "ticker_not_allowed",
            f"{check.ticker} isn't an allowed pick: only US common stocks on NYSE, NASDAQ "
            "or NYSE MKT.",
        )
    assert check.security_id is not None

    holder = repo.get_pick_for_security(session, week.id, check.security_id)
    if holder is not None and holder.participant_id != player.id:
        raise _ticker_taken(session, holder, check.ticker)

    try:
        with session.begin_nested():
            pick = repo.save_pick(
                session,
                week_id=week.id,
                participant_id=player.id,
                security_id=check.security_id,
                at=now,
            )
    except IntegrityError:
        # Someone else saved at the same moment; tell the caller what happened.
        holder = repo.get_pick_for_security(session, week.id, check.security_id)
        if holder is not None and holder.participant_id != player.id:
            raise _ticker_taken(session, holder, check.ticker) from None
        raise ConflictError(
            "pick_conflict", "Your pick changed at the same time; try again."
        ) from None
    return pick_view(session, pick)
