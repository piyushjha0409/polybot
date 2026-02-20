import httpx

from src.checks import CheckResult, Signal
from src.config import (
    BINANCE_FUTURES_KLINES_URL,
    BINANCE_OI_URL,
    HTTP_TIMEOUT,
    WEIGHT_VOLUME_OI,
)


async def check_volume_oi(client: httpx.AsyncClient) -> CheckResult:
    """Fetch BTC open interest and volume to gauge market conviction."""
    try:
        # Fetch current OI
        oi_resp = await client.get(
            BINANCE_OI_URL,
            params={"symbol": "BTCUSDT"},
        )
        oi_resp.raise_for_status()
        current_oi = float(oi_resp.json()["openInterest"])

        # Fetch 8x 15m futures klines for volume and price context
        klines_resp = await client.get(
            BINANCE_FUTURES_KLINES_URL,
            params={"symbol": "BTCUSDT", "interval": "15m", "limit": 8},
        )
        klines_resp.raise_for_status()
        candles = klines_resp.json()

        # Price direction over last hour (4 candles)
        recent_close = float(candles[-1][4])
        hour_ago_open = float(candles[-4][1])
        price_change_pct = ((recent_close - hour_ago_open) / hour_ago_open) * 100

        # Volume: sum of recent 4 candles vs previous 4
        recent_volume = sum(float(c[5]) for c in candles[-4:])
        older_volume = sum(float(c[5]) for c in candles[:4])
        volume_change_pct = (
            ((recent_volume - older_volume) / older_volume * 100)
            if older_volume > 0
            else 0
        )

        # Rising volume + direction = conviction signal
        price_up = price_change_pct > 0.1
        price_down = price_change_pct < -0.1
        volume_rising = volume_change_pct > 10  # 10% volume increase

        if volume_rising and price_up:
            signal = Signal.UP
            interpretation = "Rising volume + rising price = bullish conviction"
        elif volume_rising and price_down:
            signal = Signal.DOWN
            interpretation = "Rising volume + falling price = bearish conviction"
        else:
            signal = Signal.NEUTRAL
            interpretation = "No clear volume/price conviction"

        # Confidence based on volume magnitude and price move
        confidence = min(
            abs(volume_change_pct) / 50.0 * abs(price_change_pct) / 0.5, 1.0
        )
        confidence = max(confidence, 0.0)

        return CheckResult(
            name="volume_oi",
            signal=signal,
            confidence=round(confidence, 3),
            details={
                "open_interest": current_oi,
                "price_change_1h_pct": round(price_change_pct, 3),
                "recent_volume": round(recent_volume, 2),
                "volume_change_pct": round(volume_change_pct, 1),
                "interpretation": interpretation,
            },
            weight=WEIGHT_VOLUME_OI,
        )
    except Exception as e:
        return CheckResult(
            name="volume_oi",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={},
            error=f"Volume/OI check failed: {e}",
        )


def sample_volume_oi() -> CheckResult:
    """Sample data for --dry-run mode."""
    return CheckResult(
        name="volume_oi",
        signal=Signal.UP,
        confidence=0.55,
        details={
            "open_interest": 85000.0,
            "price_change_1h_pct": 0.35,
            "recent_volume": 12500.0,
            "volume_change_pct": 25.0,
            "interpretation": "Rising volume + rising price = bullish conviction",
        },
        weight=WEIGHT_VOLUME_OI,
    )
