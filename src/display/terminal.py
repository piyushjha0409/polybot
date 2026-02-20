import json
from datetime import datetime, timedelta, timezone

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from src.signal.engine import BetSize, FinalSignal, SignalOutput


def _ist_now() -> datetime:
    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist)


def render_signal(output: SignalOutput, console: Console | None = None) -> None:
    """Render the full signal box to terminal using Rich."""
    if console is None:
        console = Console()

    now = _ist_now()
    time_str = now.strftime("%-I:%M %p")
    date_str = now.strftime("%b %d, %Y")
    day_str = now.strftime("%A")

    lines = Text()

    # Header
    lines.append(f"  POLYMARKET BTC SIGNAL BOT — {time_str} IST\n", style="bold white")
    lines.append(f"  {date_str} ({day_str})\n\n", style="dim")

    # BTC Price + 1h/4h + 15m
    btc = output.btc.details
    btc_15m = output.btc_15m.details if output.btc_15m else {}
    if btc:
        price = btc.get("btc_price", 0)
        chg_1h = btc.get("change_1h", 0)
        chg_4h = btc.get("change_4h", 0)
        chg_15m = btc_15m.get("change_15m", 0)
        chg_1h_color = "green" if chg_1h >= 0 else "red"
        chg_4h_color = "green" if chg_4h >= 0 else "red"
        chg_15m_color = "green" if chg_15m >= 0 else "red"
        lines.append("  BTC Price:     ", style="bold")
        lines.append(f"${price:,.0f} ", style="bold white")
        lines.append(f"({chg_15m:+.2f}% 15m) ", style=chg_15m_color)
        lines.append(f"({chg_1h:+.2f}% 1h) ", style=chg_1h_color)
        lines.append(f"({chg_4h:+.2f}% 4h)", style=chg_4h_color)
        # Volume ratio from 15m check
        vol_ratio = btc_15m.get("volume_ratio")
        if vol_ratio and vol_ratio > 1.5:
            lines.append(f" vol:{vol_ratio:.1f}x", style="bold cyan")
    else:
        lines.append("  BTC Price:     ", style="bold")
        lines.append("Error", style="yellow")
    if output.btc.error:
        lines.append(f" [{output.btc.error}]", style="dim yellow")
    lines.append("\n")

    # Volume / OI
    vol_oi = output.volume_oi.details if output.volume_oi else {}
    if vol_oi:
        oi = vol_oi.get("open_interest", 0)
        vol_chg = vol_oi.get("volume_change_pct", 0)
        vol_interp = vol_oi.get("interpretation", "")
        vol_color = "green" if vol_chg > 0 else "red" if vol_chg < 0 else "white"
        lines.append("  Volume/OI:     ", style="bold")
        lines.append(f"OI: {oi:,.0f} BTC  ", style="white")
        lines.append(f"Vol: {vol_chg:+.0f}% ", style=vol_color)
        lines.append(f"({vol_interp})", style="dim")
    elif output.volume_oi and output.volume_oi.error:
        lines.append("  Volume/OI:     ", style="bold")
        lines.append(f"Error [{output.volume_oi.error}]", style="dim yellow")
    lines.append("\n")

    # S&P 500
    stock = output.stock.details
    if stock:
        spy_chg = stock.get("daily_change_pct", 0)
        market_open = stock.get("market_open", False)
        spy_color = "green" if spy_chg >= 0 else "red"
        market_status = "Market Open" if market_open else "Market Closed"
        market_icon = "+" if market_open else "x"
        lines.append("  S&P 500:       ", style="bold")
        lines.append(f"{spy_chg:+.2f}% ", style=spy_color)
        lines.append(f"({market_status} {market_icon})", style="green" if market_open else "red")
    else:
        lines.append("  S&P 500:       ", style="bold")
        lines.append("Error", style="yellow")
    if output.stock.error:
        lines.append(f" [{output.stock.error}]", style="dim yellow")
    lines.append("\n")

    # Funding Rate with trend
    funding = output.funding.details
    if funding:
        rate = funding.get("funding_rate", 0)
        mean_rate = funding.get("funding_rate_mean")
        trend = funding.get("trend_direction", "")
        interp = funding.get("interpretation", "")
        rate_color = "green" if rate < 0 else "red" if rate > 0.02 else "white"
        lines.append("  Funding Rate:  ", style="bold")
        lines.append(f"{rate:.4f}% ", style=rate_color)
        if mean_rate is not None:
            lines.append(f"(mean: {mean_rate:.4f}%, trend: {trend}) ", style="dim")
        lines.append(f"({interp})", style="dim")
    else:
        lines.append("  Funding Rate:  ", style="bold")
        lines.append("Error", style="yellow")
    if output.funding.error:
        lines.append(f" [{output.funding.error}]", style="dim yellow")
    lines.append("\n")

    # Polymarket Odds — all markets
    poly = output.polymarket.details
    markets = poly.get("markets", {}) if poly else {}

    lines.append("  Polymarket (15m):\n", style="bold")
    if markets:
        for asset in ["BTC", "ETH", "SOL"]:
            m = markets.get(asset)
            if not m or m.get("error"):
                err = m.get("error", "Unavailable") if m else "Unavailable"
                lines.append(f"    {asset}:  ", style="bold")
                lines.append(f"{err}\n", style="dim yellow")
                continue
            up_pct = int(m["up_price"] * 100)
            down_pct = int(m["down_price"] * 100)
            if up_pct > down_pct:
                up_style, down_style = "bold green", "dim"
            elif down_pct > up_pct:
                up_style, down_style = "dim", "bold red"
            else:
                up_style, down_style = "white", "white"
            lines.append(f"    {asset}:  ", style="bold")
            lines.append(f"Up {up_pct}%", style=up_style)
            lines.append(" / ", style="dim")
            lines.append(f"Down {down_pct}%", style=down_style)
            lines.append("\n")
    else:
        lines.append("    Unavailable", style="yellow")
        if output.polymarket.error:
            lines.append(f" [{output.polymarket.error}]", style="dim yellow")
        lines.append("\n")

    # Price sum sanity check
    if poly:
        price_sum_valid = poly.get("price_sum_valid", True)
        if not price_sum_valid:
            price_sum = poly.get("price_sum", 0)
            lines.append(f"    Warning: price sum = {price_sum:.3f} (expected ~1.0)\n", style="bold yellow")

    lines.append("\n")

    # Kill Conditions
    kill_conditions = output.kill.details.get("conditions", [])
    lines.append("  Kill Conditions: ", style="bold")
    if kill_conditions:
        lines.append("\n")
        for cond in kill_conditions:
            lines.append(f"    - {cond}\n", style="bold red")
    else:
        lines.append("NONE +\n", style="bold green")

    # Exhaustion status (now handled by engine, not kill)
    btc_exhaustion = output.btc.details.get("exhaustion", False)
    if btc_exhaustion:
        chg_4h = output.btc.details.get("change_4h", 0)
        lines.append(f"  Exhaustion:    BTC {chg_4h:+.1f}% 4h (engine handles directionally)\n", style="dim yellow")

    lines.append("\n")

    # Signal
    if output.signal == FinalSignal.BET_UP:
        signal_style = "bold green"
        signal_icon = ">>>"
    elif output.signal == FinalSignal.BET_DOWN:
        signal_style = "bold red"
        signal_icon = ">>>"
    else:
        signal_style = "bold yellow"
        signal_icon = "---"

    lines.append(f"  {signal_icon} ", style=signal_style)
    lines.append(f"SIGNAL: {output.signal.value}", style=signal_style)
    if output.skip_reason:
        lines.append(f" — {output.skip_reason}", style="dim yellow")
    lines.append("\n")

    if output.signal != FinalSignal.SKIP:
        # Weighted confidence
        edge_str = f", {output.edge_pct:.1f}% edge" if output.edge_pct else ""
        lines.append(
            f"  Confidence: Score {output.weighted_score:.2f}"
            f" ({output.confidence_score}/5 aligned{edge_str})"
            + (" + value" if output.has_value else "")
            + "\n",
            style="white",
        )
        lines.append(
            f"  Suggested size: {output.bet_size.value} (${output.bet_amount_usd:.0f})\n",
            style="white",
        )
        lines.append("\n")

        if output.buy_price:
            lines.append(
                f"  Buy {output.buy_side} shares at ${output.buy_price:.2f}\n",
                style="bold white",
            )
            lines.append(
                f"  If win: +${(1.0 - output.buy_price):.2f}/share"
                f" ({output.potential_return_pct:.0f}% return)\n",
                style="green",
            )
            lines.append(
                f"  If lose: -${output.buy_price:.2f}/share\n",
                style="red",
            )

    panel = Panel(
        lines,
        box=box.DOUBLE,
        expand=False,
        padding=(1, 2),
    )
    console.print(panel)


