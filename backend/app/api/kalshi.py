"""The Kalshi section (context/KALSHI_PLAN.md K1): paper bets from a player's Kalshi trader.

- POST /kalshi/uploads: the trader sends its bets. Signs in with the upload application's
  Access service token (KX-D4), not as a player; mounted apart from the player routes.
- GET /kalshi/today: today's bets, earlier ones still waiting on a result, and when the
  last bet arrived.
- GET /kalshi/history: past bets by day.
- GET /kalshi/record: the record (K2): on-time uploaded bets by strategy and together,
  imported bets on their own line.

Money and chances are decimal strings, never floats, both ways. The game never reads any of
this.
"""

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationError,
)

from app.api.access import JWT_HEADER, AccessTokenError, ServiceTokenVerifier, upload_verifier_for
from app.api.deps import ACCESS_EMAIL_HEADER, NowDep, SessionDep, SettingsDep
from app.api.errors import ApiError
from app.api.schemas import ParticipantOut
from app.db import repositories as repo
from app.db.models import Participant
from app.domain.calendar import EASTERN, to_eastern
from app.services import kalshi as svc

log = logging.getLogger(__name__)

router = APIRouter(tags=["kalshi"])  # player routes
upload_router = APIRouter(tags=["kalshi"])  # the trader's route, its own sign-in

# `history?before=` must be a real day near the section's life; 0001-01-01 minus a few days
# isn't a date at all (Cole, 2026-12-28).
EARLIEST_DAY = date(2026, 1, 1)
LATEST_DAY = date(2100, 1, 1)

MAX_BODY = 64 * 1024  # bytes (Cole's K1 check: FastAPI and uvicorn set no limit)
MAX_BETS = 100

# --- the upload's sign-in (KX-D4, KX-D5) ---------------------------------------------------


def get_upload_verifier(settings: SettingsDep) -> ServiceTokenVerifier | None:
    """The upload application's token checker, or None when uploads aren't set up. Tests
    override this to use their own signing key."""
    if not settings.kalshi_upload_configured:
        return None
    return upload_verifier_for(
        settings.cf_access_team_domain.strip(), settings.cf_access_upload_aud.strip()
    )


def not_configured() -> ApiError:
    return ApiError(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "kalshi_upload_not_configured",
        "Kalshi uploads aren't set up on this server.",
    )


def kalshi_uploader(
    session: SessionDep,
    settings: SettingsDep,
    verifier: Annotated[ServiceTokenVerifier | None, Depends(get_upload_verifier)],
    access_jwt: Annotated[str | None, Header(alias=JWT_HEADER)] = None,
    access_email: Annotated[str | None, Header(alias=ACCESS_EMAIL_HEADER)] = None,
) -> Participant:
    """Whose trader is uploading.

    Uploads set up: only a service token signed for the upload application, whose client ID
    is a configured player's. In prod, or wherever player sign-in uses Access, without the
    upload settings: 503, never the dev sign-in. Local dev without Access: the email header
    or DEV_USER_EMAIL, like the rest of the api.
    """
    if verifier is not None:
        token = (access_jwt or "").strip()
        if not token:
            raise ApiError(status.HTTP_401_UNAUTHORIZED, "not_signed_in", "Send the upload token.")
        try:
            ids = verifier.client_ids(token)
        except AccessTokenError as exc:
            log.warning("refused a Kalshi upload token: %s", exc)
            raise ApiError(
                status.HTTP_401_UNAUTHORIZED,
                "invalid_upload_token",
                "The upload token couldn't be verified.",
            ) from None
        clients = settings.kalshi_upload_clients
        names = {clients[i] for i in ids if i in clients}
        if len(names) != 1:
            raise ApiError(
                status.HTTP_403_FORBIDDEN,
                "unknown_uploader",
                "This upload token isn't linked to a player.",
            )
        name = names.pop()
        player = next((p for p in repo.list_participants(session) if p.name == name), None)
    elif settings.env == "prod" or settings.access_jwt_configured:
        raise not_configured()
    else:
        email = (access_email or "").strip() or (settings.dev_user_email or "").strip()
        if not email:
            raise ApiError(status.HTTP_401_UNAUTHORIZED, "not_signed_in", "Sign in through Access.")
        player = repo.get_participant_by_email(session, email)
    if player is None or not player.active:
        raise ApiError(status.HTTP_403_FORBIDDEN, "unknown_player", "Not a jongstocken player.")
    return player


