"""The Wildcard (context/WILDCARD_PLAN.md WC2): an optional side game beside the weekly pick.

- PUT /weeks/{week_id}/wildcard/{participant_id}: submit or change your Wildcard stock and
  wager.
- GET /wildcard/check?ticker=: does a stock fit the rule of the week taking picks.
- GET /wildcard/season/{year}: the season's Wildcard table and Regular points table (never
  added together), with a week-by-week breakdown.

Returns and dollars are decimal strings (never floats). Standings never use any of this.
"""

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.deps import NowDep, PlayerDep, SessionDep
from app.api.research import ResearchDep
from app.api.schemas import (
    ParticipantOut,
    SeenOut,
    WeekSummaryOut,
    WildcardPickOut,
    WildcardRuleOut,
)
from app.domain.calendar import to_eastern
from app.services import wildcard_board as board
from app.services import wildcard_picks as picks
from app.services.weeks import get_week

router = APIRouter(tags=["wildcard"])


class WildcardIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=30, examples=["AAPL", "BRK.B"])
    wager: int = Field(examples=[3], description="Whole points from 0 to 5")


@router.put("/weeks/{week_id}/wildcard/{participant_id}", response_model=WildcardPickOut)
def put_wildcard(
    week_id: int,
    participant_id: int,
    body: WildcardIn,
    session: SessionDep,
    player: PlayerDep,
    research: ResearchDep,
    now: NowDep,
) -> WildcardPickOut:
    """Your own Wildcard only, until the lock, once the rule is drawn and you have a
    regular pick. 422 `wildcard_rule_not_met` (with what was seen), `invalid_wager`,
    `wildcard_unverifiable`; 409 `ticker_taken`, `wildcard_not_drawn`,
    `regular_pick_required`, `pick_locked`; 503 `wildcard_check_unavailable`."""
    pick = picks.submit_wildcard(
        session,
        research,
        week_id=week_id,
        participant_id=participant_id,
        player=player,
        raw_ticker=body.ticker,
        wager=body.wager,
        now=now,
    )
    session.commit()
    week = board.wildcard_week(session, get_week(session, week_id))
    view = next(p for p in week.picks if p.participant.id == pick.participant_id)
    return WildcardPickOut(**WildcardPickOut.fields(view))


class CheckOut(BaseModel):
    week: WeekSummaryOut  # the week taking picks
    rule: WildcardRuleOut
    ticker: str
    fits: bool
    reason: str | None  # why it doesn't fit, with what was seen
    seen: SeenOut | None  # Finnhub's facts (sector and market-cap rules)
    taken_by: ParticipantOut | None  # already someone's Wildcard this week


@router.get("/wildcard/check", response_model=CheckOut)
def check(
    session: SessionDep,
    research: ResearchDep,
    now: NowDep,
    ticker: str = Query(min_length=1, max_length=30),
) -> CheckOut:
    """Does a stock fit the rule of the week taking picks (for the picker). Calls Finnhub
    (cached) only for sector and market-cap rules. 409 `wildcard_not_drawn`; 422
    `invalid_ticker`, `ticker_not_allowed`, `wildcard_unverifiable`; 503
    `wildcard_check_unavailable`."""
    v = picks.check_current(session, research, ticker, now)
    rule = board.wildcard_week(session, v.week).rule
    assert rule is not None
    return CheckOut(
        week=WeekSummaryOut.of(v.week),
        rule=WildcardRuleOut(
            kind=rule.kind,  # type: ignore[arg-type]
            label=rule.label,
            params=dict(rule.params),
            drawn_at=to_eastern(rule.drawn_at),
        ),
        ticker=v.fit.ticker,
        fits=v.fit.fits,
        reason=v.fit.reason,
        seen=SeenOut.of(v.fit.seen),
        taken_by=ParticipantOut.of(v.taken_by) if v.taken_by else None,
    )


class WildcardRowOut(BaseModel):
    participant: ParticipantOut
    rank: int  # ties share a rank
    points: int
    entries: int  # weeks entered (with a score)
    wins: int  # weeks placed 1st with at least 2 entrants
    wagered: int  # points wagered over those weeks


class RegularRowOut(BaseModel):
    participant: ParticipantOut
    rank: int
    points: int  # +5 / +3 / +1 by place, a missed pick 0
    wins: int
    weeks: int  # non-void weeks


class SeasonPlayerWeekOut(BaseModel):
    participant: ParticipantOut
    regular_points: int | None  # null in a void week
    wildcard_points: int | None  # null without a scored Wildcard that week
    wager: int | None
    entered: bool


class SeasonWeekOut(BaseModel):
    week: WeekSummaryOut
    rule: str | None  # the Wildcard's label, if one was drawn
    wildcard_status: Literal["not_drawn", "scoring", "scored"]
    players: list[SeasonPlayerWeekOut]


class SeasonOut(BaseModel):
    year: int
    seasons: list[int]  # years with weeks, for a season switcher
    wildcard: list[WildcardRowOut]  # best first
    regular: list[RegularRowOut]  # best first; never added to the Wildcard's points
    weeks: list[SeasonWeekOut]  # finalized weeks, oldest first
    pending: list[WeekSummaryOut]  # final weeks whose Wildcard isn't scored yet

    @classmethod
    def of(cls, v: board.SeasonView) -> "SeasonOut":
        who = v.participants
        return cls(
            year=v.year,
            seasons=v.seasons,
            wildcard=[
                WildcardRowOut(
                    participant=ParticipantOut.of(who[r.participant_id]),
                    rank=r.rank,
                    points=r.points,
                    entries=r.entries,
                    wins=r.wins,
                    wagered=r.wagered,
                )
                for r in v.wildcard
            ],
            regular=[
                RegularRowOut(
                    participant=ParticipantOut.of(who[r.participant_id]),
                    rank=r.rank,
                    points=r.points,
                    wins=r.wins,
                    weeks=r.weeks,
                )
                for r in v.regular
            ],
            weeks=[
                SeasonWeekOut(
                    week=WeekSummaryOut.of(w.week),
                    rule=w.rule,
                    wildcard_status=w.wildcard_status,  # type: ignore[arg-type]
                    players=[
                        SeasonPlayerWeekOut(
                            participant=ParticipantOut.of(p.participant),
                            regular_points=p.regular_points,
                            wildcard_points=p.wildcard_points,
                            wager=p.wager,
                            entered=p.entered,
                        )
                        for p in w.players
                    ],
                )
                for w in v.weeks
            ],
            pending=[WeekSummaryOut.of(w) for w in v.pending],
        )


@router.get("/wildcard/season/{year}", response_model=SeasonOut)
def season(year: int, session: SessionDep) -> SeasonOut:
    """A calendar year's Wildcard table and Regular points table, by the year each week
    ends in. Ties share a rank. 422 `invalid_season`."""
    return SeasonOut.of(board.season(session, year))