def render_json(output: SignalOutput) -> str:
    """Return JSON representation of signal output."""
    data = {
        "timestamp": _ist_now().isoformat(),
        "signal": output.signal.value,
        "weighted_score": output.weighted_score,
        "confidence_score": output.confidence_score,
        "has_value": output.has_value,
        "edge_pct": output.edge_pct,
        "bet_size": output.bet_size.value,
        "bet_amount_usd": output.bet_amount_usd,
        "skip_reason": output.skip_reason,
        "buy_side": output.buy_side,
        "buy_price": output.buy_price,
        "potential_return_pct": output.potential_return_pct,
        "checks": {
            "btc_momentum": {
                "signal": output.btc.signal.value,
                "details": output.btc.details,
                "error": output.btc.error,
            },
            "btc_momentum_15m": {
                "signal": output.btc_15m.signal.value,
                "details": output.btc_15m.details,
                "error": output.btc_15m.error,
            } if output.btc_15m else None,
            "stock_market": {
                "signal": output.stock.signal.value,
                "details": output.stock.details,
                "error": output.stock.error,
            },
            "funding_rate": {
                "signal": output.funding.signal.value,
                "details": output.funding.details,
                "error": output.funding.error,
            },
            "volume_oi": {
                "signal": output.volume_oi.signal.value,
                "details": output.volume_oi.details,
                "error": output.volume_oi.error,
            } if output.volume_oi else None,
            "polymarket": {
                "signal": output.polymarket.signal.value,
                "markets": output.polymarket.details.get("markets", {}),
                "btc_odds": {
                    "up_price": output.polymarket.details.get("up_price"),
                    "down_price": output.polymarket.details.get("down_price"),
                    "price_sum_valid": output.polymarket.details.get("price_sum_valid"),
                },
                "error": output.polymarket.error,
            },
            "kill_conditions": {
                "kill": output.kill.kill,
                "details": output.kill.details,
            },
        },
    }
    return json.dumps(data, indent=2)


