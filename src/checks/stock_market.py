import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from src.checks import CheckResult, Signal
from src.config import SPY_THRESHOLD


def _is_market_open() -> bool:
    """Check if US stock market is currently open."""
    et = ZoneInfo("America/New_York")
    now = datetime.now(et)
    # Closed on weekends
    if now.weekday() >= 5:
        return False
    # Market hours: 9:30 AM - 4:00 PM ET
    market_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
    market_close = now.replace(hour=16, minute=0, second=0, microsecond=0)
    return market_open <= now <= market_close


def _fetch_spy_sync() -> dict:
    """Synchronous yfinance fetch — runs in executor."""
    import yfinance as yf

    spy = yf.Ticker("SPY")
    try:
        current_price = spy.fast_info["last_price"]
        previous_close = spy.fast_info["previous_close"]
    except (KeyError, AttributeError):
        info = spy.info
        current_price = info.get("regularMarketPrice", 0)
        previous_close = info.get("regularMarketPreviousClose", 0)

    if not previous_close:
        raise ValueError("Could not fetch SPY previous close price")

    daily_change_pct = ((current_price - previous_close) / previous_close) * 100
    return {
        "spy_price": round(current_price, 2),
        "daily_change_pct": round(daily_change_pct, 2),
    }


async def check_stock_market() -> CheckResult:
    """Fetch S&P 500 (SPY) direction and detect market hours."""
    try:
        market_open = _is_market_open()
        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(None, _fetch_spy_sync)

        change = data["daily_change_pct"]

        if not market_open:
            signal = Signal.NO_SIGNAL
        elif change > SPY_THRESHOLD:
            signal = Signal.UP
        elif change < -SPY_THRESHOLD:
            signal = Signal.DOWN
        else:
            signal = Signal.NEUTRAL

        confidence = min(abs(change) / 1.0, 1.0) if market_open else 0.0

        return CheckResult(
            name="stock_market",
            signal=signal,
            confidence=confidence,
            details={
                "spy_price": data["spy_price"],
                "daily_change_pct": change,
                "market_open": market_open,
            },
            kill=not market_open,
            kill_reason="US market is closed" if not market_open else None,
        )
    except Exception as e:
        return CheckResult(
            name="stock_market",
            signal=Signal.NO_SIGNAL,
            confidence=0.0,
            details={"market_open": _is_market_open()},
            error=f"Stock market check failed: {e}",
        )


def sample_stock_market() -> CheckResult:
    """Sample data for --dry-run mode."""
    return CheckResult(
        name="stock_market",
        signal=Signal.UP,
        confidence=0.73,
        details={
            "spy_price": 512.35,
            "daily_change_pct": 0.73,
            "market_open": True,
        },
    )
