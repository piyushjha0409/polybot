"""CLI entry point: python -m src.backtest --start 2025-01-01 --end 2025-12-31"""

import argparse
import asyncio

from .data_loader import load_or_fetch_data
from .simulator import run_backtest
from .reporter import print_report


def main():
    parser = argparse.ArgumentParser(
        description="Backtest the Polymarket BTC signal bot against historical data",
    )
    parser.add_argument(
        "--start", required=True,
        help="Start date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end", required=True,
        help="End date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--bankroll", type=float, default=300.0,
        help="Initial bankroll in USD (default: 300)",
    )
    parser.add_argument(
        "--cache-dir", default="data/",
        help="Cache directory for historical data (default: data/)",
    )
    parser.add_argument(
        "--refresh", action="store_true",
        help="Re-fetch data even if cached",
    )
    args = parser.parse_args()

    print(f"\n  Polymarket BTC Signal Bot — Backtester")
    print(f"  Period: {args.start} to {args.end}")
    print(f"  Bankroll: ${args.bankroll:,.0f}\n")

    data = asyncio.run(load_or_fetch_data(
        args.start, args.end, args.cache_dir, args.refresh,
    ))
    results = run_backtest(data, args.bankroll)
    print_report(results)


if __name__ == "__main__":
    main()
