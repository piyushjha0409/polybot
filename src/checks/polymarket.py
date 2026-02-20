import asyncio
import json
import time
from dataclasses import dataclass
from typing import Optional

import httpx

from src.checks import CheckResult, Signal
from src.config import (
    HTTP_TIMEOUT,
    POLYMARKET_CLOB_BASE,
    PRICE_SUM_TOLERANCE,
    VALUE_THRESHOLD,
)

GAMMA_MARKETS_URL = "https://gamma-api.polymarket.com/markets"

# Slug prefixes for each asset
ASSETS = [
    {"name": "BTC", "slug_prefix": "btc-updown-15m"},
    {"name": "ETH", "slug_prefix": "eth-updown-15m"},
    {"name": "SOL", "slug_prefix": "sol-updown-15m"},
]


@dataclass
class MarketOdds:
    asset: str
    question: str
    up_price: float
    down_price: float
    up_token_id: Optional[str]
    down_token_id: Optional[str]
    error: Optional[str] = None


def _compute_window_timestamps() -> list[int]:
    """Compute current, previous, and next 15-minute window timestamps."""
    now = int(time.time())
    current_window = now - (now % 900)
    return [
        current_window,
        current_window - 900,
        current_window + 900,
        current_window - 1800,
    ]


def _parse_json_field(raw, default=None):
    """Parse a field that may be a JSON string or already a list."""
    if default is None:
        default = []
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return default
    return raw if raw else default


async def _fetch_market_by_slug(
    client: httpx.AsyncClient, slug: str
) -> dict | None:
    """Fetch a single market by slug from Gamma API."""
    resp = await client.get(
        GAMMA_MARKETS_URL,
        params={"slug": slug, "closed": "false"},
    )
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, list) and len(data) > 0:
        return data[0]
    return None


async def _fetch_asset_market(
    client: httpx.AsyncClient, asset_name: str, slug_prefix: str
) -> MarketOdds:
    """Fetch the active 15m Up/Down market for a single asset."""
    try:
        timestamps = _compute_window_timestamps()

        # Try each timestamp until we find an active market
        market = None
        for ts in timestamps:
            slug = f"{slug_prefix}-{ts}"
            try:
                market = await _fetch_market_by_slug(client, slug)
                if market and not market.get("closed", True):
                    break
                market = None
            except Exception:
                continue

        if not market:
            return MarketOdds(
                asset=asset_name, question="", up_price=0, down_price=0,
                up_token_id=None, down_token_id=None,
                error=f"No active {asset_name} market found",
            )

        question = market.get("question", market.get("slug", ""))
        outcomes = market.get("outcomes", [])
        outcome_prices = _parse_json_field(market.get("outcomePrices", "[]"))
        clob_token_ids = _parse_json_field(market.get("clobTokenIds", "[]"))

        # Determine Up vs Down index
        up_idx, down_idx = 0, 1
        for i, outcome in enumerate(outcomes):
            name = str(outcome).lower()
            if "up" in name:
                up_idx = i
            elif "down" in name:
                down_idx = i

        # Try CLOB midpoint prices
        up_price = None
        down_price = None

        if len(clob_token_ids) >= 2:
            try:
                up_resp, down_resp = await asyncio.gather(
                    client.get(
                        f"{POLYMARKET_CLOB_BASE}/midpoint",
                        params={"token_id": clob_token_ids[up_idx]},
                    ),
                    client.get(
                        f"{POLYMARKET_CLOB_BASE}/midpoint",
                        params={"token_id": clob_token_ids[down_idx]},
                    ),
                )
                if up_resp.status_code == 200:
                    mid = up_resp.json().get("mid")
                    if mid:
                        up_price = float(mid)
                if down_resp.status_code == 200:
                    mid = down_resp.json().get("mid")
                    if mid:
                        down_price = float(mid)
            except Exception:
                pass

        # Fallback to Gamma outcome prices
        if up_price is None and len(outcome_prices) > up_idx:
            up_price = float(outcome_prices[up_idx])
        if down_price is None and len(outcome_prices) > down_idx:
            down_price = float(outcome_prices[down_idx])

        # Last resort
        if up_price is None:
            up_price = float(market.get("bestAsk", 0.50))
        if down_price is None:
            down_price = 1.0 - up_price if up_price else 0.50

        return MarketOdds(
            asset=asset_name,
            question=question,
            up_price=round(up_price, 2),
            down_price=round(down_price, 2),
            up_token_id=clob_token_ids[up_idx] if len(clob_token_ids) > up_idx else None,
            down_token_id=clob_token_ids[down_idx] if len(clob_token_ids) > down_idx else None,
        )
    except Exception as e:
        return MarketOdds(
            asset=asset_name, question="", up_price=0, down_price=0,
            up_token_id=None, down_token_id=None,
            error=f"{asset_name} market fetch failed: {e}",
        )