def render_history(history: list[dict], stats: dict, console: Console | None = None) -> None:
    """Render signal history table and stats."""
    if console is None:
        console = Console()

    # Stats summary
    stats_text = Text()
    stats_text.append("\n  Signal History Stats\n\n", style="bold white")
    stats_text.append(f"  Total Bets: {stats['total']}  |  ", style="white")
    stats_text.append(f"Wins: {stats['wins']}  |  ", style="green")
    stats_text.append(f"Losses: {stats['losses']}  |  ", style="red")
    stats_text.append(f"Pending: {stats['pending']}\n", style="yellow")
    stats_text.append(f"  Win Rate: {stats['win_rate']}%  |  ", style="bold")
    pnl_color = "green" if stats["total_pnl"] >= 0 else "red"
    stats_text.append(f"Total P&L: ${stats['total_pnl']:+.2f}\n", style=pnl_color)

    console.print(Panel(stats_text, box=box.ROUNDED, expand=False))

    if not history:
        console.print("\n  No signals recorded yet.\n", style="dim")
        return

    # History table
    table = Table(box=box.SIMPLE_HEAVY, show_lines=True)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Time", width=18)
    table.add_column("Signal", width=10)
    table.add_column("Score", width=6)
    table.add_column("BTC", width=10)
    table.add_column("Amount", width=8)
    table.add_column("Result", width=8)
    table.add_column("P&L", width=8)

    for row in history:
        sig = row["signal"]
        if sig == "BET UP":
            sig_style = "green"
        elif sig == "BET DOWN":
            sig_style = "red"
        else:
            sig_style = "yellow"

        result = row.get("result") or "pending"
        result_style = "green" if result == "win" else "red" if result == "loss" else "dim"

        pnl = row.get("pnl")
        pnl_str = f"${pnl:+.2f}" if pnl is not None else "-"
        pnl_style = "green" if pnl and pnl > 0 else "red" if pnl and pnl < 0 else "dim"

        btc_price = row.get("btc_price")
        btc_str = f"${btc_price:,.0f}" if btc_price else "-"

        # Show weighted_score if available, else fall back to confidence
        w_score = row.get("weighted_score")
        if w_score is not None:
            score_str = f"{w_score:.2f}"
        else:
            score_str = f"{row['confidence']}/3"

        table.add_row(
            str(row["id"]),
            row["timestamp"][:16],
            Text(sig, style=sig_style),
            score_str,
            btc_str,
            f"${row['bet_amount']:.0f}" if row.get("bet_amount") else "-",
            Text(result, style=result_style),
            Text(pnl_str, style=pnl_style),
        )

    console.print(table)
