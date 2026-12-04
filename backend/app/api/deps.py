"""Shared request dependencies: database session, clock, and who is calling."""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, status
from sqlalchemy.orm import Session

from app.api.access import JWT_HEADER, AccessTokenError, AccessVerifier, verifier_for
from app.api.errors import ApiError
from app.config import Settings, get_settings
from app.db import repositories as repo
from app.db.models import Participant
from app.db.session import get_session

ACCESS_EMAIL_HEADER = "Cf-Access-Authenticated-User-Email"

log = logging.getLogger(__name__)

SessionDep = Annotated[Session, Depends(get_session)]


def get_now() -> datetime:
    """The current moment (UTC). Tests override this dependency to freeze time."""
    return datetime.now(UTC)


NowDep = Annotated[datetime, Depends(get_now)]


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_access_verifier(settings: SettingsDep) -> AccessVerifier | None:
    """The Access JWT checker, or None when CF_ACCESS_* aren't set (dev only; prod refuses
    to start without them). Tests override this to use their own signing key."""
    if not settings.access_jwt_configured:
        return None
    return verifier_for(settings.cf_access_team_domain.strip(), settings.cf_access_aud.strip())


def _signed_in_email(
    settings: Settings,
    verifier: AccessVerifier | None,
    access_jwt: str | None,
    access_email: str | None,
) -> str:
    if verifier is not None:
        # The signed token is the only proof; the plain email header is ignored.
        token = (access_jwt or "").strip()
        if not token:
            raise ApiError(status.HTTP_401_UNAUTHORIZED, "not_signed_in", "Sign in through Access.")
        try:
            return verifier.email(token)
        except AccessTokenError as exc:
            log.warning("refused an Access token: %s", exc)
            raise ApiError(
                status.HTTP_401_UNAUTHORIZED,
                "invalid_access_token",
                "Your Access sign-in couldn't be verified; reload the page to sign in again.",
            ) from None
    email = (access_email or "").strip()
    if not email and settings.env == "dev":
        email = (settings.dev_user_email or "").strip()
    if not email:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "not_signed_in", "Sign in through Access.")
    return email


def current_player(
    session: SessionDep,
    settings: SettingsDep,
    verifier: Annotated[AccessVerifier | None, Depends(get_access_verifier)],
    access_jwt: Annotated[str | None, Header(alias=JWT_HEADER)] = None,
    access_email: Annotated[str | None, Header(alias=ACCESS_EMAIL_HEADER)] = None,
) -> Participant:
    """The player making the request, from Cloudflare Access.

    With CF_ACCESS_TEAM_DOMAIN and CF_ACCESS_AUD set (always in prod), the email comes from
    Access's signed JWT. Without them (local dev), from the email header, and a request
    without it acts as DEV_USER_EMAIL.
    """
    email = _signed_in_email(settings, verifier, access_jwt, access_email)
    player = repo.get_participant_by_email(session, email)
    if player is None or not player.active:
        raise ApiError(
            status.HTTP_403_FORBIDDEN, "unknown_player", f"{email} is not a jongstocken player."
        )
    return player


PlayerDep = Annotated[Participant, Depends(current_player)]
