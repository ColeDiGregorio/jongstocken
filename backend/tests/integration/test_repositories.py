from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.db import repositories as repo
from app.db.models import Security, Week
from app.db.repositories import WeekResultRow
from app.db.seed import seed_participants
from app.domain.calendar import EASTERN, week_for_anchor

T0 = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)


# --- helpers ------------------------------------------------------------------------------


def make_week(db, anchor: str = "2026-12-08") -> Week:
    span = week_for_anchor(date.fromisoformat(anchor))
    return repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
    )


def make_players(db) -> list:
    seed_participants(db, Settings(_env_file=None))
    return list(repo.list_participants(db))


def make_stock(db, ticker: str) -> Security:
    return repo.add_security(db, ticker=ticker, exchange="NASDAQ", asset_type="Stock")


def expect_integrity_error(db, fn):
    """Run fn in a savepoint and assert the database rejected it."""
    with pytest.raises(IntegrityError), db.begin_nested():
        fn()


# --- participants -------------------------------------------------------------------------


def test_seed_creates_three_players_and_is_idempotent(db):
    settings = Settings(_env_file=None)
    seed_participants(db, settings)
    seed_participants(db, settings)
    players = repo.list_participants(db)
    assert [(p.name, p.display_name) for p in players] == [
        ("cole", "Cole"),
        ("jon", "Jon"),
        ("aditya", "Aditya"),
    ]


def test_seed_updates_email_from_settings_and_lowercases(db):
    seed_participants(db, Settings(_env_file=None))
    seed_participants(db, Settings(_env_file=None, player_email_jon="  Jon.New@Example.COM "))
    db.expire_all()
    assert repo.get_participant_by_email(db, "jon.new@example.com").name == "jon"
    assert repo.get_participant_by_email(db, "jon@example.com") is None


def test_email_lookup_is_case_insensitive(db):
    make_players(db)
    assert repo.get_participant_by_email(db, "COLE@Example.com").name == "cole"
    assert repo.get_participant_by_email(db, "stranger@example.com") is None


def test_inactive_players_hidden_by_default(db):
    players = make_players(db)
    players[2].active = False
    db.flush()
    assert [p.name for p in repo.list_participants(db)] == ["cole", "jon"]
    assert len(repo.list_participants(db, active_only=False)) == 3


def test_uppercase_email_rejected_by_database(db):
    expect_integrity_error(
        db,
        lambda: db.execute(
            text(
                "INSERT INTO participants (name, display_name, email) "
                "VALUES ('x', 'X', 'Upper@Example.com')"
            )
        ),
    )


# --- weeks --------------------------------------------------------------------------------


def test_week_round_trip_keeps_lock_time(db):
    week = make_week(db)
    db.expire_all()
    stored = repo.get_week_by_start(db, date(2026, 12, 8))
    assert stored.id == week.id
    assert stored.status == "open"
    assert stored.lock_at.astimezone(EASTERN) == datetime(2026, 12, 7, 16, tzinfo=EASTERN)
    assert stored.month_key == "2026-12"


def test_weeks_listed_newest_first(db):
    make_week(db, "2026-12-08")
    make_week(db, "2026-12-15")
    assert [w.start_date for w in repo.list_weeks(db)] == [date(2026, 12, 15), date(2026, 12, 8)]


def test_week_rejects_wrong_month_key_and_bad_status(db):
    lock = datetime(2026, 9, 28, 20, tzinfo=UTC)
    expect_integrity_error(
        db,
        lambda: repo.add_week(
            db,
            start_date=date(2026, 9, 29),
            end_date=date(2026, 10, 5),
            lock_at=lock,
            month_key="2026-09",
        ),
    )
    expect_integrity_error(
        db,
        lambda: repo.add_week(
            db,
            start_date=date(2026, 9, 29),
            end_date=date(2026, 10, 5),
            lock_at=lock,
            month_key="2026-10",
            status="done",
        ),
    )


def test_week_start_date_unique(db):
    make_week(db)
    expect_integrity_error(db, lambda: make_week(db))


# --- securities ---------------------------------------------------------------------------


