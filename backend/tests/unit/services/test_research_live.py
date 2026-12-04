"""The live-price hub (services/research_live.py) against a fake websocket: no network."""

import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal

from app.services import research_live as live_svc

T0 = 1796399974694  # ms, a real trade time from Finnhub (2026-12-04 10:59 AM ET)


class FakeSocket:
    def __init__(self):
        self.sent: list[dict] = []
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.closed = False

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    async def recv(self) -> str:
        item = await self.inbox.get()
        if isinstance(item, Exception):
            raise item
        return item

    def push(self, body) -> None:
        if not isinstance(body, (str, Exception)):
            body = json.dumps(body)
        self.inbox.put_nowait(body)


class FakeConnect:
    """Hands out sockets in order; `fail` makes the next N connects raise."""

    def __init__(self, fail: int = 0):
        self.sockets: list[FakeSocket] = []
        self.urls: list[str] = []
        self.fail = fail

    def __call__(self, url: str):
        self.urls.append(url)
        outer = self

        class Ctx:
            async def __aenter__(self):
                if outer.fail:
                    outer.fail -= 1
                    raise OSError("refused")
                sock = FakeSocket()
                outer.sockets.append(sock)
                return sock

            async def __aexit__(self, *exc):
                outer.sockets[-1].closed = True

        return Ctx()


async def settle(n: int = 20) -> None:
    for _ in range(n):
        await asyncio.sleep(0)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def make(connect, clock=None, **kw):
    async def no_sleep(_):
        await asyncio.sleep(0)

    return live_svc.LivePrices(
        "test-key", connect=connect, sleep=no_sleep, clock=clock or Clock(), poll=0.01, **kw
    )


def trade(symbol, price, ms=T0):
    return {"type": "trade", "data": [{"s": symbol, "p": price, "t": ms, "v": 10, "c": ["1"]}]}


def test_subscribes_the_union_and_keeps_the_newest_trade():
    async def run():
        conn = FakeConnect()
        live = make(conn)
        assert live.join(["AAPL", "BRK-B"]) == ["AAPL", "BRK-B"]
        live.join(["AAPL"])
        await settle()
        sock = conn.sockets[0]
        assert conn.urls == ["wss://ws.finnhub.io?token=test-key"]
        assert sorted(m["symbol"] for m in sock.sent) == ["AAPL", "BRK.B"]  # once each
        sock.push(trade("BRK.B", 501.25))
        sock.push(trade("AAPL", 347.01, T0 + 1000))
        sock.push(trade("AAPL", 346.00, T0))  # older than the one we have: ignored
        await settle()
        assert live.latest("BRK-B").price == Decimal("501.25")  # our ticker form
        a = live.latest("AAPL")
        assert a.price == Decimal("347.01")
        assert a.at == datetime.fromtimestamp((T0 + 1000) / 1000, UTC)
        live.leave(["AAPL", "BRK-B", "AAPL"])
        live._task.cancel()

    asyncio.run(run())


def test_unsubscribes_when_the_last_viewer_leaves_and_closes_when_idle():
    async def run():
        conn, clock = FakeConnect(), Clock()
        live = make(conn, clock=clock, idle_close=60)
        live.join(["AAPL"])
        live.join(["MSFT"])
        await settle()
        live.leave(["MSFT"])
        await asyncio.sleep(0.03)
        sock = conn.sockets[0]
        assert {"type": "unsubscribe", "symbol": "MSFT"} in sock.sent
        live.leave(["AAPL"])
        await asyncio.sleep(0.03)
        assert not sock.closed  # kept a minute in case someone comes back
        clock.t = 61
        await asyncio.sleep(0.05)
        assert sock.closed and live._task.done()

    asyncio.run(run())


def test_reconnects_after_a_failure():
    async def run():
        conn = FakeConnect(fail=2)
        live = make(conn)
        live.join(["AAPL"])
        await asyncio.sleep(0.05)
        assert len(conn.urls) == 3 and len(conn.sockets) == 1
        assert conn.sockets[0].sent == [{"type": "subscribe", "symbol": "AAPL"}]
        live._task.cancel()

    asyncio.run(run())


def test_resubscribes_after_the_socket_drops():
    async def run():
        conn = FakeConnect()
        live = make(conn)
        live.join(["AAPL"])
        await settle()
        conn.sockets[0].push(ConnectionResetError("dropped"))
        await asyncio.sleep(0.03)
        assert len(conn.sockets) == 2
        assert conn.sockets[1].sent == [{"type": "subscribe", "symbol": "AAPL"}]
        live._task.cancel()

    asyncio.run(run())


def test_ignores_pings_errors_junk_and_unknown_symbols(caplog, monkeypatch):
    # Alembic's fileConfig (run by the integration tests) disables loggers made before it.
    monkeypatch.setattr(live_svc.log, "disabled", False)

    async def run():
        conn = FakeConnect()
        live = make(conn)
        live.join(["AAPL"])
        await settle()
        sock = conn.sockets[0]
        for body in (
            {"type": "ping"},
            {"type": "error", "msg": "Subscribing to too many symbols"},
            "not json",
            [1, 2],
            trade("TSLA", 250),  # not subscribed
            trade("AAPL", 0),
            trade("AAPL", True),
            {"type": "trade", "data": ["x", {"s": "AAPL", "p": "347", "t": T0}]},
        ):
            sock.push(body)
        await settle()
        assert live.latest("AAPL") is None and live.latest("TSLA") is None
        live._task.cancel()

    asyncio.run(run())
    assert "too many symbols" in caplog.text
    assert "test-key" not in caplog.text


def test_caps_symbols_at_fifty():
    async def run():
        live = make(FakeConnect())
        first = live.join([f"T{i}" for i in range(48)])
        assert len(first) == 48
        assert live.join(["T0", "X1", "X2", "X3"]) == ["T0", "X1", "X2"]  # T0 already counted
        assert len(live.watched) == 50
        live._task.cancel()

    asyncio.run(run())


def test_live_for_key_without_a_key():
    assert live_svc.live_for_key("  ") is None