async def upload_body(request: Request) -> bytes:
    """The request body, refused past MAX_BODY without reading the rest."""
    length = request.headers.get("content-length")
    if length is not None and (not length.isdigit() or int(length) > MAX_BODY):
        raise _too_large()
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise _too_large()
    return bytes(body)


def _too_large() -> ApiError:
    return ApiError(
        status.HTTP_413_CONTENT_TOO_LARGE,
        "too_large",
        f"Send at most {MAX_BODY // 1024} KB and {MAX_BETS} bets at a time.",
    )


# --- upload --------------------------------------------------------------------------------

# The request model checks only the shape: field names, types and lengths. Values (number
# formats and bounds, the market, the times) are checked bet by bet in services/kalshi.py,
# so one bad bet never costs the others (Cole, 2026-12-28).
Decimal4 = Annotated[StrictStr, StringConstraints(max_length=32)]


class BetIn(BaseModel):
    """One paper bet. Money and chances are strings, so no cent is lost to floats."""

    model_config = ConfigDict(extra="forbid")

    game: str = Field(min_length=1, max_length=20, examples=["LAL@BOS"])
    starts_at: AwareDatetime = Field(description="Scheduled tipoff, with its time zone")
    strategy: Literal["moneyline", "props"]
    bet: str = Field(min_length=1, max_length=200, examples=["Example Player (BOS) 20+ points"])
    player: str | None = Field(default=None, min_length=1, max_length=100)
    market: str = Field(
        min_length=1, max_length=80, examples=["KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20"]
    )
    side: Literal["yes", "no"]
    price: Decimal4 = Field(examples=["0.5000"], description="Dollars per contract")
    chance: Decimal4 = Field(examples=["0.5300"], description="The model's chance it wins")
    contracts: StrictInt
    cost: Decimal4 = Field(examples=["1.5525"], description="Dollars, fee included")
    picked_at: AwareDatetime


class UploadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    picks: list[BetIn] = Field(max_length=MAX_BETS)


class BetResultOut(BaseModel):
    market: str
    outcome: Literal["saved", "already_had", "refused"]
    code: str | None  # why it was refused
    message: str | None


class UploadOut(BaseModel):
    saved: int
    already_had: int
    refused: int
    results: list[BetResultOut]  # one per bet sent, in order


def _parse(body: bytes) -> UploadIn:
    try:
        return UploadIn.model_validate_json(body)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None


@upload_router.post("/kalshi/uploads", response_model=UploadOut)
def post_upload(
    uploader: Annotated[Participant, Depends(kalshi_uploader)],
    body: Annotated[bytes, Depends(upload_body)],
    session: SessionDep,
    now: NowDep,
) -> UploadOut:
    """Save the trader's bets. Each bet is answered on its own: `saved`, `already_had` (sent
    before, unchanged), or `refused` with a code: `impossible_value`, `unknown_market`,
    `game_started`, `pick_conflict`, `game_mismatch`, `starts_too_far`, `picked_in_future`,
    `picked_after_start`. An empty list saves nothing (a connection test).

    Whole-request errors: 401 `not_signed_in`, `invalid_upload_token`; 403
    `unknown_uploader`; 413 `too_large`; 422 `invalid_request` (floats, missing or unknown
    fields); 503 `kalshi_upload_not_configured`."""
    data = _parse(body)
    bets = [
        svc.SentBet(
            game=b.game,
            starts_at=b.starts_at,
            strategy=b.strategy,
            bet=b.bet,
            player=b.player,
            market=b.market,
            side=b.side,
            price=b.price,
            chance=b.chance,
            contracts=b.contracts,
            cost=b.cost,
            picked_at=b.picked_at,
        )
        for b in data.picks
    ]
    result = svc.upload(session, uploader, bets, now)
    session.commit()
    return UploadOut(
        saved=result.count("saved"),
        already_had=result.count("already_had"),
        refused=result.count("refused"),
        results=[
            BetResultOut(market=r.market, outcome=r.outcome, code=r.code, message=r.message)
            for r in result.results
        ],
    )


# --- reading -------------------------------------------------------------------------------


