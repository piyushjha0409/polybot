"""Compute and display backtest metrics."""

import math
from dataclasses import dataclass
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from .simulator import BacktestResults


@dataclass
class BacktestReport:
    total_windows: int
    total_trades: int
    total_skips: int
    skip_rate: float
    wins: int
    losses: int
    hit_rate: float
    total_pnl: float
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: float
    avg_pnl_per_trade: float
    best_trade: float
    worst_trade: float
    final_bankroll: float
    initial_bankroll: float
    roi_pct: float
    avg_weighted_score: float


def _compute_report(results: BacktestResults) -> BacktestReport:
    """Compute all metrics from backtest results."""
    all_trades = results.trades
    actual_trades = [t for t in all_trades if t.signal != "SKIP"]
    skips = [t for t in all_trades if t.signal == "SKIP"]

    total_windows = len(all_trades)
    total_trades = len(actual_trades)
    total_skips = len(skips)
    skip_rate = total_skips / total_windows if total_windows > 0 else 0

    wins = sum(1 for t in actual_trades if t.won)
    losses = sum(1 for t in actual_trades if t.won is False)
    hit_rate = wins / total_trades if total_trades > 0 else 0

    total_pnl = sum(t.pnl for t in actual_trades)

    # Max drawdown
    peak = results.initial_bankroll
    max_dd = 0.0
    for t in all_trades:
        if t.bankroll_after > peak:
            peak = t.bankroll_after
        dd = peak - t.bankroll_after
        if dd > max_dd:
            max_dd = dd
    max_dd_pct = (max_dd / results.initial_bankroll * 100) if results.initial_bankroll > 0 else 0

    # Sharpe ratio (annualized)
    if total_trades > 1:
        returns = [t.pnl / t.bet_amount for t in actual_trades if t.bet_amount > 0]
        if returns:
            mean_ret = sum(returns) / len(returns)
            variance = sum((r - mean_ret) ** 2 for r in returns) / len(returns)
            std_ret = math.sqrt(variance) if variance > 0 else 0
            # Approximate trades per year: 4 per hour * 12 active hours * 252 trading days
            trades_per_year = 4 * 12 * 252
            sharpe = (mean_ret / std_ret) * math.sqrt(trades_per_year) if std_ret > 0 else 0
        else:
            sharpe = 0
    else:
        sharpe = 0

    avg_pnl = total_pnl / total_trades if total_trades > 0 else 0
    best = max((t.pnl for t in actual_trades), default=0)
    worst = min((t.pnl for t in actual_trades), default=0)

    roi = ((results.final_bankroll - results.initial_bankroll) / results.initial_bankroll * 100
           if results.initial_bankroll > 0 else 0)

    avg_score = (
        sum(t.weighted_score for t in actual_trades) / total_trades
        if total_trades > 0 else 0
    )

    return BacktestReport(
        total_windows=total_windows,
        total_trades=total_trades,
        total_skips=total_skips,
        skip_rate=round(skip_rate * 100, 1),
        wins=wins,
        losses=losses,
        hit_rate=round(hit_rate * 100, 1),
        total_pnl=round(total_pnl, 2),
        max_drawdown=round(max_dd, 2),
        max_drawdown_pct=round(max_dd_pct, 1),
        sharpe_ratio=round(sharpe, 2),
        avg_pnl_per_trade=round(avg_pnl, 2),
        best_trade=round(best, 2),
        worst_trade=round(worst, 2),
        final_bankroll=results.final_bankroll,
        initial_bankroll=results.initial_bankroll,
        roi_pct=round(roi, 1),
        avg_weighted_score=round(avg_score, 3),
    )


