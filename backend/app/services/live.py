"""snapshot_live: latest intraday prices for the running picks (and the Wheel's and the
Wildcard's running stocks), every 15 minutes in market hours. Stored in live_quotes (a
display cache); never used for results."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Security
from app.domain.calendar import is_market_open, to_eastern
from app.providers.base import PriceProvider
from app.services.prices import current_security


@dataclass(frozen=True)
class SnapshotResult:
    tickers: list[str] = field(default_factory=list)  # asked for
    stored: list[str] = field(default_factory=list)  # got a quote

    def __str__(self) -> str:
        return f"{len(self.stored)} of {len(self.tickers)} quote(s) stored"


def running_securities(session: Session, now: datetime) -> list[Security]:
    """Stocks of the picks, the Wheel's stock and the Wildcard picks, in weeks running at
    `now` (locked, started, not yet ended)."""
    today = to_eastern(now).date()
    out: dict[int, Security] = {}
    for week in repo.list_weeks_by_status(session, "locked"):
        if not week.start_date <= today <= week.end_date:
            continue
        held = [p.security_id for p in repo.list_picks(session, week.id)]
        spun = repo.get_wheel_pick(session, week.id)
        if spun is not None:
            held.append(spun.security_id)
        held += [w.security_id for w in repo.list_wildcard_picks(session, [week.id])]
        for security_id in held:
            sec = current_security(session, session.get_one(Security, security_id))
            if sec.last_trade_date is None:
                out[sec.id] = sec
    return sorted(out.values(), key=lambda s: s.ticker)


def snapshot_live(
    session: Session, provider: PriceProvider, now: datetime
) -> SnapshotResult | None:
    """One request for every running pick. None outside market hours."""
    if not is_market_open(now):
        return None
    securities = running_securities(session, now)
    if not securities:
        return SnapshotResult()
    by_ticker = {s.ticker: s for s in securities}
    stored = []
    for quote in provider.live_quotes(list(by_ticker)):
        sec = by_ticker.get(quote.ticker.upper())
        if sec is None or quote.price <= 0:
            continue
        repo.upsert_live_quote(session, security_id=sec.id, price=quote.price, as_of=quote.as_of)
        stored.append(sec.ticker)
    session.flush()
    return SnapshotResult(list(by_ticker), stored)