class KalshiBetOut(BaseModel):
    id: int
    participant: ParticipantOut
    game: str
    starts_at: datetime
    strategy: Literal["moneyline", "props"]
    bet: str
    nba_player: str | None
    market: str
    side: Literal["yes", "no"]
    price: Decimal
    chance: Decimal
    contracts: int
    cost: Decimal
    picked_at: datetime
    received_at: datetime
    status: svc.Status  # upcoming, awaiting_result, won, lost, settled_partway
    timing: svc.Timing  # on_time, late, unchecked (tipoff not checked yet), imported
    settled_value: Decimal | None  # one YES contract, once settled ("Settled at 50¢")
    payout: Decimal | None  # once settled
    profit: Decimal | None

    @classmethod
    def of(cls, v: svc.BetView, players: dict[int, Participant]) -> "KalshiBetOut":
        p = v.pick
        return cls(
            id=p.id,
            participant=ParticipantOut.of(players[p.participant_id]),
            game=p.game,
            starts_at=to_eastern(p.starts_at),
            strategy=p.strategy,  # type: ignore[arg-type]
            bet=p.bet,
            nba_player=p.nba_player,
            market=p.market,
            side=p.side,  # type: ignore[arg-type]
            price=p.price,
            chance=p.chance,
            contracts=p.contracts,
            cost=p.cost,
            picked_at=to_eastern(p.picked_at),
            received_at=to_eastern(p.received_at),
            status=v.status,
            timing=v.timing,
            settled_value=v.settled_value,
            payout=v.payout,
            profit=v.profit,
        )


def _players(session) -> dict[int, Participant]:
    return {p.id: p for p in repo.list_participants(session, active_only=False)}


class TodayOut(BaseModel):
    day: date  # today in New York
    last_bet_received_at: datetime | None  # shown as "Last bet received"; imports don't count
    bets: list[KalshiBetOut]


@router.get("/kalshi/today", response_model=TodayOut)
def today(session: SessionDep, now: NowDep) -> TodayOut:
    """Today's bets (by tipoff, New York time), after earlier bets still waiting on a
    result."""
    t = svc.tonight(session, now)
    players = _players(session)
    return TodayOut(
        day=t.day,
        last_bet_received_at=(
            to_eastern(t.last_bet_received_at) if t.last_bet_received_at else None
        ),
        bets=[KalshiBetOut.of(v, players) for v in t.bets],
    )


class DayOut(BaseModel):
    day: date
    bets: list[KalshiBetOut]


class HistoryOut(BaseModel):
    days: list[DayOut]  # newest first; days without bets are left out
    next_before: date  # pass as `before` for the page after this one


@router.get("/kalshi/history", response_model=HistoryOut)
def history(
    session: SessionDep,
    now: NowDep,
    before: Annotated[
        date | None,
        Query(description="Days before this date", ge=EARLIEST_DAY, le=LATEST_DAY),
    ] = None,
    days: Annotated[int, Query(ge=1, le=31)] = 14,
) -> HistoryOut:
    """Past bets by day, newest first."""
    end = before or now.astimezone(EASTERN).date()
    players = _players(session)
    found = svc.history(session, now, end, days)
    return HistoryOut(
        days=[DayOut(day=d.day, bets=[KalshiBetOut.of(v, players) for v in d.bets]) for d in found],
        next_before=end - timedelta(days=days),
    )


class LineOut(BaseModel):
    """Settled bets only, except `pending` (on-time bets still waiting on a result)."""

    bets: int
    won: int
    lost: int
    settled_partway: int  # KX-D16: counted in profit and loss, not in won or lost
    money_in: Decimal  # paper dollars, fees included
    profit: Decimal
    return_on_cost: Decimal | None  # profit / money_in, e.g. 0.0512; None before a result
    pending: int

    @classmethod
    def of(cls, line) -> "LineOut":
        return cls(
            bets=line.bets,
            won=line.won,
            lost=line.lost,
            settled_partway=line.settled_partway,
            money_in=line.money_in,
            profit=line.profit,
            return_on_cost=line.return_on_cost,
            pending=line.pending,
        )


class RecordOut(BaseModel):
    moneyline: LineOut
    props: LineOut
    total: LineOut  # moneyline and props together
    imported: LineOut  # KX-D14: never part of the lines above
    left_out_late: int  # received after the NBA's scheduled start (KX-D7)
    left_out_unchecked: int  # NBA start not read yet, tonight's bets included until tipoff
    last_bet_received_at: datetime | None


@router.get("/kalshi/record", response_model=RecordOut)
def record(session: SessionDep) -> RecordOut:
    """The paper record. Only uploaded bets received before the NBA's scheduled start count;
    imported bets are summed on their own line; late and unchecked bets are counted apart."""
    r = svc.record(session)
    last = repo.last_kalshi_bet_received(session)
    return RecordOut(
        moneyline=LineOut.of(r.moneyline),
        props=LineOut.of(r.props),
        total=LineOut.of(r.total),
        imported=LineOut.of(r.imported),
        left_out_late=r.late,
        left_out_unchecked=r.unchecked,
        last_bet_received_at=to_eastern(last) if last else None,
    )
