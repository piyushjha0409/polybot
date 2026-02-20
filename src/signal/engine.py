from dataclasses import dataclass
from enum import Enum
from typing import Optional

from src.checks import CheckResult, Signal
from src.config import (
    BET_FULL_PCT,
    BET_HALF_PCT,
    BTC_EXHAUSTION_SOFT,
    DEFAULT_BANKROLL,
    MIN_EDGE_THRESHOLD,
    POLYMARKET_FEE_PCT,
    WEIGHT_BTC_15M,
    WEIGHT_BTC_1H,
    WEIGHT_FUNDING,
    WEIGHT_STOCK,
    WEIGHT_VOLUME_OI,
    WEIGHTED_SCORE_FULL,
    WEIGHTED_SCORE_HALF,
    WEIGHTED_SCORE_MIN,
)


class FinalSignal(Enum):
    BET_UP = "BET UP"
    BET_DOWN = "BET DOWN"
    SKIP = "SKIP"


class BetSize(Enum):
    FULL = "FULL"
    HALF = "HALF"
    NONE = "NONE"


@dataclass
class SignalOutput:
    signal: FinalSignal
    weighted_score: float             # 0.0-1.0 weighted confidence
    confidence_score: int             # 0-5 count of aligned signals (backward compat)
    has_value: bool
    edge_pct: Optional[float]        # estimated edge after fees
    bet_size: BetSize
    bet_amount_usd: float
    skip_reason: Optional[str]
    buy_side: Optional[str]           # "UP" or "DOWN"
    buy_price: Optional[float]
    potential_return_pct: Optional[float]
    btc: CheckResult
    btc_15m: Optional[CheckResult]
    stock: CheckResult
    funding: CheckResult
    volume_oi: Optional[CheckResult]
    polymarket: CheckResult
    kill: CheckResult


