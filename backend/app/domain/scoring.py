"""Weekly scoring (context/PLAN.md, "Scoring"). Pure: no database, network, clock or env.

A pick's weekly return:

    r = C_end × Π s_d (d = start+1 .. end) / O_start − 1

O_start is the raw open on the week's first trading day, C_end the raw close on its last,
s_d Tiingo's split factor for each later trading day (1 on most days). Dividends are ignored.
A stock that stops trading mid-week ends its week at its last close.

Returns are fractions (0.05 = +5%), rounded to 8 places as stored (NUMERIC(12,8)); winners
are decided on the rounded value, so a recompute from stored results always agrees.

The tie rule and missed-pick penalty live in their own files (tie_rule.py,
missed_pick_rule.py) so either can be swapped in one place.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.missed_pick_rule import missed_pick_penalty
from app.domain.tie_rule import week_winners

RETURN_PLACES = Decimal("0.00000001")


@dataclass(frozen=True)
class Bar:
    """One stored trading day: raw open and close, split factor (1 on most days)."""

    trade_date: date
    open: Decimal
    close: Decimal
    split_factor: Decimal = Decimal(1)


class MissingPriceError(ValueError):
    """A trading day the calculation needs has no stored price yet."""

    def __init__(self, day: date):
        super().__init__(f"no price stored for {day}")
        self.day = day


class StoppedBeforeWeekError(ValueError):
    """The stock stopped trading before the week started (the picker must pick again)."""


def round_return(r: Decimal) -> Decimal:
    return r.quantize(RETURN_PLACES, ROUND_HALF_UP)


def growth(bars: Mapping[date, Bar], days: Sequence[date], buy_price: Decimal) -> Decimal:
    """What $1 bought at `buy_price` at the open of days[0] is worth at the close of days[-1],
    adjusted for splits after the first day. Needs a bar for every day (else the split
    product could silently miss a split). Not rounded."""
    if not days:
        raise ValueError("no trading days")
    for d in days:
        if d not in bars:
            raise MissingPriceError(d)
    value = bars[days[-1]].close
    for d in days[1:]:
        value *= bars[d].split_factor
    return value / buy_price


@dataclass(frozen=True)
class PickReturn:
    start_price: Decimal  # raw open on the first trading day
    end_price: Decimal  # raw close on the last trading day held
    return_pct: Decimal  # r, rounded to 8 places
    end_date: date  # the week's last trading day, or the last day the stock traded


def pick_return(
    bars: Mapping[date, Bar],
    week_days: Sequence[date],
    last_trade_date: date | None = None,
) -> PickReturn:
    """One pick's return for a week. `week_days` are the week's trading days;
    `last_trade_date` is set once the stock is marked as stopped trading."""
    days = [d for d in week_days if last_trade_date is None or d <= last_trade_date]
    if not days:
        raise StoppedBeforeWeekError(f"stopped trading on {last_trade_date}, before the week")
    if days[0] not in bars:
        raise MissingPriceError(days[0])
    start = bars[days[0]].open
    r = growth(bars, days, start) - 1
    return PickReturn(
        start_price=start,
        end_price=bars[days[-1]].close,
        return_pct=round_return(r),
        end_date=days[-1],
    )


@dataclass(frozen=True)
class WeekScore:
    participant_id: int
    pick: PickReturn | None  # None = missed
    effective_return_pct: Decimal | None  # after the missed-pick rule; None in a void week
    is_winner: bool
    # For a missed pick: whose pick they are credited with ($1 in it, picks-value metric).
    credited_from: int | None = None

    @property
    def missed(self) -> bool:
        return self.pick is None


@dataclass(frozen=True)
class WeekScoring:
    void: bool  # nobody picked
    scores: tuple[WeekScore, ...]  # ordered by participant id

    def winners(self) -> frozenset[int]:
        return frozenset(s.participant_id for s in self.scores if s.is_winner)


def score_week(participant_ids: Iterable[int], picks: Mapping[int, PickReturn]) -> WeekScoring:
    """Score one week. `participant_ids` are the players expected to pick; anyone in
    `picks` is scored too. A player without a pick missed."""
    everyone = sorted(set(participant_ids) | set(picks))
    submitted = {pid: p.return_pct for pid, p in picks.items()}
    penalty = missed_pick_penalty(submitted)
    if penalty is None:
        return WeekScoring(
            void=True,
            scores=tuple(WeekScore(pid, None, None, False) for pid in everyone),
        )

    effective = {pid: submitted.get(pid, penalty.effective_return) for pid in everyone}
    contenders = {
        pid: r for pid, r in effective.items() if pid in submitted or penalty.missed_can_win
    }
    winners = week_winners(contenders)
    return WeekScoring(
        void=False,
        scores=tuple(
            WeekScore(
                participant_id=pid,
                pick=picks.get(pid),
                effective_return_pct=effective[pid],
                is_winner=pid in winners,
                credited_from=None if pid in submitted else penalty.credited_from,
            )
            for pid in everyone
        ),
    )
