import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.config import DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL,
    signal      TEXT NOT NULL,
    confidence  INTEGER NOT NULL,
    has_value   INTEGER NOT NULL,
    bet_size    TEXT NOT NULL,
    bet_amount  REAL NOT NULL,
    buy_side    TEXT,
    buy_price   REAL,
    btc_price   REAL,
    btc_1h_chg  REAL,
    btc_4h_chg  REAL,
    spy_chg     REAL,
    funding     REAL,
    poly_up     REAL,
    poly_down   REAL,
    skip_reason TEXT,
    result      TEXT,
    pnl         REAL
);
"""

# V2 migration: add columns for enhanced signals
_V2_MIGRATIONS = [
    "ALTER TABLE signals ADD COLUMN btc_15m_chg REAL",
    "ALTER TABLE signals ADD COLUMN weighted_score REAL",
    "ALTER TABLE signals ADD COLUMN edge_pct REAL",
    "ALTER TABLE signals ADD COLUMN oi_value REAL",
    "ALTER TABLE signals ADD COLUMN volume_chg REAL",
    "ALTER TABLE signals ADD COLUMN funding_mean REAL",
]


def _migrate_v2(conn: sqlite3.Connection) -> None:
    """Add v2 columns if they don't exist yet."""
    for sql in _V2_MIGRATIONS:
        try:
            conn.execute(sql)
        except sqlite3.OperationalError:
            pass  # Column already exists


def init_db(path: str = DB_PATH) -> None:
    with sqlite3.connect(path) as conn:
        conn.executescript(_SCHEMA)
        _migrate_v2(conn)


def record_signal(output, path: str = DB_PATH) -> int:
    """Insert a signal record. Returns the row ID."""
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist).isoformat()

    btc_details = output.btc.details
    stock_details = output.stock.details
    funding_details = output.funding.details
    poly_details = output.polymarket.details

    # New v2 fields
    btc_15m_chg = None
    if output.btc_15m:
        btc_15m_chg = output.btc_15m.details.get("change_15m")

    oi_value = None
    volume_chg = None
    if output.volume_oi:
        oi_value = output.volume_oi.details.get("open_interest")
        volume_chg = output.volume_oi.details.get("volume_change_pct")

    with sqlite3.connect(path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO signals (
                timestamp, signal, confidence, has_value, bet_size,
                bet_amount, buy_side, buy_price, btc_price,
                btc_1h_chg, btc_4h_chg, spy_chg, funding,
                poly_up, poly_down, skip_reason,
                btc_15m_chg, weighted_score, edge_pct,
                oi_value, volume_chg, funding_mean
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now,
                output.signal.value,
                output.confidence_score,
                1 if output.has_value else 0,
                output.bet_size.value,
                output.bet_amount_usd,
                output.buy_side,
                output.buy_price,
                btc_details.get("btc_price"),
                btc_details.get("change_1h"),
                btc_details.get("change_4h"),
                stock_details.get("daily_change_pct"),
                funding_details.get("funding_rate"),
                poly_details.get("up_price"),
                poly_details.get("down_price"),
                output.skip_reason,
                btc_15m_chg,
                output.weighted_score,
                output.edge_pct,
                oi_value,
                volume_chg,
                funding_details.get("funding_rate_mean"),
            ),
        )
        return cursor.lastrowid


def record_result(result: str, record_id: Optional[int] = None, path: str = DB_PATH) -> None:
    """Record win/loss for a signal. Updates most recent if record_id is None."""
    with sqlite3.connect(path) as conn:
        if record_id is None:
            row = conn.execute(
                "SELECT id, bet_amount, buy_price FROM signals WHERE result IS NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                raise ValueError("No pending signal found to update")
            record_id, bet_amount, buy_price = row
        else:
            row = conn.execute(
                "SELECT bet_amount, buy_price FROM signals WHERE id = ?", (record_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Signal #{record_id} not found")
            bet_amount, buy_price = row

        # Calculate P&L
        if result == "win" and buy_price and buy_price > 0:
            pnl = bet_amount * ((1.0 - buy_price) / buy_price)
        elif result == "loss":
            pnl = -bet_amount
        else:
            pnl = 0.0

        conn.execute(
            "UPDATE signals SET result = ?, pnl = ? WHERE id = ?",
            (result, round(pnl, 2), record_id),
        )


def get_history(limit: int = 20, path: str = DB_PATH) -> list[dict]:
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_stats(path: str = DB_PATH) -> dict:
    with sqlite3.connect(path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM signals WHERE signal != 'SKIP'").fetchone()[0]
        wins = conn.execute("SELECT COUNT(*) FROM signals WHERE result = 'win'").fetchone()[0]
        losses = conn.execute("SELECT COUNT(*) FROM signals WHERE result = 'loss'").fetchone()[0]
        pending = conn.execute(
            "SELECT COUNT(*) FROM signals WHERE result IS NULL AND signal != 'SKIP'"
        ).fetchone()[0]
        total_pnl_row = conn.execute("SELECT COALESCE(SUM(pnl), 0) FROM signals").fetchone()
        total_pnl = total_pnl_row[0] if total_pnl_row else 0.0
        win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0

        return {
            "total": total,
            "wins": wins,
            "losses": losses,
            "pending": pending,
            "win_rate": round(win_rate, 1),
            "total_pnl": round(total_pnl, 2),
        }