def test_active_ticker_lookup_is_case_insensitive(db):
    stock = make_stock(db, "aapl")
    assert stock.ticker == "AAPL"
    assert repo.get_active_security(db, "aapl").id == stock.id


def test_one_active_row_per_ticker_but_recycled_tickers_allowed(db):
    old = make_stock(db, "XYZ")
    expect_integrity_error(db, lambda: make_stock(db, "XYZ"))
    old.status = "delisted"
    old.last_trade_date = date(2026, 6, 1)
    old.final_price = Decimal("12.3400")
    db.flush()
    new = make_stock(db, "XYZ")
    assert repo.get_active_security(db, "XYZ").id == new.id


def test_renamed_security_needs_successor(db):
    old = make_stock(db, "FB")

    def rename_without_successor():
        old.status = "renamed"
        db.flush()

    expect_integrity_error(db, rename_without_successor)
    db.refresh(old)
    new = make_stock(db, "META")
    old.status = "renamed"
    old.successor_id = new.id
    db.flush()
    assert repo.get_active_security(db, "FB") is None


# --- picks --------------------------------------------------------------------------------


def test_first_pick_and_change_are_logged(db):
    week = make_week(db)
    cole = make_players(db)[0]
    aapl, msft = make_stock(db, "AAPL"), make_stock(db, "MSFT")

    pick = repo.save_pick(db, week_id=week.id, participant_id=cole.id, security_id=aapl.id, at=T0)
    later = T0 + timedelta(hours=1)
    same = repo.save_pick(
        db, week_id=week.id, participant_id=cole.id, security_id=msft.id, at=later
    )
    assert same.id == pick.id
    assert pick.security_id == msft.id
    assert pick.submitted_at == T0
    assert pick.updated_at == later

    history = repo.list_pick_history(db, pick.id)
    assert [(h.old_security_id, h.new_security_id) for h in history] == [
        (None, aapl.id),
        (aapl.id, msft.id),
    ]


def test_resubmitting_same_stock_changes_nothing(db):
    week = make_week(db)
    cole = make_players(db)[0]
    aapl = make_stock(db, "AAPL")
    pick = repo.save_pick(db, week_id=week.id, participant_id=cole.id, security_id=aapl.id, at=T0)
    repo.save_pick(
        db, week_id=week.id, participant_id=cole.id, security_id=aapl.id, at=T0 + timedelta(1)
    )
    assert pick.updated_at == T0
    assert len(repo.list_pick_history(db, pick.id)) == 1


def test_same_stock_twice_in_a_week_rejected(db):
    week, next_week = make_week(db), make_week(db, "2026-12-15")
    cole, jon, _ = make_players(db)
    aapl = make_stock(db, "AAPL")
    repo.save_pick(db, week_id=week.id, participant_id=cole.id, security_id=aapl.id, at=T0)
    expect_integrity_error(
        db,
        lambda: repo.save_pick(
            db, week_id=week.id, participant_id=jon.id, security_id=aapl.id, at=T0
        ),
    )
    # A different week is fine.
    repo.save_pick(db, week_id=next_week.id, participant_id=jon.id, security_id=aapl.id, at=T0)
    assert len(repo.list_picks(db, week.id)) == 1
    assert len(repo.list_picks(db, next_week.id)) == 1


# --- daily prices -------------------------------------------------------------------------


def test_price_upsert_is_idempotent_and_exact(db):
    stock = make_stock(db, "AAPL")
    day = date(2026, 12, 8)
    for _ in range(2):
        repo.upsert_daily_price(
            db,
            security_id=stock.id,
            trade_date=day,
            open=Decimal("123.4567"),
            close=Decimal("125.0001"),
            source="fake",
        )
    rows = repo.get_prices(db, stock.id, day, day)
    assert len(rows) == 1
    assert rows[0].open == Decimal("123.4567")
    assert rows[0].close == Decimal("125.0001")
    assert rows[0].split_factor == Decimal(1)

    repo.upsert_daily_price(
        db,
        security_id=stock.id,
        trade_date=day,
        open=Decimal("61.7284"),
        close=Decimal("62.5000"),
        split_factor=Decimal("0.5"),
        source="tiingo",
    )
    db.expire_all()
    (row,) = repo.get_prices(db, stock.id, day, day)
    assert row.close == Decimal("62.5000")
    assert row.split_factor == Decimal("0.5")
    assert row.source == "tiingo"


