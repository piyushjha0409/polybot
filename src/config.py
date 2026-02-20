# Thresholds
BTC_MOMENTUM_THRESHOLD = 0.3       # % change needed for 1h UP/DOWN signal
BTC_MOMENTUM_15M_THRESHOLD = 0.15  # % change needed for 15m UP/DOWN signal
BTC_EXHAUSTION_THRESHOLD = 3.0     # % change in 4h triggers kill condition
BTC_EXHAUSTION_SOFT = True         # Only kill if exhaustion opposes signal direction
SPY_THRESHOLD = 0.3                # % change needed for stock signal
FUNDING_BULLISH_THRESHOLD = -0.01  # Below this = UP signal (shorts overcrowded)
FUNDING_BEARISH_THRESHOLD = 0.03   # Above this = DOWN signal (longs overcrowded)
FUNDING_HISTORY_LIMIT = 8          # Fetch last 8 funding intervals (24h history)
VALUE_THRESHOLD = 0.50             # Polymarket odds <= this for value

# Weighted scoring weights (sum = 1.0)
WEIGHT_BTC_15M = 0.35     # Highest — matches the 15m bet window
WEIGHT_BTC_1H = 0.25      # Broader trend context
WEIGHT_FUNDING = 0.20     # Sentiment indicator
WEIGHT_STOCK = 0.10       # Lagging, different asset class
WEIGHT_VOLUME_OI = 0.10   # Confirms conviction

# Weighted score thresholds for bet sizing
WEIGHTED_SCORE_FULL = 0.60   # Above this = FULL bet
WEIGHTED_SCORE_HALF = 0.35   # Above this = HALF bet
WEIGHTED_SCORE_MIN = 0.20    # Below this = SKIP

# Smarter value / edge detection
POLYMARKET_FEE_PCT = 0.02       # ~2% Polymarket fee
MIN_EDGE_THRESHOLD = 0.05       # 5% minimum edge after fees
PRICE_SUM_TOLERANCE = 0.10      # up + down must be within 1.0 +/- this

# Bankroll
DEFAULT_BANKROLL = 300             # USD
BET_FULL_PCT = 0.05               # 5% for strong signal
BET_HALF_PCT = 0.025              # 2.5% for moderate signal

# API Endpoints
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
BINANCE_FUNDING_URL = "https://fapi.binance.com/fapi/v1/fundingRate"
BINANCE_OI_URL = "https://fapi.binance.com/fapi/v1/openInterest"
BINANCE_FUTURES_KLINES_URL = "https://fapi.binance.com/fapi/v1/klines"
BYBIT_TICKER_URL = "https://api.bybit.com/v5/market/tickers"
POLYMARKET_GAMMA_URL = "https://gamma-api.polymarket.com/events"
POLYMARKET_CLOB_BASE = "https://clob.polymarket.com"

# HTTP
HTTP_TIMEOUT = 10.0  # seconds

# Database
DB_PATH = "signal_history.db"

# Major US economic events for 2026 (month, day, event_name)
# FOMC meetings, CPI releases, NFP (Non-Farm Payrolls)
MAJOR_ECONOMIC_EVENTS = [
    # FOMC Meeting Dates 2026
    (1, 28, "FOMC Meeting"),
    (3, 18, "FOMC Meeting"),
    (5, 6, "FOMC Meeting"),
    (6, 17, "FOMC Meeting"),
    (7, 29, "FOMC Meeting"),
    (9, 16, "FOMC Meeting"),
    (11, 4, "FOMC Meeting"),
    (12, 16, "FOMC Meeting"),
    # CPI Release Dates 2026 (approximate)
    (1, 14, "CPI Release"),
    (2, 11, "CPI Release"),
    (3, 11, "CPI Release"),
    (4, 14, "CPI Release"),
    (5, 12, "CPI Release"),
    (6, 10, "CPI Release"),
    (7, 14, "CPI Release"),
    (8, 12, "CPI Release"),
    (9, 15, "CPI Release"),
    (10, 13, "CPI Release"),
    (11, 10, "CPI Release"),
    (12, 9, "CPI Release"),
    # NFP (Non-Farm Payrolls) - first Friday of each month
    (1, 9, "NFP Release"),
    (2, 6, "NFP Release"),
    (3, 6, "NFP Release"),
    (4, 3, "NFP Release"),
    (5, 8, "NFP Release"),
    (6, 5, "NFP Release"),
    (7, 2, "NFP Release"),
    (8, 7, "NFP Release"),
    (9, 4, "NFP Release"),
    (10, 2, "NFP Release"),
    (11, 6, "NFP Release"),
    (12, 4, "NFP Release"),
]
