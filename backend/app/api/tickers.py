"""GET /tickers/{symbol}: is this an allowed US common stock?"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.db import repositories as repo
from app.services.tickers import check_ticker

router = APIRouter(tags=["tickers"])


class TickerOut(BaseModel):
    ticker: str  # Tiingo form, e.g. BRK-B
    allowed: bool
    reason: str | None  # invalid_ticker or ticker_not_allowed when not allowed
    name: str | None = None
    exchange: str | None = None


# :path so BRK/B works as well as BRK.B and BRK-B.
@router.get("/tickers/{symbol:path}", response_model=TickerOut)
def get_ticker(symbol: str, session: SessionDep) -> TickerOut:
    check = check_ticker(session, symbol)
    if check.security_id is None:
        return TickerOut(ticker=check.ticker, allowed=False, reason=check.reason)
    security = repo.get_security(session, check.security_id)
    assert security is not None
    return TickerOut(
        ticker=check.ticker,
        allowed=True,
        reason=None,
        name=security.name,
        exchange=security.exchange,
    )
