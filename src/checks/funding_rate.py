import httpx

from src.checks import CheckResult, Signal
from src.config import (
    BINANCE_FUNDING_URL,
    BYBIT_TICKER_URL,
    FUNDING_BEARISH_THRESHOLD,
    FUNDING_BULLISH_THRESHOLD,
    FUNDING_HISTORY_LIMIT,
    HTTP_TIMEOUT,
    WEIGHT_FUNDING,
)


async def _fetch_binance_funding(
    client: httpx.AsyncClient, limit: int = 1,
) -> tuple[list[float], str]:
    """Fetch funding rate history from Binance Futures. Returns ([rate_pct, ...], source)."""
    resp = await client.get(
        BINANCE_FUNDING_URL,
        params={"symbol": "BTCUSDT", "limit": limit},
    )
    resp.raise_for_status()
    data = resp.json()
    rates = [float(d["fundingRate"]) * 100 for d in data]
    return rates, "binance"


async def _fetch_bybit_funding(client: httpx.AsyncClient) -> tuple[list[float], str]:
    """Fetch funding rate from Bybit as fallback (single reading only)."""
    resp = await client.get(
        BYBIT_TICKER_URL,
        params={"category": "linear", "symbol": "BTCUSDT"},
    )
    resp.raise_for_status()
    data = resp.json()
    rate = float(data["result"]["list"][0]["fundingRate"]) * 100
    return [rate], "bybit"


async def check_funding_rate(client: httpx.AsyncClient) -> CheckResult:
    """Fetch BTC perpetual funding rate with 24h trend (Binance primary, Bybit fallback)."""
    try:
        try:
            rates, source = await _fetch_binance_funding(client, limit=FUNDING_HISTORY_LIMIT)
        except Exception:
            rates, source = await _fetch_bybit_funding(client)

        latest = rates[-1] if rates else 0.0
        mean_rate = sum(rates) / len(rates) if rates else 0.0

        # Trend: is funding getting more extreme or reverting?
        if len(rates) >= 4:
            mid = len(rates) // 2
            recent_mean = sum(rates[mid:]) / len(rates[mid:])
            older_mean = sum(rates[:mid]) / len(rates[:mid])
            trend_direction = "rising" if recent_mean > older_mean else "falling"
        else:
            trend_direction = "unknown"

        # Signal based on mean (more robust than single snapshot)
        if mean_rate < FUNDING_BULLISH_THRESHOLD:
            signal = Signal.UP
            interpretation = "Shorts consistently overcrowded (squeeze likely)"
        elif mean_rate > FUNDING_BEARISH_THRESHOLD:
            signal = Signal.DOWN
            interpretation = "Longs consistently overcrowded (dump likely)"
        else:
            signal = Signal.NEUTRAL
            interpretation = "Neutral positioning"

        # Confidence: higher when mean is extreme AND trend confirms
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
                "funding_rate_history": [round(r, 4) for r in rates],
                "trend_direction": trend_direction,
                "source": source,
                "interpretation": interpretation,
            },
            weight=WEIGHT_FUNDING,
        )
    except Exception as e:
        return CheckResult(
            name="funding_rate",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={},
            error=f"Funding rate check failed: {e}",
        )


def sample_funding_rate() -> CheckResult:
    """Sample data for --dry-run mode."""
    return CheckResult(
        name="funding_rate",
        signal=Signal.UP,
        confidence=0.6,
        details={
            "funding_rate": -0.015,
            "funding_rate_mean": -0.012,
            "funding_rate_history": [-0.008, -0.010, -0.011, -0.013, -0.012, -0.014, -0.013, -0.015],
            "trend_direction": "falling",
            "source": "binance",
            "interpretation": "Shorts consistently overcrowded (squeeze likely)",
        },
        weight=WEIGHT_FUNDING,
    )
