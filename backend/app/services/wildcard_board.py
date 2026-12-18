"""Reading the Wildcard (context/WILDCARD_PLAN.md WC2): one week's rule, picks, wagers,
returns and points (for the week views), and a season's two tables. Computed on request
from the Wildcard's tables, week_results and stored prices; never stored.

Wildcard points and Regular points are never added together (WC-D16, WC-D19).
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Security, Week, WildcardRule
from app.domain.wildcard_points import (
    RegularSeasonRow,
    RegularWeek,
    WildcardSeasonRow,
    WildcardWeek,
    regular_points,
    regular_season,
    wildcard_season,
)
from app.services.errors import InvalidInputError
from app.services.prices import current_security
from app.services.running import LiveRow, live_row
from app.services.wildcard import Seen, week_points

FINALIZED = ("final", "void")


# --- one week -------------------------------------------------------------------------------


@dataclass(frozen=True)
class WildcardPickView:
    participant: Participant
    ticker: str  # today's ticker (after any renames)
    wager: int
    seen: Seen | None  # what Finnhub said when it was checked; None for a ticker rule
    submitted_at: datetime
    updated_at: datetime
    entered: bool | None  # None until the week is final
    why_not: str | None  # missed_regular_pick, stopped_before_week
    start_price: Decimal | None  # official, once scored
    end_price: Decimal | None
    return_pct: Decimal | None
    place: int | None  # among entrants, once scored
    points: int | None  # once scored
    live: LiveRow | None  # return so far, in the running week only


@dataclass(frozen=True)
class WildcardWeekView:
    # not_drawn: no rule yet | open: taking picks | running: locked, not final |
    # scoring: final, a return missing | scored: points are final
    status: str
    rule: WildcardRule | None
    picks: list[WildcardPickView]  # by participant id


def _status(session: Session, week: Week, scored: str | None) -> str:
    if repo.get_wildcard_rule(session, week.id) is None:
        return "not_drawn"
    if week.status == "open":
        return "open"
    if week.status == "locked":
        return "running"
    return scored or "scored"


def wildcard_week(session: Session, week: Week, now: datetime | None = None) -> WildcardWeekView:
    """The week's Wildcard. With `now` (the running week's view), each pick also gets its
    return so far, worked out like the picks' (latest close, moved by a newer live quote)."""
    pts = week_points(session, week)
    by_pick = {p.participant_id: p for p in pts.picks}
    final = week.status in FINALIZED
    picks = []
    for row in repo.list_wildcard_picks(session, [week.id]):
        p = by_pick[row.participant_id]
        security = session.get_one(Security, row.security_id)
        participant = session.get_one(Participant, row.participant_id)
        picks.append(
            WildcardPickView(
                participant=participant,
                ticker=current_security(session, security).ticker,
                wager=row.wager,
                seen=Seen.from_json(row.check),
                submitted_at=row.submitted_at,
                updated_at=row.updated_at,
                entered=p.entered if final else None,
                why_not=p.why_not if final else None,
                start_price=row.start_price,
                end_price=row.end_price,
                return_pct=row.return_pct,
                place=p.place,
                points=p.points,
                live=(
                    live_row(session, week, participant, security, now)
                    if now is not None and week.status == "locked"
                    else None
                ),
            )
        )
    status = _status(session, week, pts.status if final else None)
    return WildcardWeekView(status, repo.get_wildcard_rule(session, week.id), picks)


# --- a season -------------------------------------------------------------------------------


@dataclass(frozen=True)
class SeasonPlayerWeek:
    participant: Participant
    regular_points: int | None  # None in a void week
    wildcard_points: int | None  # None: no Wildcard that week, or not scored yet
    wager: int | None  # their Wildcard wager, if they made one
    entered: bool


@dataclass(frozen=True)
class SeasonWeek:
    week: Week
    rule: str | None  # the Wildcard's label, if one was drawn
    wildcard_status: str  # not_drawn | scoring | scored
    players: list[SeasonPlayerWeek]


@dataclass(frozen=True)
class SeasonView:
    year: int
    seasons: list[int]  # every year with a week, for the season switcher
    participants: dict[int, Participant]
    wildcard: list[WildcardSeasonRow]
    regular: list[RegularSeasonRow]
    weeks: list[SeasonWeek]  # finalized weeks of the season, oldest first
    pending: list[Week]  # finalized weeks whose Wildcard isn't scored yet (not in the table)


def season(session: Session, year: int) -> SeasonView:
    """A calendar year's Wildcard and Regular tables, by the year each week ends in (WC-D2).
    Only final and void weeks count. 422 `invalid_season` for a year out of range."""
    if not 2000 <= year <= 2100:
        raise InvalidInputError("invalid_season", f"No season {year}.")
    participants = {p.id: p for p in repo.list_participants(session)}
    all_weeks = repo.list_weeks(session)
    weeks = sorted(
        (w for w in all_weeks if w.status in FINALIZED and w.month_key.startswith(f"{year}-")),
        key=lambda w: w.start_date,
    )
    regular_weeks, wildcard_weeks, rows, pending = [], [], [], []
    for week in weeks:
        void = week.status == "void"
        returns = {
            r.participant_id: r.return_pct
            for r in repo.list_week_results(session, week.id)
            if not r.missed and r.return_pct is not None
        }
        regular_weeks.append(RegularWeek(week.id, void, returns))
        regular = {} if void else regular_points(returns, participants)

        rule = repo.get_wildcard_rule(session, week.id)
        pts = week_points(session, week)
        status = "not_drawn" if rule is None else pts.status
        if status == "scored":
            entrants = [p for p in pts.picks if p.entered]
            wildcard_weeks.append(
                WildcardWeek(
                    week.id,
                    {p.participant_id: p.return_pct for p in entrants},  # type: ignore[misc]
                    {p.participant_id: p.wager for p in entrants},
                )
            )
        elif status == "scoring":
            pending.append(week)
        mine = {p.participant_id: p for p in pts.picks}
        rows.append(
            SeasonWeek(
                week=week,
                rule=rule.label if rule else None,
                wildcard_status=status,
                players=[
                    SeasonPlayerWeek(
                        participant=participants[pid],
                        regular_points=None if void else regular.get(pid, 0),
                        wildcard_points=(
                            (mine[pid].points if pid in mine else 0) if status == "scored" else None
                        ),
                        wager=mine[pid].wager if pid in mine else None,
                        entered=pid in mine and mine[pid].entered,
                    )
                    for pid in sorted(participants)
                ],
            )
        )
    seasons = sorted({int(w.month_key[:4]) for w in all_weeks} | {year})
    return SeasonView(
        year=year,
        seasons=seasons,
        participants=participants,
        wildcard=wildcard_season(participants, wildcard_weeks),
        regular=regular_season(participants, regular_weeks),
        weeks=rows,
        pending=pending,
    )
