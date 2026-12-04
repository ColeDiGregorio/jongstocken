"""Local dev only: load the allowed-ticker list and open the week taking picks right now,
so pick submission can be tried by hand. Safe to rerun. Refuses to run with ENV=prod
(there, `python -m app.cli open-first-week DATE` opens the game's first week).

Docker:  docker compose exec api python -m scripts.dev_seed
Local:   cd backend && uv run python -m scripts.dev_seed

Uses PRICE_PROVIDER: with tiingo it downloads Tiingo's supported-tickers file once;
with fake it loads the fake provider's handful of tickers.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import repositories as repo
from app.db.session import get_engine
from app.domain.calendar import to_eastern, week_open_for_picks
from app.providers import get_provider
from app.services.tickers import sync_supported_tickers


def main() -> None:
    settings = get_settings()
    if settings.env != "dev":
        raise SystemExit("dev_seed only runs with ENV=dev")
    now = datetime.now(UTC)
    provider = get_provider()
    with Session(get_engine()) as session, session.begin():
        result = sync_supported_tickers(session, provider, to_eastern(now).date())
        print(f"tickers: {result.allowed} allowed of {result.listed} listed ({provider.name})")

        span = week_open_for_picks(now)
        week = repo.get_week_by_start(session, span.start_date)
        if week is None:
            week = repo.add_week(
                session,
                start_date=span.start_date,
                end_date=span.end_date,
                lock_at=span.lock_at,
                month_key=span.month_key,
            )
            print(f"opened week {week.id}: {span.start_date}..{span.end_date}", end="")
        else:
            print(f"week {week.id} already open: {span.start_date}..{span.end_date}", end="")
        print(f", locks {to_eastern(span.lock_at):%a %b %-d %-I:%M %p} ET")


if __name__ == "__main__":
    main()
