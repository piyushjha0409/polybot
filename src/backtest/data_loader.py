"""Fetch and cache historical data for backtesting."""

import asyncio
import json
import os
from dataclasses import dataclass
from datetime import datetime

import httpx
import yfinance as yf

from src.config import BINANCE_FUNDING_URL, BINANCE_KLINES_URL, HTTP_TIMEOUT


@dataclass
class BacktestData:
    klines_15m: list[dict]
    klines_1h: list[dict]
    funding_rates: list[dict]
    spy_daily: list[dict]
    start_date: str
    end_date: str


def _to_ms(date_str: str) -> int:
    """Convert YYYY-MM-DD to milliseconds timestamp."""
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return int(dt.timestamp() * 1000)


def _cache_path(cache_dir: str, name: str, start: str, end: str) -> str:
    return os.path.join(cache_dir, f"{name}_{start}_{end}.json")


async def _fetch_binance_klines(
    client: httpx.AsyncClient,
    interval: str,
    start_ms: int,
    end_ms: int,
) -> list[dict]:
    """Fetch all klines between start and end, paginating as needed."""
    all_candles = []
    current_start = start_ms

    while current_start < end_ms:
        resp = await client.get(
            BINANCE_KLINES_URL,
            params={
                "symbol": "BTCUSDT",
                "interval": interval,
                "startTime": current_start,
                "endTime": end_ms,
                "limit": 1000,
            },
        )
        resp.raise_for_status()
        candles = resp.json()
        if not candles:
            break

        for c in candles:
            all_candles.append({
                "open_time": c[0],
                "open": float(c[1]),
                "high": float(c[2]),
                "low": float(c[3]),
                "close": float(c[4]),
                "volume": float(c[5]),
                "close_time": c[6],
            })

        current_start = candles[-1][0] + 1
        await asyncio.sleep(0.1)  # Rate limiting

    return all_candles


async def _fetch_funding_rates(
    client: httpx.AsyncClient,
    start_ms: int,
    end_ms: int,
) -> list[dict]:
    """Fetch all historical funding rates between start and end."""
    all_rates = []
    current_start = start_ms

    while current_start < end_ms:
        resp = await client.get(
            BINANCE_FUNDING_URL,
            params={
                "symbol": "BTCUSDT",
                "startTime": current_start,
                "endTime": end_ms,
                "limit": 1000,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        if not data:
            break

        for d in data:
            all_rates.append({
                "timestamp": d["fundingTime"],
                "rate": float(d["fundingRate"]) * 100,
            })

        current_start = data[-1]["fundingTime"] + 1
        await asyncio.sleep(0.1)

    return all_rates


def _fetch_spy_daily(start: str, end: str) -> list[dict]:
    """Fetch SPY daily data from yfinance."""
    ticker = yf.Ticker("SPY")
    hist = ticker.history(start=start, end=end)
    results = []
    for date, row in hist.iterrows():
        date_str = date.strftime("%Y-%m-%d")
        prev_close = row.get("Close", row.get("Open", 0))
        open_price = row.get("Open", 0)
        close_price = row.get("Close", 0)
        change_pct = ((close_price - open_price) / open_price * 100) if open_price else 0
        results.append({
            "date": date_str,
            "open": float(open_price),
            "close": float(close_price),
            "change_pct": round(float(change_pct), 3),
        })
    return results


async def load_or_fetch_data(
    start: str,
    end: str,
    cache_dir: str = "data/",
    refresh: bool = False,
) -> BacktestData:
    """Load cached data or fetch from APIs."""
    os.makedirs(cache_dir, exist_ok=True)

    start_ms = _to_ms(start)
    end_ms = _to_ms(end)

    # Check cache for each data type
    klines_15m_path = _cache_path(cache_dir, "btc_15m", start, end)
    klines_1h_path = _cache_path(cache_dir, "btc_1h", start, end)
    funding_path = _cache_path(cache_dir, "funding", start, end)
    spy_path = _cache_path(cache_dir, "spy", start, end)

    klines_15m = None
    klines_1h = None
    funding_rates = None
    spy_daily = None

    # Load from cache if available
    if not refresh:
        for path, name in [
            (klines_15m_path, "btc_15m"),
            (klines_1h_path, "btc_1h"),
            (funding_path, "funding"),
            (spy_path, "spy"),
        ]:
            if os.path.exists(path):
                with open(path) as f:
                    data = json.load(f)
                if name == "btc_15m":
                    klines_15m = data
                elif name == "btc_1h":
                    klines_1h = data
                elif name == "funding":
                    funding_rates = data
                elif name == "spy":
                    spy_daily = data

    # Fetch missing data
    async with httpx.AsyncClient(timeout=30.0) as client:
        tasks = []

        if klines_15m is None:
            print(f"  Fetching BTC 15m klines ({start} to {end})...")
            klines_15m = await _fetch_binance_klines(client, "15m", start_ms, end_ms)
            with open(klines_15m_path, "w") as f:
                json.dump(klines_15m, f)
            print(f"  Cached {len(klines_15m)} 15m candles")

        if klines_1h is None:
            print(f"  Fetching BTC 1h klines ({start} to {end})...")
            klines_1h = await _fetch_binance_klines(client, "1h", start_ms, end_ms)
            with open(klines_1h_path, "w") as f:
                json.dump(klines_1h, f)
            print(f"  Cached {len(klines_1h)} 1h candles")

        if funding_rates is None:
            print(f"  Fetching funding rates ({start} to {end})...")
            funding_rates = await _fetch_funding_rates(client, start_ms, end_ms)
            with open(funding_path, "w") as f:
                json.dump(funding_rates, f)
            print(f"  Cached {len(funding_rates)} funding rates")

    if spy_daily is None:
        print(f"  Fetching SPY daily ({start} to {end})...")
        spy_daily = _fetch_spy_daily(start, end)
        with open(spy_path, "w") as f:
            json.dump(spy_daily, f)
        print(f"  Cached {len(spy_daily)} SPY days")

    print(f"  Data loaded: {len(klines_15m)} 15m, {len(klines_1h)} 1h, "
          f"{len(funding_rates)} funding, {len(spy_daily)} SPY days\n")

    return BacktestData(
        klines_15m=klines_15m,
        klines_1h=klines_1h,
        funding_rates=funding_rates,
        spy_daily=spy_daily,
        start_date=start,
        end_date=end,
    )
