"""GET /wheel/scoreboard, GET /wheel/portfolio: the Wheel, a random-stock benchmark
(context/WHEEL_PLAN.md). Returns and dollars are decimal strings (never floats).
GET /wheel/pull, GET /wheel/reel: the Wheel page's slot machine (W4), just for fun."""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel

from app.api.deps import NowDep, SessionDep
from app.api.portfolios import LegOut
from app.api.schemas import ParticipantOut, WeekSummaryOut
from app.services import wheel_board as svc
from app.services import wheel_machine

router = APIRouter(tags=["wheel"])


class VersusOut(BaseModel):
    participant: ParticipantOut
    weeks: int  # weeks compared
    beat: int
    lost: int
    tied: int
    sum_return: Decimal  # the player's effective weekly returns over those weeks
    wheel_sum_return: Decimal  # the Wheel's over the same weeks
    edge: Decimal  # sum_return − wheel_sum_return


class NotComparedOut(BaseModel):
    week: WeekSummaryOut
    reason: Literal["void", "no_spin", "sat_out", "not_scored"]


class ScoreboardOut(BaseModel):
    scope: str  # "overall" or YYYY-MM
    weeks: list[WeekSummaryOut]  # weeks compared, oldest first
    not_compared: list[NotComparedOut]  # finalized weeks in scope without a comparison
    wheel_sum_return: Decimal  # the Wheel's weekly returns over the weeks compared
    weeks_any_beat: int  # weeks at least one player beat the Wheel
    weeks_wheel_beat_all: int  # weeks the Wheel beat every player
    players: list[VersusOut]  # biggest edge first

    @classmethod
    def of(cls, v: svc.ScoreboardView) -> "ScoreboardOut":
        return cls(
            scope=v.scope,
            weeks=[WeekSummaryOut.of(w) for w in v.weeks],
            not_compared=[
                NotComparedOut(week=WeekSummaryOut.of(w), reason=why)  # type: ignore[arg-type]
                for w, why in v.not_compared
            ],
            wheel_sum_return=v.board.wheel_sum_return,
            weeks_any_beat=v.board.any_beat,
            weeks_wheel_beat_all=v.board.beat_all,
            players=[
                VersusOut(
                    participant=ParticipantOut.of(v.participants[r.participant_id]),
                    weeks=r.weeks,
                    beat=r.beat,
                    lost=r.lost,
                    tied=r.tied,
                    sum_return=r.sum_return,
                    wheel_sum_return=r.wheel_sum_return,
                    edge=r.edge,
                )
                for r in v.board.ranked()
            ],
        )


@router.get("/wheel/scoreboard", response_model=ScoreboardOut)
def scoreboard(
    session: SessionDep,
    scope: str = Query("overall", description="'overall' or a month, YYYY-MM"),
) -> ScoreboardOut:
    """Each player's record against the Wheel: weeks beat, lost and tied, and how far ahead
    of it in summed weekly %. Compares effective returns (a missed pick's penalty included)
    over finalized weeks with a Wheel result. 422 `invalid_scope` for a bad scope."""
    return ScoreboardOut.of(svc.wheel_scoreboard(session, scope))


class WheelHoldingOut(BaseModel):
    week_id: int
    picked_ticker: str  # the stock it landed on, as drawn
    status: Literal["held", "cash"]  # cash: the stock stopped trading
    holding: LegOut
    cost: Decimal
    value: Decimal
    gain: Decimal


class WheelPendingOut(BaseModel):
    week_id: int
    ticker: str
    bought_on: date


class WheelPortfolioOut(BaseModel):
    valued_as_of: date | None
    dollars_in: Decimal
    value: Decimal
    gain: Decimal
    cash: Decimal
    positions: list[WheelHoldingOut]  # oldest week first
    not_yet_priced: list[WheelPendingOut]  # bought after valued_as_of; not in the totals

    @classmethod
    def of(cls, v: svc.WheelPortfolio) -> "WheelPortfolioOut":
        return cls(
            valued_as_of=v.as_of,
            dollars_in=v.dollars_in,
            value=v.value,
            gain=v.gain,
            cash=v.cash,
            positions=[
                WheelHoldingOut(
                    week_id=h.position.week.id,
                    picked_ticker=h.position.leg.security.ticker,
                    status=h.status,  # type: ignore[arg-type]
                    holding=LegOut.of(h.position.leg),
                    cost=h.cost,
                    value=h.value,
                    gain=h.gain,
                )
                for h in v.holdings
            ],
            not_yet_priced=[
                WheelPendingOut(week_id=p.week.id, ticker=p.leg.ticker, bought_on=p.bought_on)
                for p in v.not_yet_priced
            ],
        )


@router.get("/wheel/portfolio", response_model=WheelPortfolioOut)
def portfolio(session: SessionDep, now: NowDep) -> WheelPortfolioOut:
    """$1 in every stock the Wheel landed on, held forever (a stock that stopped trading is
    cash at its last close). Never part of the shared portfolio."""
    return WheelPortfolioOut.of(svc.wheel_portfolio(session, now))


# --- the slot machine (W4): display only, never stored, no provider calls ---------------------

NO_STORE = "no-store"  # every answer is a fresh draw


class PullOut(BaseModel):
    ticker: str
    name: str | None
    exchange: str
    pool_size: int  # stocks it could have landed on
    taken_by: ParticipantOut | None  # already picked for the week taking picks


@router.get("/wheel/pull", response_model=PullOut)
def pull(session: SessionDep, now: NowDep, response: Response) -> PullOut:
    """A random stock, just for fun: any stock the players can pick, all equally likely. It
    changes nothing in the game. 409 `empty_pool` when there are no stocks yet."""
    response.headers["Cache-Control"] = NO_STORE
    p = wheel_machine.pull(session, now)
    return PullOut(
        ticker=p.security.ticker,
        name=p.security.name,
        exchange=p.security.exchange,
        pool_size=p.pool_size,
        taken_by=ParticipantOut.of(p.taken_by) if p.taken_by else None,
    )


class ReelOut(BaseModel):
    pool_size: int
    tickers: list[str]  # distinct, random order


@router.get("/wheel/reel", response_model=ReelOut)
def reel(
    session: SessionDep,
    response: Response,
    n: int = Query(40, ge=1, le=wheel_machine.REEL_MAX),
) -> ReelOut:
    """A few random tickers from the pool, to show on the reels while they spin."""
    response.headers["Cache-Control"] = NO_STORE
    r = wheel_machine.reel(session, n)
    return ReelOut(pool_size=r.pool_size, tickers=r.tickers)
