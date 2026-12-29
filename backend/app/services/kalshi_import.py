"""The one-time import of a player's earlier paper bets (context/KALSHI_PLAN.md KX-D14, K2),
run by Cole on the server: `python -m app.cli kalshi-import FILE --player jon [--check]`.

The file holds the same fields as an upload: {"picks": [{"game": ..., "starts_at": ...}]}.

- All or nothing: every row is checked first, and one problem saves nothing.
- Running it twice adds nothing: a bet already saved the same way is skipped; one saved
  differently is a problem.
- `--check` lists what would be added and saves nothing.
- Each row gets the upload's number, text and ticker checks (KX-D13, KX-D15), and the
  import's own date limits instead of the upload's 7 days around now: a tipoff from
  2026-12-19 and before the first bet received through the upload address, a game that has
  started, and picked within 3 days before its tipoff. The bounds are checked before any
  date maths.
- It runs only once at least one bet has been uploaded, so imports and uploads can't
  overlap.

Imported bets are tagged "Imported" and summed on their own line, never in the main record.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Literal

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
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import KalshiPick, Participant
from app.domain.calendar import EASTERN
from app.services import kalshi as svc
from app.services.errors import InvalidInputError, NotFoundError

IMPORT_FROM = datetime(2026, 12, 19, tzinfo=EASTERN)
MAX_ROWS = 5000

Text32 = Annotated[StrictStr, StringConstraints(max_length=32)]


class _Row(BaseModel):
    """One row: the upload's fields and types (app/api/kalshi.py BetIn)."""

    model_config = ConfigDict(extra="forbid")

    game: str = Field(min_length=1, max_length=20)
    starts_at: AwareDatetime
    strategy: Literal["moneyline", "props"]
    bet: str = Field(min_length=1, max_length=200)
    player: str | None = Field(default=None, min_length=1, max_length=100)
    market: str = Field(min_length=1, max_length=80)
    side: Literal["yes", "no"]
    price: Text32
    chance: Text32
    contracts: StrictInt
    cost: Text32
    picked_at: AwareDatetime


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid")

    picks: list[_Row] = Field(max_length=MAX_ROWS)


def read_file(text: str) -> list[svc.SentBet]:
    """The file's rows, or InvalidInputError naming what's wrong with its shape."""
    try:
        data = _File.model_validate_json(text)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise InvalidInputError(
            "invalid_import_file", f"{where}: {first['msg']} ({exc.error_count()} problem(s))"
        ) from None
    return [svc.SentBet(**row.model_dump()) for row in data.picks]


@dataclass
class ImportRun:
    new: list[svc.BetIn] = field(default_factory=list)
    already_had: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    saved: bool = False


def import_bets(
    session: Session, player: Participant, sent: Sequence[svc.SentBet], now: datetime, *, save: bool
) -> ImportRun:
    """Check every row, then save the new ones if `save` and nothing is wrong."""
    run = ImportRun()
    cutoff = repo.first_kalshi_upload(session)
    if cutoff is None:
        run.problems.append(
            "no bet has arrived through the upload address yet: run the import after the "
            "first night of uploads (KX-D14)"
        )
        return run
    ok: list[tuple[int, svc.BetIn]] = []
    seen: set[str] = set()
    for i, s in enumerate(sent, 1):
        why = _date_problem(s, cutoff, now)
        bet = None
        if why is None:
            decoded = svc.decode(s)
            if isinstance(decoded, tuple):
                why = f"{decoded[0]}: {decoded[1]}"
            else:
                bet = decoded
                problem = svc.value_problem(bet)
                if problem:
                    why = f"{problem[0]}: {problem[1]}"
        if why is None and s.market in seen:
            why = "the same market is in the file twice"
        seen.add(s.market)
        if why is not None or bet is None:
            run.problems.append(f"row {i} ({s.market}): {why}")
            continue
        ok.append((i, bet))
    if ok:
        _against_saved(session, player, ok, run)
    if not run.problems and save and run.new:
        for bet in run.new:
            session.add(_row(player, bet, now))
        session.flush()
        run.saved = True
    return run


def _date_problem(s: svc.SentBet, cutoff: datetime, now: datetime) -> str | None:
    """Plain comparisons only until the tipoff is known to be in range."""
    if not IMPORT_FROM <= s.starts_at < cutoff:
        return (
            f"the tipoff must be from {IMPORT_FROM.date().isoformat()} and before the first "
            f"upload ({cutoff.astimezone(EASTERN).isoformat()})"
        )
    if s.starts_at > now:
        return "the game hasn't started"
    if not s.starts_at - svc.FURTHEST_START <= s.picked_at < s.starts_at:
        return "picked_at must be within 3 days before the tipoff"
    return None


def _against_saved(
    session: Session, player: Participant, ok: list[tuple[int, svc.BetIn]], run: ImportRun
) -> None:
    """Repeats, conflicts and tipoffs that disagree with bets already saved or earlier rows."""
    starts = [b.starts_at for _, b in ok]
    first: dict[str, datetime] = {}
    around = svc.repo_picks_around(session, player.id, min(starts), max(starts))
    for p in sorted(around, key=lambda p: (p.received_at, p.id)):
        first.setdefault(svc.event_key(p.market), p.starts_at)
    for i, bet in ok:
        stored = repo.get_kalshi_pick(session, player.id, bet.market)
        if stored is not None:
            if svc.same_bet(stored, bet):
                run.already_had.append(bet.market)
            else:
                run.problems.append(
                    f"row {i} ({bet.market}): pick_conflict: a different bet on this market "
                    "is already saved"
                )
            continue
        problem = svc.tipoff_problem(bet, first)
        if problem:
            run.problems.append(f"row {i} ({bet.market}): game_mismatch: {problem}")
            continue
        first.setdefault(svc.event_key(bet.market), bet.starts_at)
        run.new.append(bet)


def _row(player: Participant, bet: svc.BetIn, now: datetime) -> KalshiPick:
    return KalshiPick(
        participant_id=player.id,
        game=bet.game,
        starts_at=bet.starts_at,
        strategy=bet.strategy,
        bet=bet.bet,
        nba_player=bet.player,
        market=bet.market,
        side=bet.side,
        price=bet.price,
        chance=bet.chance,
        contracts=bet.contracts,
        cost=bet.cost,
        picked_at=bet.picked_at,
        received_at=now,
        imported=True,
    )


def player_named(session: Session, name: str) -> Participant:
    found = next(
        (p for p in repo.list_participants(session) if p.name.lower() == name.strip().lower()),
        None,
    )
    if found is None:
        raise NotFoundError("unknown_player", f"No active player named {name!r}.")
    return found
