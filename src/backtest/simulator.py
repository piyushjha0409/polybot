"""Replay historical data through the signal engine."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.checks import CheckResult, Signal
from src.checks.kill_conditions import check_kill_conditions
from src.config import (
    BTC_EXHAUSTION_THRESHOLD,
    BTC_MOMENTUM_15M_THRESHOLD,
    BTC_MOMENTUM_THRESHOLD,
    FUNDING_BEARISH_THRESHOLD,
    FUNDING_BULLISH_THRESHOLD,
    SPY_THRESHOLD,
    WEIGHT_BTC_1H,
    WEIGHT_BTC_15M,
    WEIGHT_FUNDING,
    WEIGHT_STOCK,
    WEIGHT_VOLUME_OI,
)
from src.signal.engine import FinalSignal, compute_signal

from .data_loader import BacktestData


@dataclass
class TradeRecord:
    timestamp: int
    datetime_str: str
    signal: str
    direction: Optional[str]
    actual: str
    won: Optional[bool]
    bet_amount: float
    pnl: float
    bankroll_after: float
    weighted_score: float


@dataclass
class BacktestResults:
    trades: list[TradeRecord]
    initial_bankroll: float
    final_bankroll: float
    start_date: str
    end_date: str


def _simulate_btc_1h(candles_1h: list[dict], current_ts: int) -> CheckResult:
    """Reconstruct 1h BTC momentum from historical candles."""
    # Find the 5 most recent 1h candles before current_ts
    prior = [c for c in candles_1h if c["open_time"] <= current_ts]
    if len(prior) < 5:
        return CheckResult(
            name="btc_momentum", signal=Signal.NEUTRAL,
            confidence=0.0, details={}, weight=WEIGHT_BTC_1H,
        )

    recent = prior[-5:]
    current_close = recent[-1]["close"]
    prev_open = recent[-2]["open"]
    four_h_open = recent[0]["open"]

    change_1h = ((current_close - prev_open) / prev_open) * 100
    change_4h = ((current_close - four_h_open) / four_h_open) * 100
    exhaustion = abs(change_4h) >= BTC_EXHAUSTION_THRESHOLD

    if change_1h > BTC_MOMENTUM_THRESHOLD:
        signal = Signal.UP
    elif change_1h < -BTC_MOMENTUM_THRESHOLD:
        signal = Signal.DOWN
    else:
        signal = Signal.NEUTRAL

    confidence = min(abs(change_1h) / 1.0, 1.0)

    return CheckResult(
        name="btc_momentum",
        signal=signal,
        confidence=confidence,
        details={
            "btc_price": current_close,
            "change_1h": round(change_1h, 2),
            "change_4h": round(change_4h, 2),
            "exhaustion": exhaustion,
        },
        weight=WEIGHT_BTC_1H,
    )


def _simulate_btc_15m(candles_15m: list[dict], current_ts: int) -> CheckResult:
    """Reconstruct 15m BTC momentum from historical candles."""
    prior = [c for c in candles_15m if c["open_time"] <= current_ts]
    if len(prior) < 4:
        return CheckResult(
            name="btc_momentum_15m", signal=Signal.NEUTRAL,
            confidence=0.0, details={}, weight=WEIGHT_BTC_15M,
        )

    recent = prior[-4:]
    current_close = recent[-1]["close"]
    prev_open = recent[-2]["open"]
    two_back_open = recent[-3]["open"]

    change_15m = ((current_close - prev_open) / prev_open) * 100
    change_30m = ((current_close - two_back_open) / two_back_open) * 100

    current_volume = recent[-1]["volume"]
    prev_volume = recent[-2]["volume"]
    volume_ratio = current_volume / prev_volume if prev_volume > 0 else 1.0

    if change_15m > BTC_MOMENTUM_15M_THRESHOLD:
        signal = Signal.UP
    elif change_15m < -BTC_MOMENTUM_15M_THRESHOLD:
        signal = Signal.DOWN
    else:
        signal = Signal.NEUTRAL

    base_conf = min(abs(change_15m) / 0.5, 1.0)
    volume_boost = min(volume_ratio / 2.0, 0.2) if volume_ratio > 1.5 else 0.0
    confidence = min(base_conf + volume_boost, 1.0)

    return CheckResult(
        name="btc_momentum_15m",
        signal=signal,
        confidence=confidence,
        details={
            "btc_price": current_close,
            "change_15m": round(change_15m, 3),
            "change_30m": round(change_30m, 3),
            "volume_ratio": round(volume_ratio, 2),
        },
        weight=WEIGHT_BTC_15M,
    )


def _simulate_funding(funding_rates: list[dict], current_ts: int) -> CheckResult:
    """Reconstruct funding rate check from historical data."""
    # Get all funding rates before current timestamp
    prior = [f for f in funding_rates if f["timestamp"] <= current_ts]
    if not prior:
        return CheckResult(
            name="funding_rate", signal=Signal.NEUTRAL,
            confidence=0.0, details={}, weight=WEIGHT_FUNDING,
        )

    # Use last 8 readings
    recent = prior[-8:]
    rates = [f["rate"] for f in recent]
    latest = rates[-1]
    mean_rate = sum(rates) / len(rates)

    if len(rates) >= 4:
        mid = len(rates) // 2
        recent_mean = sum(rates[mid:]) / len(rates[mid:])
        older_mean = sum(rates[:mid]) / len(rates[:mid])
        trend_direction = "rising" if recent_mean > older_mean else "falling"
    else:
        trend_direction = "unknown"

    if mean_rate < FUNDING_BULLISH_THRESHOLD:
        signal = Signal.UP
        interpretation = "Shorts consistently overcrowded"
    elif mean_rate > FUNDING_BEARISH_THRESHOLD:
        signal = Signal.DOWN
        interpretation = "Longs consistently overcrowded"
    else:
        signal = Signal.NEUTRAL
        interpretation = "Neutral positioning"

    base_conf = min(abs(mean_rate) / 0.05, 1.0)
    trend_confirms = (
        (mean_rate < 0 and trend_direction == "falling")
        or (mean_rate > 0 and trend_direction == "rising")
    )
    confidence = min(base_conf * (1.2 if trend_confirms else 0.8), 1.0)

    return CheckResult(
        name="funding_rate",
        signal=signal,
        confidence=confidence,
        details={
            "funding_rate": round(latest, 4),
            "funding_rate_mean": round(mean_rate, 4),
            "trend_direction": trend_direction,
            "source": "backtest",
            "interpretation": interpretation,
        },
        weight=WEIGHT_FUNDING,
    )


def _simulate_stock(spy_by_date: dict, current_ts: int) -> CheckResult:
    """Reconstruct stock market check from historical SPY data."""
    dt = datetime.fromtimestamp(current_ts / 1000, tz=timezone.utc)
    date_str = dt.strftime("%Y-%m-%d")

    # Weekend check
    if dt.weekday() >= 5:
        return CheckResult(
            name="stock_market", signal=Signal.NO_SIGNAL,
            confidence=0.0,
            details={"market_open": False, "daily_change_pct": 0},
            weight=WEIGHT_STOCK,
        )

    spy_data = spy_by_date.get(date_str)
    if not spy_data:
        return CheckResult(
            name="stock_market", signal=Signal.NO_SIGNAL,
            confidence=0.0,
            details={"market_open": False, "daily_change_pct": 0},
            weight=WEIGHT_STOCK,
        )

    change = spy_data["change_pct"]
    if change > SPY_THRESHOLD:
        signal = Signal.UP
    elif change < -SPY_THRESHOLD:
        signal = Signal.DOWN
    else:
        signal = Signal.NEUTRAL

    return CheckResult(
        name="stock_market",
        signal=signal,
        confidence=min(abs(change) / 1.0, 1.0),
        details={
            "spy_price": spy_data["close"],
            "daily_change_pct": change,
            "market_open": True,
        },
        weight=WEIGHT_STOCK,
    )


def _simulate_volume_oi(candles_15m: list[dict], current_ts: int) -> CheckResult:
    """Simulate volume/OI check from 15m candle volume data."""
    prior = [c for c in candles_15m if c["open_time"] <= current_ts]
    if len(prior) < 8:
        return CheckResult(
            name="volume_oi", signal=Signal.NEUTRAL,
            confidence=0.0, details={}, weight=WEIGHT_VOLUME_OI,
        )

    recent_8 = prior[-8:]
    recent_close = recent_8[-1]["close"]
    hour_ago_open = recent_8[-4]["open"]
    price_change_pct = ((recent_close - hour_ago_open) / hour_ago_open) * 100

    recent_volume = sum(c["volume"] for c in recent_8[-4:])
    older_volume = sum(c["volume"] for c in recent_8[:4])
    volume_change_pct = (
        ((recent_volume - older_volume) / older_volume * 100)
        if older_volume > 0 else 0
    )

    price_up = price_change_pct > 0.1
    price_down = price_change_pct < -0.1
    volume_rising = volume_change_pct > 10

    if volume_rising and price_up:
        signal = Signal.UP
        interpretation = "Bullish conviction"
    elif volume_rising and price_down:
        signal = Signal.DOWN
        interpretation = "Bearish conviction"
    else:
        signal = Signal.NEUTRAL
        interpretation = "No conviction"

    confidence = min(
        abs(volume_change_pct) / 50.0 * abs(price_change_pct) / 0.5, 1.0
    )
    confidence = max(confidence, 0.0)

    return CheckResult(
        name="volume_oi",
        signal=signal,
        confidence=round(confidence, 3),
        details={
            "open_interest": 0,
            "price_change_1h_pct": round(price_change_pct, 3),
            "recent_volume": round(recent_volume, 2),
            "volume_change_pct": round(volume_change_pct, 1),
            "interpretation": interpretation,
        },
        weight=WEIGHT_VOLUME_OI,
    )


def _simulate_polymarket() -> CheckResult:
    """Default 50/50 polymarket odds — no historical data available."""
    return CheckResult(
        name="polymarket",
        signal=Signal.NEUTRAL,
        confidence=0.0,
        details={
            "markets": {},
            "up_price": 0.50,
            "down_price": 0.50,
            "up_token_id": None,
            "down_token_id": None,
            "price_sum": 1.0,
            "price_sum_valid": True,
            "market_question": "Backtest (simulated 50/50)",
        },
    )


def run_backtest(data: BacktestData, initial_bankroll: float) -> BacktestResults:
    """Replay historical data through the signal engine."""
    bankroll = initial_bankroll
    trades: list[TradeRecord] = []

    # Index data for efficient lookup
    spy_by_date = {s["date"]: s for s in data.spy_daily}

    # Use 15m candles as the main loop — one iteration per 15-min window
    sorted_15m = sorted(data.klines_15m, key=lambda c: c["open_time"])

    total_windows = len(sorted_15m)
    print(f"  Running backtest over {total_windows} 15-minute windows...")

    for i in range(8, total_windows - 1):  # Need lookback and next candle
        ts = sorted_15m[i]["open_time"]

        # Reconstruct all checks
        btc_1h = _simulate_btc_1h(data.klines_1h, ts)
        btc_15m = _simulate_btc_15m(data.klines_15m, ts)
        funding = _simulate_funding(data.funding_rates, ts)
        stock = _simulate_stock(spy_by_date, ts)
        volume_oi = _simulate_volume_oi(data.klines_15m, ts)
        poly = _simulate_polymarket()

        kill = check_kill_conditions(btc_1h, stock, funding, poly)

        # Run signal engine
        output = compute_signal(
            btc_1h, btc_15m, stock, funding, volume_oi, poly, kill,
            bankroll=bankroll,
        )

        # Determine actual outcome: did BTC go up or down in the NEXT 15 min?
        next_candle = sorted_15m[i + 1]
        current_close = sorted_15m[i]["close"]
        next_close = next_candle["close"]
        actual = "UP" if next_close > current_close else "DOWN"

        dt_str = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M"
        )

        if output.signal != FinalSignal.SKIP:
            won = output.buy_side == actual
            if won and output.buy_price and output.buy_price > 0:
                pnl = output.bet_amount_usd * ((1.0 - output.buy_price) / output.buy_price)
            else:
                pnl = -output.bet_amount_usd

            bankroll += pnl

            trades.append(TradeRecord(
                timestamp=ts,
                datetime_str=dt_str,
                signal=output.signal.value,
                direction=output.buy_side,
                actual=actual,
                won=won,
                bet_amount=output.bet_amount_usd,
                pnl=round(pnl, 2),
                bankroll_after=round(bankroll, 2),
                weighted_score=output.weighted_score,
            ))
        else:
            trades.append(TradeRecord(
                timestamp=ts,
                datetime_str=dt_str,
                signal="SKIP",
                direction=None,
                actual=actual,
                won=None,
                bet_amount=0,
                pnl=0,
                bankroll_after=round(bankroll, 2),
                weighted_score=0,
            ))

        # Progress update every 10%
        if i % (total_windows // 10 or 1) == 0:
            pct = int(i / total_windows * 100)
            print(f"  Progress: {pct}% ({i}/{total_windows})")

    print(f"  Backtest complete: {len(trades)} windows evaluated\n")

    return BacktestResults(
        trades=trades,
        initial_bankroll=initial_bankroll,
        final_bankroll=round(bankroll, 2),
        start_date=data.start_date,
        end_date=data.end_date,
    )
