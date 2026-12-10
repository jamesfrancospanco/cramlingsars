"""
Configuration for the trading bot.
All values are loaded from environment variables (see .env.example),
so you never hardcode API keys into the code itself.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- Alpaca credentials ---
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")
PAPER_TRADING = os.getenv("PAPER_TRADING", "true").lower() == "true"

# --- Universe: which tickers the bot watches ---
TICKERS = [t.strip().upper() for t in os.getenv("TICKERS", "AAPL,MSFT,SPY").split(",") if t.strip()]

# --- Strategy parameters ---
SHORT_MA_WINDOW = int(os.getenv("SHORT_MA_WINDOW", 20))       # days
LONG_MA_WINDOW = int(os.getenv("LONG_MA_WINDOW", 50))         # days
BREAKOUT_LOOKBACK_DAYS = int(os.getenv("BREAKOUT_LOOKBACK_DAYS", 63))  # ~3 trading months
VOLUME_SPIKE_MULTIPLIER = float(os.getenv("VOLUME_SPIKE_MULTIPLIER", 2.0))

# --- Risk / position sizing ---
NORMAL_POSITION_PCT = float(os.getenv("NORMAL_POSITION_PCT", 0.12))   # 12% of portfolio per normal buy
STOP_LOSS_PCT = float(os.getenv("STOP_LOSS_PCT", 0.08))               # 8% stop-loss
TAKE_PROFIT_PCT = os.getenv("TAKE_PROFIT_PCT")                         # e.g. "0.20"; leave unset to disable
TAKE_PROFIT_PCT = float(TAKE_PROFIT_PCT) if TAKE_PROFIT_PCT else None
CASH_FLOOR_PCT = float(os.getenv("CASH_FLOOR_PCT", 0.0))               # kept at 0 per your call

# --- Minimum dollar size to bother trading (avoids dust orders) ---
MIN_TRADE_DOLLARS = float(os.getenv("MIN_TRADE_DOLLARS", 1.00))

# --- Per-ticker position-size overrides ---
# For any ticker listed here, the bot NEVER uses "high-conviction" all-cash
# sizing (see risk.py -- normally a golden_cross + breakout + volume_spike
# combo deploys 100% of available cash into one trade). Instead that ticker
# always sizes as a normal buy, capped at its own percentage here instead of
# the global NORMAL_POSITION_PCT. Meant for a single more-volatile holding
# you want on a tighter leash than the rest of the portfolio.
#
# Set via the TICKER_POSITION_OVERRIDES env var / GitHub secret, formatted as
# "TICKER:pct,TICKER:pct" -- e.g. TICKER_POSITION_OVERRIDES="NVDA:0.05" caps
# NVDA at 5% per buy and blocks it from ever going all-in. Leave unset/blank
# for no overrides (the default -- every ticker behaves as before).
def _parse_ticker_overrides(raw: str) -> dict:
    overrides = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        ticker, _, pct = pair.partition(":")
        ticker = ticker.strip().upper()
        pct = pct.strip()
        if ticker and pct:
            overrides[ticker] = float(pct)
    return overrides

TICKER_POSITION_OVERRIDES = _parse_ticker_overrides(os.getenv("TICKER_POSITION_OVERRIDES", ""))

# --- Dip-buy fallback (guarded): on a day nothing trend-based triggers,
# buy whichever watched ticker is down the most from its own recent high --
# but ONLY if it's still above its long-term (200-day) average, so this
# never fires during an actual crash. Proven out against both real Alpaca
# history and two synthetic stress tests (stress_test_slowbleed.py,
# stress_test_historicalmix.py) before going live here. ---
DIP_BUY_ENABLED = os.getenv("DIP_BUY_ENABLED", "true").lower() == "true"
LONG_TERM_MA_WINDOW = int(os.getenv("LONG_TERM_MA_WINDOW", 200))   # must be above this average to count as "still an uptrend"
DIP_LOOKBACK_DAYS = int(os.getenv("DIP_LOOKBACK_DAYS", 20))        # "recent high" window used to measure the pullback
DIP_THRESHOLD_PCT = float(os.getenv("DIP_THRESHOLD_PCT", 0.05))    # must be at least this far off that recent high to count as a real dip

# --- Timing ---
STOP_LOSS_CHECK_INTERVAL_SECONDS = int(os.getenv("STOP_LOSS_CHECK_INTERVAL_SECONDS", 5 * 60))   # every 5 min
SIGNAL_CHECK_INTERVAL_SECONDS = int(os.getenv("SIGNAL_CHECK_INTERVAL_SECONDS", 24 * 60 * 60))   # once a day

# --- History fetched per ticker (calendar days, not trading days) ---
# Bumped from 250 -> 400: a 200-trading-day average needs roughly 290+
# calendar days once weekends/holidays are accounted for, and 250 calendar
# days (~170 trading days) wasn't enough -- the dip-buy check above would
# have silently never had enough history to turn on.
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", 400))

# NOTE on leverage safety: the bot sizes every trade off account.cash (actual
# settled + unsettled cash), never account.buying_power (which includes the
# margin multiplier). That is what keeps it from ever borrowing, even though
# the Alpaca account itself is margin-enabled for faster cash recycling.
