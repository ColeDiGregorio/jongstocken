"""Integration tests need a real Postgres. Set TEST_DATABASE_URL to run them.

The database name must end in _test. See context/README.md for the one-time setup.
"""

import os

import pytest
from sqlalchemy import create_engine, make_url


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/integration" in str(item.path):
            item.add_marker(pytest.mark.integration)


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
