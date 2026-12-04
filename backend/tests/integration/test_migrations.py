from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

BACKEND = Path(__file__).resolve().parents[2]


def _config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migrate_up_and_down(database_url, engine):
    cfg = _config(database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001"
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