def compute_signal(
    btc: CheckResult,
    btc_15m: CheckResult,
    stock: CheckResult,
    funding: CheckResult,
    volume_oi: CheckResult,
    polymarket: CheckResult,
    kill: CheckResult,
    bankroll: int = DEFAULT_BANKROLL,
) -> SignalOutput:
    """Weighted signal engine — computes direction, edge, and bet size."""

    # 1. Kill conditions take priority (exhaustion handled separately below)
    if kill.kill:
        return _skip(
            reason=kill.kill_reason or "Kill condition active",
            btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
            volume_oi=volume_oi, polymarket=polymarket, kill=kill,
        )

    # 2. Collect all directional checks with their weights
    checks = [
        (btc_15m, WEIGHT_BTC_15M),
        (btc, WEIGHT_BTC_1H),
        (funding, WEIGHT_FUNDING),
        (stock, WEIGHT_STOCK),
        (volume_oi, WEIGHT_VOLUME_OI),
    ]

    # 3. Compute weighted scores for UP and DOWN
    up_score = 0.0
    down_score = 0.0
    up_count = 0
    down_count = 0

    for check, weight in checks:
        if check.signal == Signal.UP:
            up_score += check.confidence * weight
            up_count += 1
        elif check.signal == Signal.DOWN:
            down_score += check.confidence * weight
            down_count += 1

    # 4. Determine direction
    if up_score == 0 and down_score == 0:
        return _skip(
            reason="No directional signals",
            btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
            volume_oi=volume_oi, polymarket=polymarket, kill=kill,
        )

    if up_score > down_score:
        direction = "UP"
        weighted_score = up_score
        aligned_count = up_count
    elif down_score > up_score:
        direction = "DOWN"
        weighted_score = down_score
        aligned_count = down_count
    else:
        return _skip(
            reason="Conflicting signals (equal weighted scores)",
            btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
            volume_oi=volume_oi, polymarket=polymarket, kill=kill,
        )

    # 5. Soft exhaustion check
    exhaustion = btc.details.get("exhaustion", False)
    if exhaustion and BTC_EXHAUSTION_SOFT:
        change_4h = btc.details.get("change_4h", 0)
        exhaustion_dir = "UP" if change_4h > 0 else "DOWN"
        if exhaustion_dir != direction:
            return _skip(
                reason=f"BTC exhaustion ({change_4h:+.1f}% 4h) opposes {direction} signal",
                btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
                volume_oi=volume_oi, polymarket=polymarket, kill=kill,
            )
        else:
            # With-trend exhaustion: reduce score slightly
            weighted_score *= 0.85

    # 6. Minimum threshold check
    if weighted_score < WEIGHTED_SCORE_MIN:
        return _skip(
            reason=f"Weighted score {weighted_score:.2f} below minimum {WEIGHTED_SCORE_MIN}",
            btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
            volume_oi=volume_oi, polymarket=polymarket, kill=kill,
        )

    # 7. Edge calculation using Polymarket odds
    poly_details = polymarket.details
    btc_up_price = poly_details.get("up_price", 0.50)
    btc_down_price = poly_details.get("down_price", 0.50)
    price_sum_valid = poly_details.get("price_sum_valid", True)

    if direction == "UP":
        market_price = btc_up_price
        final_signal = FinalSignal.BET_UP
    else:
        market_price = btc_down_price
        final_signal = FinalSignal.BET_DOWN

    # Estimated probability from weighted score: maps [0, 1.0] to [0.50, 0.85]
    estimated_prob = min(0.50 + (weighted_score * 0.5), 0.85)
    edge = (estimated_prob - market_price - POLYMARKET_FEE_PCT) if price_sum_valid else 0.0
    has_value = edge > MIN_EDGE_THRESHOLD

    # 8. Bet sizing based on weighted_score + value
    if weighted_score >= WEIGHTED_SCORE_FULL:
        bet_size = BetSize.FULL
    elif weighted_score >= WEIGHTED_SCORE_HALF and has_value:
        bet_size = BetSize.FULL  # Upgrade with value
    elif weighted_score >= WEIGHTED_SCORE_HALF:
        bet_size = BetSize.HALF
    elif weighted_score >= WEIGHTED_SCORE_MIN and has_value:
        bet_size = BetSize.HALF
    else:
        return _skip(
            reason=f"Score {weighted_score:.2f} too low, no value edge",
            btc=btc, btc_15m=btc_15m, stock=stock, funding=funding,
            volume_oi=volume_oi, polymarket=polymarket, kill=kill,
        )

    # 9. Calculate bet economics
    if bet_size == BetSize.FULL:
        bet_amount = bankroll * BET_FULL_PCT
    else:
        bet_amount = bankroll * BET_HALF_PCT

    potential_return_pct = ((1.0 - market_price) / market_price) * 100 if market_price > 0 else 0

    return SignalOutput(
        signal=final_signal,
        weighted_score=round(weighted_score, 3),
        confidence_score=aligned_count,
        has_value=has_value,
        edge_pct=round(edge * 100, 1) if edge else None,
        bet_size=bet_size,
        bet_amount_usd=round(bet_amount, 2),
        skip_reason=None,
        buy_side=direction,
        buy_price=market_price,
        potential_return_pct=round(potential_return_pct, 1),
        btc=btc,
        btc_15m=btc_15m,
        stock=stock,
        funding=funding,
        volume_oi=volume_oi,
        polymarket=polymarket,
        kill=kill,
    )


def _skip(
    reason: str,
    btc: CheckResult,
    btc_15m: Optional[CheckResult],
    stock: CheckResult,
    funding: CheckResult,
    volume_oi: Optional[CheckResult],
    polymarket: CheckResult,
    kill: CheckResult,
) -> SignalOutput:
    """Helper to create a SKIP output."""
    return SignalOutput(
        signal=FinalSignal.SKIP,
        weighted_score=0.0,
        confidence_score=0,
        has_value=False,
        edge_pct=None,
        bet_size=BetSize.NONE,
        bet_amount_usd=0.0,
        skip_reason=reason,
        buy_side=None,
        buy_price=None,
        potential_return_pct=None,
        btc=btc,
        btc_15m=btc_15m,
        stock=stock,
        funding=funding,
        volume_oi=volume_oi,
        polymarket=polymarket,
        kill=kill,
    )