def test_get_prices_range_inclusive_and_ordered(db):
    stock = make_stock(db, "AAPL")
    for d in (10, 8, 9, 11):
        repo.upsert_daily_price(
            db,
            security_id=stock.id,
            trade_date=date(2026, 12, d),
            open=Decimal(d),
            close=Decimal(d),
            source="fake",
        )
    rows = repo.get_prices(db, stock.id, date(2026, 12, 9), date(2026, 12, 10))
    assert [r.trade_date.day for r in rows] == [9, 10]


# --- rollovers ----------------------------------------------------------------------------


def test_rollovers_listed_oldest_first_one_per_day(db):
    week = make_week(db)
    cole = make_players(db)[0]
    gone, b, c = make_stock(db, "GONE"), make_stock(db, "BBB"), make_stock(db, "CCC")
    pick = repo.save_pick(db, week_id=week.id, participant_id=cole.id, security_id=gone.id, at=T0)
    repo.add_rollover(
        db,
        from_pick_id=pick.id,
        to_security_id=c.id,
        rolled_on=date(2027, 3, 1),
        start_price=Decimal("5"),
    )
    repo.add_rollover(
        db,
        from_pick_id=pick.id,
        to_security_id=b.id,
        rolled_on=date(2027, 1, 4),
        start_price=Decimal("10"),
    )
    assert [r.to_security_id for r in repo.list_rollovers(db, pick.id)] == [b.id, c.id]
    expect_integrity_error(
        db,
        lambda: repo.add_rollover(
            db,
            from_pick_id=pick.id,
            to_security_id=b.id,
            rolled_on=date(2027, 1, 4),
            start_price=Decimal("10"),
        ),
    )


# --- week results -------------------------------------------------------------------------


def test_replace_week_results_is_idempotent(db):
    week = make_week(db)
    cole, jon, aditya = make_players(db)
    rows = [
        WeekResultRow(
            participant_id=cole.id,
            missed=False,
            start_price=Decimal("100"),
            end_price=Decimal("110"),
            return_pct=Decimal("0.1"),
            effective_return_pct=Decimal("0.1"),
            is_winner=True,
        ),
        WeekResultRow(
            participant_id=jon.id,
            missed=False,
            start_price=Decimal("50"),
            end_price=Decimal("45"),
            return_pct=Decimal("-0.1"),
            effective_return_pct=Decimal("-0.1"),
            is_winner=False,
        ),
        WeekResultRow(
            participant_id=aditya.id,
            missed=True,
            effective_return_pct=Decimal("-0.1"),
            is_winner=False,
        ),
    ]
    repo.replace_week_results(db, week.id, rows)
    repo.replace_week_results(db, week.id, rows)
    results = repo.list_week_results(db, week.id)
    assert [(r.participant_id, r.is_winner, r.missed) for r in results] == [
        (cole.id, True, False),
        (jon.id, False, False),
        (aditya.id, False, True),
    ]
    assert results[2].return_pct is None
    assert results[0].return_pct == Decimal("0.10000000")


def test_void_week_results_allowed_without_effective_return(db):
    week = make_week(db)
    players = make_players(db)
    repo.replace_week_results(
        db,
        week.id,
        [
            WeekResultRow(
                participant_id=p.id, missed=True, effective_return_pct=None, is_winner=False
            )
            for p in players
        ],
    )
    assert all(r.effective_return_pct is None for r in repo.list_week_results(db, week.id))


def test_picked_result_must_have_prices(db):
    week = make_week(db)
    cole = make_players(db)[0]
    expect_integrity_error(
        db,
        lambda: repo.replace_week_results(
            db,
            week.id,
            [
                WeekResultRow(
                    participant_id=cole.id,
                    missed=False,
                    effective_return_pct=Decimal("0.1"),
                    is_winner=True,
                )
            ],
        ),
    )
