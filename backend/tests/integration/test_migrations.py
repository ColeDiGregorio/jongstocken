from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

import app.db.models  # noqa: F401
from app.db.base import Base

TABLES = {
    "participants",
    "weeks",
    "securities",
    "picks",
    "pick_history",
    "daily_prices",
    "rollovers",
    "week_results",
    "live_quotes",
    "research_views",
    "watchlist_items",
    "wheel_picks",
    "wildcard_rules",
    "wildcard_picks",
    "wildcard_pick_history",
    "kalshi_picks",
    "kalshi_markets",
}
KALSHI = {"kalshi_picks", "kalshi_markets"}
WILDCARD = {"wildcard_rules", "wildcard_picks", "wildcard_pick_history"}


def _tables(engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_migrate_up_and_down(alembic_cfg, engine):
    cfg = alembic_cfg
    command.downgrade(cfg, "base")
    assert _tables(engine) == set()

    command.upgrade(cfg, "head")
    assert _tables(engine) == TABLES
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0009"

    # Every step down and back up works, not just base <-> head.
    command.downgrade(cfg, "0008")
    assert _tables(engine) == TABLES - KALSHI
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0007")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0006")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD - {"wheel_picks"}
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0005")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD - {"watchlist_items", "wheel_picks"}
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD - {
        "research_views",
        "watchlist_items",
        "wheel_picks",
    }
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0003")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD - {
        "research_views",
        "watchlist_items",
        "wheel_picks",
    }
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0002")
    assert _tables(engine) == TABLES - KALSHI - WILDCARD - {
        "live_quotes",
        "research_views",
        "watchlist_items",
        "wheel_picks",
    }
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0001")
    assert _tables(engine) == set()
    command.upgrade(cfg, "head")
    assert _tables(engine) == TABLES


def test_models_match_migrations(engine, migrated):
    """Fails if someone changes models.py without writing a migration."""
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
