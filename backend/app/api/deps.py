"""Shared request dependencies: database session, clock, and who is calling."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, status
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import Participant
from app.db.session import get_session

ACCESS_EMAIL_HEADER = "Cf-Access-Authenticated-User-Email"

SessionDep = Annotated[Session, Depends(get_session)]


def get_now() -> datetime:
    """The current moment (UTC). Tests override this dependency to freeze time."""
    return datetime.now(UTC)


NowDep = Annotated[datetime, Depends(get_now)]


def current_player(
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    access_email: Annotated[str | None, Header(alias=ACCESS_EMAIL_HEADER)] = None,
) -> Participant:
    """The player making the request, from Cloudflare Access's email header.

    The header is trusted only because the api is reachable solely through the tunnel
    (RULES.md). In dev, a request without it acts as DEV_USER_EMAIL; in prod it is refused.
    """
    email = (access_email or "").strip()
    if not email and settings.env == "dev":
        email = (settings.dev_user_email or "").strip()
    if not email:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "not_signed_in", "Sign in through Access.")
    player = repo.get_participant_by_email(session, email)
    if player is None or not player.active:
        raise ApiError(
            status.HTTP_403_FORBIDDEN, "unknown_player", f"{email} is not a jongstocken player."
        )
    return player


PlayerDep = Annotated[Participant, Depends(current_player)]
