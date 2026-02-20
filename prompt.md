# Polymarket BTC Up/Down Signal Bot — Project Initialization Prompt

Paste the below prompt into Claude Code plan mode when initializing the project.

---

## PROMPT:

```
Build me a real-time BTC Up/Down signal bot for Polymarket betting. The bot does NOT execute any trades — it only runs analysis and gives me a clear BET UP / BET DOWN / SKIP recommendation with a confidence score.

## What The Bot Does

Every run (manual trigger or cron), it performs 5 checks and outputs a single recommendation:

### Check 1: BTC Momentum
- Fetch BTC/USDT price from Binance API (public, no auth needed)
- Calculate the % change over the last 1 hour and last 4 hours
- Signal: UP if 1h change > +0.3%, DOWN if < -0.3%, NEUTRAL if flat
- Also flag if BTC moved 3%+ in last 4 hours (kill condition — "exhaustion zone")

### Check 2: US Stock Market Direction
- Fetch S&P 500 / SPY current price and daily % change
- Use Yahoo Finance API, Alpha Vantage free tier, or any free source
- Signal: UP if S&P is green +0.3%+, DOWN if red -0.3%+, NO SIGNAL if flat or market closed
- Detect if US market is closed (weekends, US holidays) and flag it as a kill condition

### Check 3: BTC Funding Rate
- Fetch BTC perpetual funding rate from Binance Futures API (public endpoint)
- Also fetch from Bybit as backup/cross-reference
- Signal: UP if funding < -0.01% (shorts overcrowded, squeeze likely), DOWN if funding > 0.03% (longs overcrowded), NEUTRAL otherwise
- Include the actual funding rate number in output

### Check 4: Polymarket Odds
- Fetch current BTC 1-Hour Up/Down market odds from Polymarket APIs:
  - Use Gamma API (https://gamma-api.polymarket.com) to discover the current/next hourly BTC market
  - Use CLOB API (https://clob.polymarket.com) to get order book / current best prices for Up and Down tokens
- Calculate if there's value: if our signals say UP but Polymarket shows Up ≤ 50%, that's a value bet
- Output the current odds and whether value exists

### Check 5: Kill Conditions
- US market closed → SKIP (no primary signal)
- BTC moved 3%+ in last 4h → SKIP (exhaustion)
- Weekend (Saturday/Sunday) → SKIP
- Funding rate neutral + BTC flat + stocks flat → SKIP (no edge, coin flip)
- Check if any major US economic events today (FOMC, CPI, NFP) — use a simple calendar JSON or free API

### Output Format
The bot should output a clean, colored terminal output like this:

```
╔══════════════════════════════════════════════════╗
║  POLYMARKET BTC SIGNAL BOT — 9:30 PM IST        ║
║  Feb 18, 2026 (Tuesday)                          ║
╠══════════════════════════════════════════════════╣
║                                                  ║
║  BTC Price:     $69,150 (+0.52% 1h) (+1.1% 4h)  ║
║  S&P 500:       +0.73% (Market Open ✅)           ║
║  Funding Rate:  -0.015% (Shorts crowded 🔥)      ║
║  Polymarket:    Up 47% / Down 53%                ║
║  Value:         YES — Up is underpriced          ║
║                                                  ║
║  Kill Conditions: NONE ✅                         ║
║                                                  ║
╠══════════════════════════════════════════════════╣
║                                                  ║
║  🟢 SIGNAL: BET UP                               ║
║  Confidence: 3/3 signals + value odds            ║
║  Suggested size: FULL (5% of bankroll)           ║
║                                                  ║
║  Buy UP shares at $0.47                          ║
║  If win: +$0.53/share (113% return)              ║
║  If lose: -$0.47/share                           ║
║                                                  ║
╚══════════════════════════════════════════════════╝
```

When the signal is SKIP, show it in yellow with the reason:
```
║  🟡 SIGNAL: SKIP — No value (Up already at 68%)  ║
```

When the signal is BET DOWN, show it in red:
```
║  🔴 SIGNAL: BET DOWN                              ║
```

## Tech Stack
- Python 3.11+
- Use `httpx` or `aiohttp` for async API calls (all checks should run in parallel for speed)
- Use `rich` library for beautiful terminal output (colored boxes, tables)
- Store results in a local SQLite database for tracking history
- Include a simple `--history` flag to show past signals and their win/loss results (user manually inputs result)

## Project Structure
```
polymarket-signal-bot/
├── src/
│   ├── main.py              # Entry point, orchestrates all checks
│   ├── checks/
│   │   ├── btc_momentum.py  # Binance BTC price check
│   │   ├── stock_market.py  # S&P 500 direction check
│   │   ├── funding_rate.py  # Funding rate from Binance/Bybit
│   │   ├── polymarket.py    # Polymarket odds fetcher
│   │   └── kill_conditions.py # Kill condition aggregator
│   ├── signal/
│   │   └── engine.py        # Combines all checks → final signal
│   ├── display/
│   │   └── terminal.py      # Rich terminal output formatting
│   ├── db/
│   │   └── tracker.py       # SQLite history tracking
│   └── config.py            # Constants, thresholds, API endpoints
├── requirements.txt
├── README.md
└── run.sh                   # Quick run script
```

## API Endpoints to Use (all public, no auth needed)
- Binance BTC Price: GET https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=5
- Binance Funding Rate: GET https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1
- Bybit Funding Rate: GET https://api.bybit.com/v5/market/tickers?category=linear&symbol=BTCUSDT
- Polymarket Gamma: GET https://gamma-api.polymarket.com/events?slug=bitcoin-up-or-down (need to discover correct slug pattern)
- S&P 500: Use Yahoo Finance v8 API or any free alternative

## Configuration (config.py)
```python
# Thresholds
BTC_MOMENTUM_THRESHOLD = 0.3      # % change needed for signal
BTC_EXHAUSTION_THRESHOLD = 3.0    # % change in 4h = kill
SPY_THRESHOLD = 0.3               # % change needed for signal
FUNDING_BULLISH_THRESHOLD = -0.01 # Below this = UP signal
FUNDING_BEARISH_THRESHOLD = 0.03  # Above this = DOWN signal
VALUE_THRESHOLD = 0.50            # Polymarket odds must be ≤ this for value

# Bankroll
DEFAULT_BANKROLL = 300            # USD
BET_FULL_PCT = 0.05              # 5% for strong signal
BET_HALF_PCT = 0.025             # 2.5% for moderate signal
```

## Key Requirements
1. ALL API calls must run in parallel (not sequential) — the bot should complete in under 3 seconds
2. Graceful error handling — if one API fails, still show results from the others and note the failure
3. The signal engine should be deterministic — same inputs always produce same output
4. Include a --dry-run mode that uses sample data for testing
5. Include a --json flag to output raw JSON instead of terminal display (for future webhook integration)
6. The bot should auto-detect IST timezone and show all times in IST
7. Add a --record flag to log the signal to SQLite, and a --result win/loss flag to record outcomes
8. README should explain setup, usage, and the strategy logic in plain English

## Future Features (don't build now, but structure code to support later)
- Telegram bot integration (send signal to my phone)
- Auto-scheduler (run at 9:25 PM IST every weekday)
- Web dashboard showing signal history and win rate
- Webhook/API mode so other tools can consume the signal
```

---

## Usage Notes

- Copy everything between the ``` markers above
- Paste into Claude Code in plan mode
- It will generate the full project structure, then you can approve and let it build
- After building, run with: `python src/main.py`
- For testing: `python src/main.py --dry-run`
- To log a bet: `python src/main.py --record`
- To record result: `python src/main.py --result win` or `--result loss`
