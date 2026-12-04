"""Shared test setup.

- No test may reach the internet (RULES.md: never call the live Tiingo API from tests).
  Only loopback connections (the local test Postgres) are allowed.
- Tests never see the developer's settings: every app setting is removed from the
  environment, so values exported from .env can't change results.
"""

import socket

import pytest

from app.config import Settings

_real_connect = socket.socket.connect
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _guarded_connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(host, str) and host not in _LOOPBACK and self.family != socket.AF_UNIX:
        raise RuntimeError(f"tests must not use the network (tried {host})")
    return _real_connect(self, address)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch):
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
