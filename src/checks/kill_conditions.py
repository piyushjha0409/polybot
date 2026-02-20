from datetime import datetime, timedelta, timezone

from src.checks import CheckResult, Signal
from src.config import MAJOR_ECONOMIC_EVENTS


def check_kill_conditions(
    btc_result: CheckResult,
    stock_result: CheckResult,
    funding_result: CheckResult,
    polymarket_result: CheckResult,
) -> CheckResult:
    """Evaluate kill conditions based on aggregated check results."""
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    conditions = []

    # 1. Weekend check
    is_weekend = now.weekday() >= 5
    if is_weekend:
        conditions.append("Weekend (Saturday/Sunday)")

    # 2. US market closed
    market_closed = stock_result.details.get("market_open") is False
    if market_closed and not is_weekend:
        conditions.append("US market is closed")

    # 3. BTC exhaustion — reported but NOT a kill; engine handles directionally
    btc_exhaustion = btc_result.details.get("exhaustion", False)

    # 4. No edge — all signals neutral/flat
    no_edge = (
        btc_result.signal in (Signal.NEUTRAL, Signal.NO_SIGNAL)
        and stock_result.signal in (Signal.NEUTRAL, Signal.NO_SIGNAL)
        and funding_result.signal in (Signal.NEUTRAL, Signal.NO_SIGNAL)
    )
    if no_edge and not conditions:
        conditions.append("No edge — all signals flat/neutral")

    # 5. Major economic event today
    economic_event = None
    for month, day, event_name in MAJOR_ECONOMIC_EVENTS:
        if now.month == month and now.day == day:
            economic_event = event_name
            conditions.append(f"Major event today: {event_name}")
            break

    has_kill = len(conditions) > 0

    return CheckResult(
        name="kill_conditions",
        signal=Signal.NEUTRAL,
        confidence=0.0,
        details={
            "conditions": conditions,
            "is_weekend": is_weekend,
            "market_closed": market_closed,
            "btc_exhaustion": btc_exhaustion,
            "no_edge": no_edge,
            "economic_event": economic_event,
        },
        kill=has_kill,
        kill_reason="; ".join(conditions) if has_kill else None,
    )
