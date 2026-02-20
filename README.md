# Polymarket BTC Signal Bot

A real-time BTC Up/Down signal bot for Polymarket betting. The bot **does not execute trades** — it runs 5 analysis checks and gives a clear **BET UP / BET DOWN / SKIP** recommendation with a confidence score.

## How It Works

Every run, the bot performs 5 checks in parallel (~2-3 seconds total):

### 1. BTC Momentum
- Fetches BTC/USDT price from Binance (1h klines)
- Calculates % change over last 1 hour and 4 hours
- **UP** if 1h change > +0.3%, **DOWN** if < -0.3%
- Flags exhaustion if BTC moved 3%+ in 4 hours

### 2. US Stock Market Direction
- Fetches S&P 500 (SPY) price via Yahoo Finance
- **UP** if S&P is green +0.3%+, **DOWN** if red -0.3%+
- Detects if market is closed (weekends, off-hours)

### 3. BTC Funding Rate
- Fetches perpetual funding rate from Binance Futures (Bybit backup)
- **UP** if funding < -0.01% (shorts overcrowded, squeeze likely)
- **DOWN** if funding > 0.03% (longs overcrowded)

### 4. Polymarket Odds
- Discovers current BTC Up/Down market via Polymarket Gamma API
- Fetches live prices via CLOB API
- Detects value: if our signals say UP but market odds show Up ≤ 50%

### 5. Kill Conditions
- Weekend → SKIP
- US market closed → SKIP
- BTC exhaustion (3%+ in 4h) → SKIP
- All signals flat → SKIP (no edge)
- Major economic event (FOMC, CPI, NFP) → SKIP

## Signal Decision Matrix

| Aligned Signals | Value Odds? | Decision | Bet Size |
|----------------|-------------|----------|----------|
| 3/3 | Any | BET | FULL (5%) |
| 2/3 | Yes | BET | FULL (5%) |
| 2/3 | No | BET | HALF (2.5%) |
| 1/3 | Yes | BET | HALF (2.5%) |
| 1/3 | No | SKIP | - |
| 0/3 or conflicting | Any | SKIP | - |

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Run with sample data (no API calls)
python -m src.main --dry-run

# Run live
python -m src.main
```

## Usage

```bash
# Standard run — live API data, Rich terminal output
python -m src.main

# Dry run — sample data, no network calls
python -m src.main --dry-run

# JSON output (for scripting/webhooks)
python -m src.main --json

# Record this signal to history
python -m src.main --record

# Record outcome of last bet
python -m src.main --result win
python -m src.main --result loss

# View signal history and stats
python -m src.main --history

# Custom bankroll
python -m src.main --bankroll 500

# Quick run script
./run.sh --dry-run
```

## Configuration

Edit `src/config.py` to adjust thresholds:

| Setting | Default | Description |
|---------|---------|-------------|
| `BTC_MOMENTUM_THRESHOLD` | 0.3% | Min 1h change for signal |
| `BTC_EXHAUSTION_THRESHOLD` | 3.0% | 4h change that triggers kill |
| `SPY_THRESHOLD` | 0.3% | Min S&P daily change for signal |
| `FUNDING_BULLISH_THRESHOLD` | -0.01% | Below = shorts overcrowded |
| `FUNDING_BEARISH_THRESHOLD` | 0.03% | Above = longs overcrowded |
| `VALUE_THRESHOLD` | 0.50 | Max Polymarket odds for value |
| `DEFAULT_BANKROLL` | $300 | Default betting bankroll |

## API Endpoints Used

All public, no authentication required:

- **Binance BTC Price**: `GET https://api.binance.com/api/v3/klines`
- **Binance Funding Rate**: `GET https://fapi.binance.com/fapi/v1/fundingRate`
- **Bybit Funding Rate**: `GET https://api.bybit.com/v5/market/tickers`
- **Polymarket Gamma API**: `GET https://gamma-api.polymarket.com/events`
- **Polymarket CLOB API**: `GET https://clob.polymarket.com/midpoint`
- **S&P 500 (SPY)**: via `yfinance` Python library

## Project Structure

```
polybot/
├── src/
│   ├── main.py              # Entry point, CLI, async orchestration
│   ├── config.py             # Constants, thresholds, API endpoints
│   ├── checks/
│   │   ├── btc_momentum.py   # Binance BTC price check
│   │   ├── stock_market.py   # S&P 500 direction check
│   │   ├── funding_rate.py   # Funding rate from Binance/Bybit
│   │   ├── polymarket.py     # Polymarket odds fetcher
│   │   └── kill_conditions.py # Kill condition aggregator
│   ├── signal/
│   │   └── engine.py         # Deterministic signal engine
│   ├── display/
│   │   └── terminal.py       # Rich terminal + JSON output
│   └── db/
│       └── tracker.py        # SQLite history tracking
├── requirements.txt;# polybot
