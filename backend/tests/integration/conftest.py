"""Integration tests need a real Postgres. Set TEST_DATABASE_URL to run them.

The database name must end in _test. See context/README.md for the one-time setup.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import Session

BACKEND = Path(__file__).resolve().parents[2]


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/integration" in str(item.path):
            item.add_marker(pytest.mark.integration)


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    # Integration tests drop and rebuild the schema: never point them at a real database.
    if not make_url(url).database.endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must name a database ending in _test")
    return url


@pytest.fixture(scope="session")
def engine(database_url):
    eng = create_engine(database_url)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def alembic_cfg(database_url) -> Config:
    return alembic_config(database_url)


@pytest.fixture(scope="session")
def migrated(alembic_cfg):
    command.upgrade(alembic_cfg, "head")


@pytest.fixture
def db(engine, migrated):
    """A session inside a transaction that is rolled back after the test.
    session.commit() inside code under test only releases a savepoint."""
    with engine.connect() as conn:
        trans = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            trans.rollback()
