"""Seed the three players. Runs on api start (after migrations) and is safe to rerun.

Emails come from settings (PLAYER_EMAIL_COLE / _JON / _ADITYA in .env), so real addresses
stay out of Git. Changing one in .env and restarting the api updates it.

Run by hand: `uv run python -m app.db.seed`
"""

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.repositories import upsert_participant
from app.db.session import get_engine


def players(settings: Settings) -> list[tuple[str, str, str]]:
    """(name, display_name, email) for each player."""
    return [
        ("cole", "Cole", settings.player_email_cole),
        ("jon", "Jon", settings.player_email_jon),
        ("aditya", "Aditya", settings.player_email_aditya),
    ]


def seed_participants(session: Session, settings: Settings) -> None:
    for name, display_name, email in players(settings):
        upsert_participant(session, name=name, display_name=display_name, email=email)


def main() -> None:
    with Session(get_engine()) as session, session.begin():
        seed_participants(session, get_settings())
    print("seeded participants")


if __name__ == "__main__":
    main()
