"""Prod refuses to start without Access JWT settings or real price data (phase 9)."""

import logging

import pytest

from app.config import Settings, prod_problems
from app.startup_check import check, log


@pytest.fixture(autouse=True)
def _logger_enabled():
    # Alembic's fileConfig (migration tests) disables loggers that already exist.
    log.disabled = False


READY = dict(
    env="prod",
    cf_access_team_domain="team.cloudflareaccess.com",
    cf_access_aud="aud",
    price_provider="tiingo",
    tiingo_api_key="key",
    player_email_cole="cole@real.test",
    player_email_jon="jon@real.test",
    player_email_aditya="aditya@real.test",
    finnhub_api_key="key",
)


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **{**READY, **overrides})


def test_ready_prod_starts(caplog):
    with caplog.at_level(logging.WARNING):
        assert check(settings())
    assert caplog.records == []


def test_dev_has_no_requirements():
    assert prod_problems(Settings(_env_file=None, env="dev")) == []


def test_each_missing_prod_setting_named():
    assert prod_problems(settings(cf_access_aud=" ")) == [
        "CF_ACCESS_TEAM_DOMAIN and CF_ACCESS_AUD must be set in prod"
    ]
    assert prod_problems(settings(price_provider="fake")) == [
        "PRICE_PROVIDER must be tiingo in prod"
    ]
    assert prod_problems(settings(tiingo_api_key="")) == ["TIINGO_API_KEY must be set in prod"]
    assert len(prod_problems(Settings(_env_file=None, env="prod"))) == 3


def test_placeholder_email_warns_but_starts(caplog):
    with caplog.at_level(logging.WARNING):
        assert check(settings(player_email_aditya="aditya@example.com"))
    assert "aditya's email is still a placeholder" in caplog.text


def test_unsafe_prod_refused(caplog):
    with caplog.at_level(logging.ERROR):
        assert not check(settings(cf_access_team_domain=""))
    assert "refusing to start" in caplog.text


def test_missing_finnhub_key_warns_but_starts(caplog):
    with caplog.at_level(logging.WARNING):
        assert check(settings(finnhub_api_key=""))
    assert "FINNHUB_API_KEY is not set" in caplog.text


def test_kalshi_uploads_off_is_only_noted(caplog):
    """Kalshi uploads are an add-on, off until set up (context/KALSHI_PLAN.md KX-D5)."""
    with caplog.at_level(logging.INFO):
        assert check(settings())
    assert any("Kalshi uploads are off" in r.message for r in caplog.records)
    assert all(r.levelno < logging.WARNING for r in caplog.records)


def test_kalshi_upload_aud_must_differ_from_the_main_one(caplog):
    with caplog.at_level(logging.WARNING):
        same = settings(cf_access_upload_aud=READY["cf_access_aud"], kalshi_upload_client_jon="c")
        assert check(same)  # starts; uploads are refused
    assert any("upload application's own tag" in r.message for r in caplog.records)
