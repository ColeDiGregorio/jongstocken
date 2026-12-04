"""Weekly returns and week scoring, with hand-checked numbers (phase 6 "Done when").

The week anchored on Tue 2026-12-08 trades Tue 8, Wed 9, Thu 10, Fri 11, Mon 14.
"""

import json
from datetime import date, timedelta
from decimal import Decimal as Dec
from pathlib import Path

import pytest

from app.domain.calendar import week_for_anchor
from app.domain.scoring import (
    Bar,
    MissingPriceError,
    PickReturn,
    StoppedBeforeWeekError,
    pick_return,
    score_week,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "tiingo"
WEEK = week_for_anchor(date(2026, 12, 8)).trading_days
TUE, WED, THU, FRI, MON = WEEK


def bars(open_: str, closes: dict[date, str], splits: dict[date, str] | None = None):
    """Bars for every day in WEEK: the first day's open is `open_`; each day's close is the
    latest given in `closes` (so a flat price needs one entry)."""
    out, close = {}, None
    for d in WEEK:
        close = closes.get(d, close)
        out[d] = Bar(
            d, Dec(open_) if d == TUE else Dec(close), Dec(close), Dec((splits or {}).get(d, 1))
        )
    return out


def recorded(name: str) -> dict[date, Bar]:
    rows = json.loads((FIXTURES / name).read_text(), parse_float=Dec)["json"]
    return {
        (d := date.fromisoformat(r["date"][:10])): Bar(d, r["open"], r["close"], r["splitFactor"])
        for r in rows
    }


# --- weekly return ------------------------------------------------------------------------

CASES = [
    # name, bars, last_trade_date, (start, end, r, end_date)
    ("gain", bars("100", {TUE: "101", MON: "105.5"}), None, ("100", "105.5", "0.05500000", MON)),
    ("loss", bars("80", {TUE: "72"}), None, ("80", "72", "-0.10000000", MON)),
    # 2-for-1 on Thursday: 110 × 2 / 200 − 1
    (
        "split week",
        bars("200", {TUE: "210", THU: "105", MON: "110"}, {THU: "2"}),
        None,
        ("200", "110", "0.10000000", MON),
    ),
    # A split on the first day is already in its open: not applied again.
    (
        "split on first day",
        bars("100", {TUE: "105"}, {TUE: "2"}),
        None,
        ("100", "105", "0.05000000", MON),
    ),
    # 1-for-10 reverse split (factor 0.1) on Wednesday: 21 × 0.1 / 2 − 1
    (
        "reverse split",
        bars("2", {TUE: "2", WED: "20", MON: "21"}, {WED: "0.1"}),
        None,
        ("2", "21", "0.05000000", MON),
    ),
    # 4 / 3 − 1 = 0.333…, 2 / 3 − 1 = −0.333…, 8 / 7 − 1 = 0.142857 142…
    ("thirds up", bars("3", {TUE: "4"}), None, ("3", "4", "0.33333333", MON)),
    ("thirds down", bars("3", {TUE: "2"}), None, ("3", "2", "-0.33333333", MON)),
    ("sevenths", bars("7", {TUE: "8"}), None, ("7", "8", "0.14285714", MON)),
    # 8.00000004 / 8 − 1 = 0.000000005: half rounds up
    ("half rounds up", bars("8", {TUE: "8.00000004"}), None, ("8", "8.00000004", "1E-8", MON)),
    # Stopped trading Thursday: Thursday's close ends the week; later bars are ignored
    # (Tiingo repeats the last close on the next day).
    (
        "stops trading mid-week",
        bars("40", {TUE: "44", THU: "50", FRI: "50", MON: "99"}),
        THU,
        ("40", "50", "0.25000000", THU),
    ),
    ("stops on first day", bars("10", {TUE: "9"}), TUE, ("10", "9", "-0.10000000", TUE)),
    (
        "split then stops",
        bars("100", {TUE: "100", WED: "60"}, {WED: "2"}),
        WED,
        ("100", "60", "0.20000000", WED),
    ),
]


@pytest.mark.parametrize(("name", "week_bars", "last_trade", "expected"), CASES)
def test_pick_return(name, week_bars, last_trade, expected):
    start, end, r, end_date = expected
    assert pick_return(week_bars, WEEK, last_trade) == PickReturn(
        Dec(start), Dec(end), Dec(r), end_date
    )


def test_real_nvda_split_week():
    """NVDA 10-for-1 effective Mon 2024-06-10 (recorded Tiingo bars). Holding Wed 06-05 open
    to Fri 06-14 close: 131.88 × 10 / 1183.71 − 1 = 1318.8 / 1183.71 − 1 = 0.11412424…"""
    nvda = recorded("daily_nvda_split.json")
    result = pick_return(nvda, sorted(nvda))
    assert (result.start_price, result.end_price) == (Dec("1183.71"), Dec("131.88"))
    assert result.return_pct == Dec("0.11412424")


def test_real_twtr_stops_trading_mid_week():
    """TWTR's last day was Thu 2022-10-27; Tiingo still has a stale Fri bar. Week of Tue
    10-25: 53.70 / 52.40 − 1 = 1.3 / 52.4 = 0.02480916…"""
    twtr = recorded("daily_twtr_last_days.json")
    week = week_for_anchor(date(2022, 10, 25)).trading_days
    result = pick_return(twtr, week, last_trade_date=date(2022, 10, 27))
    assert result == PickReturn(Dec("52.4"), Dec("53.7"), Dec("0.02480916"), date(2022, 10, 27))


def test_thanksgiving_week_uses_its_four_days():
    days = week_for_anchor(date(2026, 11, 24)).trading_days  # Tue, Wed, Fri (1 PM), Mon
    assert len(days) == 4
    b = {d: Bar(d, Dec("50"), Dec("50"), Dec(1)) for d in days}
    b[days[-1]] = Bar(days[-1], Dec("50"), Dec("51"), Dec(1))
    assert pick_return(b, days).return_pct == Dec("0.02")


def test_missing_day_is_an_error_not_a_skipped_split():
    b = bars("200", {TUE: "210", THU: "105", MON: "110"}, {THU: "2"})
    del b[THU]
    with pytest.raises(MissingPriceError) as e:
        pick_return(b, WEEK)
    assert e.value.day == THU


def test_missing_first_or_last_day():
    for day in (TUE, MON):
        b = bars("100", {TUE: "100"})
        del b[day]
        with pytest.raises(MissingPriceError):
            pick_return(b, WEEK)


def test_stopped_before_the_week():
    with pytest.raises(StoppedBeforeWeekError):
        pick_return(bars("10", {TUE: "10"}), WEEK, last_trade_date=TUE - timedelta(days=1))


# --- scoring a week -----------------------------------------------------------------------


def picks(**returns: str) -> dict[int, PickReturn]:
    """picks(p1="0.05") → participant 1 picked with r = 0.05."""
    return {int(k[1:]): PickReturn(Dec(1), Dec(1), Dec(r), MON) for k, r in returns.items()}


SCORE_CASES = [
    # name, submitted, {pid: (effective, winner, credited_from)}
    (
        "clear winner",
        picks(p1="0.05", p2="-0.02", p3="0.01"),
        {1: ("0.05", True, None), 2: ("-0.02", False, None), 3: ("0.01", False, None)},
    ),
    (
        "two tie for first: shared win",
        picks(p1="0.03", p2="0.03", p3="-0.01"),
        {1: ("0.03", True, None), 2: ("0.03", True, None), 3: ("-0.01", False, None)},
    ),
    (
        "all three tie",
        picks(p1="0", p2="0", p3="0"),
        {1: ("0", True, None), 2: ("0", True, None), 3: ("0", True, None)},
    ),
    (
        "missed gets the worst return",
        picks(p1="0.04", p2="-0.06"),
        {1: ("0.04", True, None), 2: ("-0.06", False, None), 3: ("-0.06", False, 2)},
    ),
    (
        "missed can't win even when the others tie",
        picks(p1="-0.02", p2="-0.02"),
        {1: ("-0.02", True, None), 2: ("-0.02", True, None), 3: ("-0.02", False, 1)},
    ),
    (
        "one pick: it wins, two missed get it",
        picks(p2="-0.10"),
        {1: ("-0.10", False, 2), 2: ("-0.10", True, None), 3: ("-0.10", False, 2)},
    ),
]


@pytest.mark.parametrize(("name", "submitted", "expected"), SCORE_CASES)
def test_score_week(name, submitted, expected):
    scoring = score_week([1, 2, 3], submitted)
    assert scoring.void is False
    got = {
        s.participant_id: (s.effective_return_pct, s.is_winner, s.credited_from)
        for s in scoring.scores
    }
    assert got == {pid: (Dec(r), w, c) for pid, (r, w, c) in expected.items()}
    for s in scoring.scores:
        assert s.missed == (s.participant_id not in submitted)
        assert s.pick == submitted.get(s.participant_id)


def test_all_missed_is_void():
    scoring = score_week([1, 2, 3], {})
    assert scoring.void is True
    assert scoring.winners() == frozenset()
    assert [(s.missed, s.effective_return_pct) for s in scoring.scores] == [(True, None)] * 3


def test_pick_from_player_no_longer_expected_still_scored():
    scoring = score_week([1, 2], picks(p1="0.01", p3="0.02"))
    assert scoring.winners() == {3}
    assert [s.participant_id for s in scoring.scores] == [1, 2, 3]


def test_full_week_with_split_stop_and_miss():
    """The done-when case end to end.
    Cole: open 100, 2-for-1 Thursday, Monday close 54 → 54 × 2 / 100 − 1 = +8%.
    Jon: open 20, stops trading Wednesday at 19 → 19 / 20 − 1 = −5%.
    Aditya: missed → −5% (Jon's pick), can't win. Cole wins."""
    cole = pick_return(bars("100", {TUE: "101", THU: "51", MON: "54"}, {THU: "2"}), WEEK)
    jon = pick_return(bars("20", {TUE: "19.5", WED: "19", THU: "19"}), WEEK, WED)
    scoring = score_week([1, 2, 3], {1: cole, 2: jon})
    assert [(s.effective_return_pct, s.is_winner) for s in scoring.scores] == [
        (Dec("0.08"), True),
        (Dec("-0.05"), False),
        (Dec("-0.05"), False),
    ]
    assert (jon.end_date, jon.end_price) == (WED, Dec("19"))
    assert scoring.scores[2].credited_from == 2