def print_report(results: BacktestResults, console: Console | None = None) -> None:
    """Print a Rich-formatted backtest summary."""
    if console is None:
        console = Console()

    report = _compute_report(results)

    # Summary Panel
    summary = Text()
    summary.append("  BACKTEST RESULTS\n", style="bold white")
    summary.append(f"  Period: {results.start_date} to {results.end_date}\n\n", style="dim")

    summary.append("  Performance\n", style="bold underline")
    roi_color = "green" if report.roi_pct >= 0 else "red"
    pnl_color = "green" if report.total_pnl >= 0 else "red"
    summary.append(f"  Initial Bankroll:   ${report.initial_bankroll:,.2f}\n", style="white")
    summary.append(f"  Final Bankroll:     ${report.final_bankroll:,.2f}\n", style=roi_color)
    summary.append(f"  Total P&L:          ${report.total_pnl:+,.2f}\n", style=pnl_color)
    summary.append(f"  ROI:                {report.roi_pct:+.1f}%\n", style=roi_color)
    summary.append("\n")

    summary.append("  Trade Statistics\n", style="bold underline")
    summary.append(f"  Total Windows:      {report.total_windows}\n", style="white")
    summary.append(f"  Total Trades:       {report.total_trades}\n", style="white")
    summary.append(f"  Skips:              {report.total_skips} ({report.skip_rate}%)\n", style="dim")
    summary.append(f"  Wins:               {report.wins}\n", style="green")
    summary.append(f"  Losses:             {report.losses}\n", style="red")
    hit_color = "green" if report.hit_rate > 50 else "red"
    summary.append(f"  Hit Rate:           {report.hit_rate}%\n", style=hit_color)
    summary.append("\n")

    summary.append("  Risk Metrics\n", style="bold underline")
    summary.append(f"  Sharpe Ratio:       {report.sharpe_ratio}\n",
                   style="green" if report.sharpe_ratio > 1 else "yellow" if report.sharpe_ratio > 0 else "red")
    summary.append(f"  Max Drawdown:       ${report.max_drawdown:,.2f} ({report.max_drawdown_pct}%)\n", style="red")
    summary.append(f"  Avg P&L per Trade:  ${report.avg_pnl_per_trade:+.2f}\n",
                   style="green" if report.avg_pnl_per_trade > 0 else "red")
    summary.append(f"  Best Trade:         ${report.best_trade:+.2f}\n", style="green")
    summary.append(f"  Worst Trade:        ${report.worst_trade:+.2f}\n", style="red")
    summary.append(f"  Avg Weighted Score: {report.avg_weighted_score}\n", style="white")

    console.print(Panel(summary, box=box.DOUBLE, expand=False, padding=(1, 2)))

    # Note about limitations
    console.print(
        "\n  Note: Polymarket odds simulated at 50/50 (no historical data)."
        "\n  Actual performance depends on real market odds and execution.\n",
        style="dim yellow",
    )

    # Recent trades sample (last 20)
    actual_trades = [t for t in results.trades if t.signal != "SKIP"]
    if actual_trades:
        table = Table(
            title="Recent Trades (last 20)",
            box=box.SIMPLE_HEAVY,
            show_lines=True,
        )
        table.add_column("Time", width=16)
        table.add_column("Signal", width=10)
        table.add_column("Score", width=6)
        table.add_column("Actual", width=6)
        table.add_column("Won", width=4)
        table.add_column("Bet", width=8)
        table.add_column("P&L", width=8)
        table.add_column("Bankroll", width=10)

        for t in actual_trades[-20:]:
            sig_style = "green" if "UP" in t.signal else "red"
            won_str = "Y" if t.won else "N"
            won_style = "green" if t.won else "red"
            pnl_style = "green" if t.pnl > 0 else "red"

            table.add_row(
                t.datetime_str,
                Text(t.signal, style=sig_style),
                f"{t.weighted_score:.2f}",
                t.actual,
                Text(won_str, style=won_style),
                f"${t.bet_amount:.0f}",
                Text(f"${t.pnl:+.2f}", style=pnl_style),
                f"${t.bankroll_after:,.0f}",
            )

        console.print(table)
