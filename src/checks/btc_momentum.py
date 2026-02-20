import httpx

from src.checks import CheckResult, Signal
from src.config import (
    BINANCE_KLINES_URL,
    BTC_EXHAUSTION_THRESHOLD,
    BTC_MOMENTUM_THRESHOLD,
    BTC_MOMENTUM_15M_THRESHOLD,
    HTTP_TIMEOUT,
    WEIGHT_BTC_1H,
    WEIGHT_BTC_15M,
)


async def check_btc_momentum(client: httpx.AsyncClient) -> CheckResult:
    """Fetch BTC/USDT 1h klines from Binance and compute momentum signals."""
    try:
        resp = await client.get(
            BINANCE_KLINES_URL,
            params={"symbol": "BTCUSDT", "interval": "1h", "limit": 5},
        )
        resp.raise_for_status()
        candles = resp.json()

        # Each candle: [open_time, open, high, low, close, volume, ...]
        current_close = float(candles[-1][4])
        prev_open = float(candles[-2][1])
        four_h_open = float(candles[0][1])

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
    except Exception as e:
        return CheckResult(
            name="btc_momentum",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={},
            error=f"BTC momentum check failed: {e}",
        )


async def check_btc_momentum_15m(client: httpx.AsyncClient) -> CheckResult:
    """Fetch BTC/USDT 15m klines from Binance — matches the Polymarket bet window."""
    try:
        resp = await client.get(
            BINANCE_KLINES_URL,
            params={"symbol": "BTCUSDT", "interval": "15m", "limit": 4},
        )
        resp.raise_for_status()
        candles = resp.json()

        current_close = float(candles[-1][4])
        prev_open = float(candles[-2][1])
        two_back_open = float(candles[-3][1])

        change_15m = ((current_close - prev_open) / prev_open) * 100
        change_30m = ((current_close - two_back_open) / two_back_open) * 100

        # Volume analysis: compare latest candle volume to previous
        current_volume = float(candles[-1][5])
        prev_volume = float(candles[-2][5])
        volume_ratio = current_volume / prev_volume if prev_volume > 0 else 1.0

        if change_15m > BTC_MOMENTUM_15M_THRESHOLD:
            signal = Signal.UP
        elif change_15m < -BTC_MOMENTUM_15M_THRESHOLD:
            signal = Signal.DOWN
        else:
            signal = Signal.NEUTRAL

        # Confidence: magnitude-based, boosted when volume is above average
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
    except Exception as e:
        return CheckResult(
            name="btc_momentum_15m",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={},
            error=f"BTC 15m momentum check failed: {e}",
        )


def sample_btc_momentum() -> CheckResult:
    """Sample data for --dry-run mode."""
    return CheckResult(
        name="btc_momentum",
        signal=Signal.UP,
        confidence=0.7,
        details={
            "btc_price": 69150.0,
            "change_1h": 0.52,
            "change_4h": 1.1,
            "exhaustion": False,
        },
        weight=WEIGHT_BTC_1H,
    )


def sample_btc_momentum_15m() -> CheckResult:
    """Sample data for --dry-run mode (15m candles)."""
    return CheckResult(
        name="btc_momentum_15m",
        signal=Signal.UP,
        confidence=0.6,
        details={
            "btc_price": 69150.0,
            "change_15m": 0.18,
            "change_30m": 0.35,
            "volume_ratio": 1.3,
        },
        weight=WEIGHT_BTC_15M,
    )
