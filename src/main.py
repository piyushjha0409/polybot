import argparse
import asyncio

import httpx

from src.checks.btc_momentum import (
    check_btc_momentum,
    check_btc_momentum_15m,
    sample_btc_momentum,
    sample_btc_momentum_15m,
)
from src.checks.funding_rate import check_funding_rate, sample_funding_rate
from src.checks.kill_conditions import check_kill_conditions
from src.checks.polymarket import check_polymarket, sample_polymarket
from src.checks.stock_market import check_stock_market, sample_stock_market
from src.checks.volume_oi import check_volume_oi, sample_volume_oi
from src.config import DEFAULT_BANKROLL, HTTP_TIMEOUT
from src.db.tracker import get_history, get_stats, init_db, record_result, record_signal
from src.display.terminal import render_history, render_json, render_signal
from src.signal.engine import compute_signal


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Polymarket BTC Up/Down Signal Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Use sample data instead of live APIs",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON instead of terminal display",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="Log this signal to SQLite history",
    )
    parser.add_argument(
        "--result",
        choices=["win", "loss"],
        help="Record outcome for the most recent signal",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Show past signals and win/loss stats",
    )
    parser.add_argument(
        "--bankroll",
        type=int,
        default=DEFAULT_BANKROLL,
        help=f"Bankroll in USD (default: {DEFAULT_BANKROLL})",
    )
    return parser.parse_args()


async def run_checks(dry_run: bool = False):
    """Run all checks — in parallel for live, sample data for dry-run."""
    if dry_run:
        btc = sample_btc_momentum()
        btc_15m = sample_btc_momentum_15m()
        stock = sample_stock_market()
        funding = sample_funding_rate()
        volume_oi = sample_volume_oi()
        poly = sample_polymarket()
    else:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            btc, btc_15m, stock, funding, volume_oi, poly = await asyncio.gather(
                check_btc_momentum(client),
                check_btc_momentum_15m(client),
                check_stock_market(),
                check_funding_rate(client),
                check_volume_oi(client),
                check_polymarket(client),
            )

    kill = check_kill_conditions(btc, stock, funding, poly)
    return btc, btc_15m, stock, funding, volume_oi, poly, kill


async def main() -> None:
    args = parse_args()
    init_db()

    if args.history:
        history = get_history()
        stats = get_stats()
        render_history(history, stats)
        return

    if args.result:
        record_result(args.result)
        print(f"  Recorded result: {args.result}")
        return

    btc, btc_15m, stock, funding, volume_oi, poly, kill = await run_checks(
        dry_run=args.dry_run,
    )
    output = compute_signal(
        btc, btc_15m, stock, funding, volume_oi, poly, kill,
        bankroll=args.bankroll,
    )

    if args.json:
        print(render_json(output))
    else:
        render_signal(output)

    if args.record:
        row_id = record_signal(output)
        print(f"\n  Signal recorded (ID: {row_id})")


if __name__ == "__main__":
    asyncio.run(main())