async def check_polymarket(client: httpx.AsyncClient) -> CheckResult:
    """Fetch BTC, ETH, and SOL 15-min Up/Down markets in parallel."""
    try:
        # Fetch all 3 markets in parallel
        results = await asyncio.gather(
            *[
                _fetch_asset_market(client, asset["name"], asset["slug_prefix"])
                for asset in ASSETS
            ]
        )

        markets = {}
        errors = []
        for odds in results:
            markets[odds.asset] = {
                "question": odds.question,
                "up_price": odds.up_price,
                "down_price": odds.down_price,
                "up_token_id": odds.up_token_id,
                "down_token_id": odds.down_token_id,
                "error": odds.error,
            }
            if odds.error:
                errors.append(odds.error)

        # BTC market data for signal engine
        btc_market = markets.get("BTC", {})
        btc_up = btc_market.get("up_price", 0.50)
        btc_down = btc_market.get("down_price", 0.50)

        # Sanity check: up + down should be ~1.0
        price_sum = btc_up + btc_down
        price_sum_valid = abs(price_sum - 1.0) <= PRICE_SUM_TOLERANCE

        combined_error = "; ".join(errors) if errors else None

        return CheckResult(
            name="polymarket",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={
                "markets": markets,
                # BTC fields kept at top level for signal engine compatibility
                "up_price": btc_up,
                "down_price": btc_down,
                "up_token_id": btc_market.get("up_token_id"),
                "down_token_id": btc_market.get("down_token_id"),
                "price_sum": round(price_sum, 3),
                "price_sum_valid": price_sum_valid,
                "market_question": btc_market.get("question", ""),
            },
            error=combined_error if len(errors) == len(ASSETS) else None,
        )
    except Exception as e:
        return CheckResult(
            name="polymarket",
            signal=Signal.NEUTRAL,
            confidence=0.0,
            details={"markets": {}},
            error=f"Polymarket check failed: {e}",
        )


def sample_polymarket() -> CheckResult:
    """Sample data for --dry-run mode."""
    return CheckResult(
        name="polymarket",
        signal=Signal.NEUTRAL,
        confidence=0.0,
        details={
            "markets": {
                "BTC": {
                    "question": "Bitcoin Up or Down - 9:30 PM to 9:45 PM ET",
                    "up_price": 0.47,
                    "down_price": 0.53,
                    "up_token_id": "sample-btc-up",
                    "down_token_id": "sample-btc-down",
                    "error": None,
                },
                "ETH": {
                    "question": "Ethereum Up or Down - 9:30 PM to 9:45 PM ET",
                    "up_price": 0.52,
                    "down_price": 0.48,
                    "up_token_id": "sample-eth-up",
                    "down_token_id": "sample-eth-down",
                    "error": None,
                },
                "SOL": {
                    "question": "Solana Up or Down - 9:30 PM to 9:45 PM ET",
                    "up_price": 0.44,
                    "down_price": 0.56,
                    "up_token_id": "sample-sol-up",
                    "down_token_id": "sample-sol-down",
                    "error": None,
                },
            },
            "up_price": 0.47,
            "down_price": 0.53,
            "up_token_id": "sample-btc-up",
            "down_token_id": "sample-btc-down",
            "price_sum": 1.0,
            "price_sum_valid": True,
            "market_question": "Bitcoin Up or Down - 9:30 PM to 9:45 PM ET",
        },
    )
