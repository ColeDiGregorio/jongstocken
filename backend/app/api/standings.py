"""GET /standings/weekly/{week_id}, /standings/monthly/{yyyy-mm}, /standings/overall.

Returns and dollar values are decimal strings (never floats): returns are fractions
(0.05 = +5%), picks value is dollars from $1 per pick.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import NowDep, SessionDep
from app.api.schemas import ParticipantOut, WeekSummaryOut, WheelWeekOut
from app.db.models import Participant
from app.domain.standings import Ranked
from app.services import standings as svc

router = APIRouter(tags=["standings"])


class WeeklyResultOut(BaseModel):
    participant: ParticipantOut
    ticker: str | None  # as picked; null when there was no pick
    missed: bool
    start_price: Decimal | None  # first day's open
    end_price: Decimal | None  # last day's close
    return_pct: Decimal | None  # the pick's own return; null when missed
    effective_return_pct: Decimal | None  # after the missed-pick rule; null in a void week
    is_winner: bool
    credited_from: ParticipantOut | None  # missed: picks-value $1 is credited in their pick
    vs_wheel: Literal["beat", "lost", "tied"] | None  # null: void, or no Wheel result


class WeeklyStandingsOut(BaseModel):
    week: WeekSummaryOut
    void: bool
    winners: list[ParticipantOut]
    missed: list[ParticipantOut]
    results: list[WeeklyResultOut]  # best effective return first
    wheel: WheelWeekOut  # a benchmark beside the results; never a winner

    @classmethod
    def of(cls, s: svc.WeeklyStandings) -> "WeeklyStandingsOut":
        rows = sorted(
            s.rows,
            key=lambda r: (
                -(r.result.effective_return_pct or Decimal(0)),
                r.result.missed,
                r.participant.id,
            ),
        )
        return cls(
            week=WeekSummaryOut.of(s.week),
            void=s.void,
            winners=[ParticipantOut.of(r.participant) for r in rows if r.result.is_winner],
            missed=[ParticipantOut.of(r.participant) for r in rows if r.result.missed],
            results=[
                WeeklyResultOut(
                    participant=ParticipantOut.of(r.participant),
                    ticker=r.ticker,
                    missed=r.result.missed,
                    start_price=r.result.start_price,
                    end_price=r.result.end_price,
                    return_pct=r.result.return_pct,
                    effective_return_pct=r.result.effective_return_pct,
                    is_winner=r.result.is_winner,
                    credited_from=ParticipantOut.of(r.credited_from) if r.credited_from else None,
                    vs_wheel=r.vs_wheel,
                )
                for r in rows
            ],
            wheel=WheelWeekOut.of(s.wheel),
        )


class StandingOut(BaseModel):
    rank: int  # 1 = first; tied players share a rank
    participant: ParticipantOut
    weeks: int  # non-void weeks counted
    sum_return: Decimal  # sum of weekly effective returns
    wins: int
    picks_value: Decimal  # value of $1 in each pick
    dollars_in: Decimal
    picks_gain: Decimal

    @classmethod
    def of(cls, ranked: Ranked, p: Participant) -> "StandingOut":
        m = ranked.metrics
        return cls(
            rank=ranked.rank,
            participant=ParticipantOut.of(p),
            weeks=m.weeks,
            sum_return=m.sum_return,
            wins=m.wins,
            picks_value=m.picks_value,
            dollars_in=m.dollars_in,
            picks_gain=m.picks_gain,
        )


class StandingsTableOut(BaseModel):
    weeks: list[WeekSummaryOut]  # weeks counted (final or void)
    weeks_not_final: list[WeekSummaryOut]  # weeks in scope still waiting for results
    valued_as_of: date | None  # the close picks value is measured at
    by_sum: list[StandingOut]  # sum of weekly %
    by_wins: list[StandingOut]  # weekly wins; tiebreak sum of %
    by_picks_value: list[StandingOut]  # value of $1 per pick

    @classmethod
    def of(cls, t: svc.Table) -> "StandingsTableOut":
        return cls(
            weeks=[WeekSummaryOut.of(w) for w in t.weeks],
            weeks_not_final=[WeekSummaryOut.of(w) for w in t.not_final],
            valued_as_of=t.valued_as_of,
            by_sum=[StandingOut.of(r, p) for r, p in t.by_sum],
            by_wins=[StandingOut.of(r, p) for r, p in t.by_wins],
            by_picks_value=[StandingOut.of(r, p) for r, p in t.by_picks_value],
        )


class MonthlyStandingsOut(StandingsTableOut):
    month: str


@router.get("/standings/weekly/{week_id}", response_model=WeeklyStandingsOut)
def weekly(week_id: int, session: SessionDep) -> WeeklyStandingsOut:
    """A finalized week: returns, winner(s), misses. 409 `week_not_final` before then."""
    return WeeklyStandingsOut.of(svc.weekly(session, week_id))


@router.get("/standings/monthly/{month}", response_model=MonthlyStandingsOut)
def monthly(month: str, session: SessionDep, now: NowDep) -> MonthlyStandingsOut:
    """All three metrics over the finalized weeks ending in `month` (YYYY-MM); picks value
    at the month's last close (the latest stored close while the month runs)."""
    table = svc.monthly(session, month, now)
    return MonthlyStandingsOut(month=month, **StandingsTableOut.of(table).model_dump())


@router.get("/standings/overall", response_model=StandingsTableOut)
def overall(session: SessionDep, now: NowDep) -> StandingsTableOut:
    """All three metrics over every finalized week; picks value at the latest stored close."""
    return StandingsTableOut.of(svc.overall(session, now))
